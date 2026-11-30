#!/usr/bin/env python3
"""
Cross-platform media transcript extractor and WebVTT/SRT rolling-caption cleaner.

Capabilities:
  1. --probe <URL>: Fast JSON metadata & subtitle-track check (duration, audio size, manual vs auto subs)
  2. --url <URL>: Priority extraction (manual subs -> auto subs -> optional user-gated --allow-whisper)
     with automatic rolling-caption deduplication into clean .txt or timestamped .md
  3. --clean-file <FILE>: Offline WebVTT (.vtt) or SubRip (.srt) cleanup & deduplication (zero yt-dlp needed)

Examples:
    python scripts/extract_transcript.py --probe "https://www.youtube.com/watch?v=..."
    python scripts/extract_transcript.py --url "https://www.youtube.com/watch?v=..." --format md --timestamp-interval 60
    python scripts/extract_transcript.py --clean-file raw_captions.en.vtt --format txt
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TIMECODE_LINE_RE = re.compile(
    r"^\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,]\d{3}\s*-->\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}"
)
INLINE_TAG_RE = re.compile(r"<[^>]+>")
CUE_INDEX_RE = re.compile(r"^\d+$")
HEADER_PREFIXES = ("WEBVTT", "Kind:", "Language:", "NOTE", "STYLE", "REGION")
UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def resolve_yt_dlp() -> list[str]:
    binary = shutil.which("yt-dlp")
    if binary:
        return [binary]
    probe = subprocess.run(
        [sys.executable, "-m", "yt_dlp", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode == 0:
        return [sys.executable, "-m", "yt_dlp"]
    raise RuntimeError(
        "yt-dlp is not installed. Install with 'python -m pip install -U yt-dlp' (or winget/brew) after user confirmation."
    )


def sanitize_filename(title: str, max_len: int = 90) -> str:
    cleaned = UNSAFE_FILENAME_RE.sub("-", title).strip(" .-")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned[:max_len].rstrip(" .-")) or "transcript"


def format_seconds(total_seconds: int) -> str:
    hrs, rem = divmod(max(0, total_seconds), 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"


def parse_and_deduplicate_captions(raw_text: str) -> tuple[list[tuple[int, str]], int]:
    """
    Parse WebVTT or SRT text, strip inline tags/entities, and collapse rolling/progressive
    duplicate lines while preserving natural speaking order.
    Returns (list of (timestamp_seconds, clean_line), raw_non_empty_line_count).
    """
    raw_lines = raw_text.splitlines()
    current_sec = 0
    deduped: list[tuple[int, str]] = []
    recent_window: list[str] = []
    raw_content_count = 0

    in_header_block = False
    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped:
            in_header_block = False
            continue
        if stripped.startswith(("STYLE", "NOTE", "REGION")):
            in_header_block = True
            continue
        if in_header_block:
            continue
        if stripped.startswith(HEADER_PREFIXES) or CUE_INDEX_RE.match(stripped):
            continue

        tc_match = TIMECODE_LINE_RE.match(stripped)
        if tc_match:
            h_str, m_str, s_str = tc_match.groups()
            current_sec = (int(h_str) * 3600 if h_str else 0) + int(m_str) * 60 + int(s_str)
            continue

        raw_content_count += 1
        clean = INLINE_TAG_RE.sub("", stripped)
        clean = html.unescape(clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        if not clean:
            continue

        # Skip exact repeat in recent rolling caption window
        if clean in recent_window:
            continue

        # If progressive caption extends the immediately previous line ("Hello" -> "Hello world"), upgrade in place
        if deduped and clean.startswith(deduped[-1][1]) and len(clean) > len(deduped[-1][1]):
            prev_sec = deduped[-1][0]
            deduped[-1] = (prev_sec, clean)
        else:
            deduped.append((current_sec, clean))

        recent_window.append(clean)
        if len(recent_window) > 8:
            recent_window.pop(0)

    return deduped, raw_content_count


def render_transcript(
    entries: list[tuple[int, str]],
    fmt: str,
    title: str | None = None,
    source_url: str | None = None,
    timestamp_interval: int = 60,
) -> str:
    if fmt == "txt":
        return "\n".join(line for _, line in entries) + ("\n" if entries else "")

    # Markdown format with optional periodic [MM:SS] section anchors
    out: list[str] = []
    if title:
        out.append(f"# {title}")
        if source_url:
            out.append(f"\n- **Source:** {source_url}")
        out.append("")

    next_anchor = 0
    bucket: list[str] = []
    current_anchor_label = "00:00"

    def flush_bucket() -> None:
        if bucket:
            out.append(f"**[{current_anchor_label}]** " + " ".join(bucket))
            out.append("")
            bucket.clear()

    for sec, line in entries:
        if timestamp_interval > 0 and sec >= next_anchor:
            flush_bucket()
            current_anchor_label = format_seconds(sec)
            next_anchor = ((sec // timestamp_interval) + 1) * timestamp_interval
        bucket.append(line)

    flush_bucket()
    return "\n".join(out).rstrip() + "\n"


def probe_media(url: str) -> dict[str, object]:
    yt_cmd = resolve_yt_dlp()
    res = subprocess.run(
        [*yt_cmd, "--dump-single-json", "--no-playlist", "--skip-download", url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp metadata probe failed:\n{res.stderr.strip()[:500]}")

    info = json.loads(res.stdout)
    subtitles = sorted((info.get("subtitles") or {}).keys())
    auto_caps = sorted((info.get("automatic_captions") or {}).keys())

    # Estimate bestaudio filesize in MB if available
    audio_bytes = 0
    for f in info.get("formats") or []:
        if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none"):
            sz = f.get("filesize") or f.get("filesize_approx") or 0
            if sz and (audio_bytes == 0 or sz < audio_bytes):
                audio_bytes = sz

    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "uploader": info.get("uploader"),
        "duration_seconds": info.get("duration"),
        "duration_human": format_seconds(int(info["duration"])) if info.get("duration") else None,
        "manual_subtitle_langs": subtitles,
        "auto_caption_langs": auto_caps[:25],
        "has_any_captions": bool(subtitles or auto_caps),
        "estimated_min_audio_mb": round(audio_bytes / (1024 * 1024), 2) if audio_bytes else None,
    }


def pick_lang_match(available: list[str], preferred: str) -> str | None:
    if preferred in available:
        return preferred
    prefix_matches = [lang for lang in available if lang.startswith(f"{preferred}-") or lang.startswith(f"{preferred}_")]
    return prefix_matches[0] if prefix_matches else None


def extract_from_url(args: argparse.Namespace) -> int:
    meta = probe_media(args.url)
    yt_cmd = resolve_yt_dlp()
    title = str(meta.get("title") or "transcript")
    manual_langs: list[str] = list(meta["manual_subtitle_langs"])  # type: ignore[arg-type]
    auto_langs: list[str] = list(meta["auto_caption_langs"])  # type: ignore[arg-type]

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="media-transcript-") as tmp_str:
        tmp_dir = Path(tmp_str)
        source_kind = ""
        vtt_file: Path | None = None

        matched_manual = pick_lang_match(manual_langs, args.lang)
        matched_auto = pick_lang_match(auto_langs, args.lang)

        if matched_manual:
            source_kind = f"manual ({matched_manual})"
            subprocess.run(
                [
                    *yt_cmd,
                    "--no-playlist",
                    "--write-subs",
                    "--sub-langs",
                    matched_manual,
                    "--sub-format",
                    "vtt",
                    "--skip-download",
                    "-o",
                    str(tmp_dir / "cap.%(ext)s"),
                    args.url,
                ],
                capture_output=True,
                check=False,
            )
            candidates = list(tmp_dir.glob("*.vtt")) + list(tmp_dir.glob("*.srt"))
            vtt_file = candidates[0] if candidates else None

        if vtt_file is None and matched_auto:
            source_kind = f"auto-generated ({matched_auto})"
            subprocess.run(
                [
                    *yt_cmd,
                    "--no-playlist",
                    "--write-auto-subs",
                    "--sub-langs",
                    matched_auto,
                    "--sub-format",
                    "vtt",
                    "--skip-download",
                    "-o",
                    str(tmp_dir / "cap.%(ext)s"),
                    args.url,
                ],
                capture_output=True,
                check=False,
            )
            candidates = list(tmp_dir.glob("*.vtt")) + list(tmp_dir.glob("*.srt"))
            vtt_file = candidates[0] if candidates else None

        if vtt_file is None:
            if not args.allow_whisper:
                print(
                    json.dumps(
                        {
                            "error": "no_captions_available",
                            "message": (
                                f"No '{args.lang}' manual or auto captions found. "
                                "Confirm with user before re-running with --allow-whisper."
                            ),
                            "probe": meta,
                        },
                        indent=2,
                    ),
                    file=sys.stderr,
                )
                return 2

            whisper_bin = shutil.which("whisper")
            if not whisper_bin:
                raise RuntimeError("Whisper CLI not found on PATH. Install openai-whisper only after user approval.")

            audio_tpl = str(tmp_dir / "audio.%(ext)s")
            dl_res = subprocess.run(
                [*yt_cmd, "--no-playlist", "-x", "--audio-format", "mp3", "-o", audio_tpl, args.url],
                capture_output=True,
                text=True,
                check=False,
            )
            if dl_res.returncode != 0:
                raise RuntimeError(f"Audio download failed:\n{dl_res.stderr[:400]}")
            audio_files = list(tmp_dir.glob("audio.*"))
            if not audio_files:
                raise RuntimeError("Audio file not produced by yt-dlp.")

            wh_res = subprocess.run(
                [whisper_bin, str(audio_files[0]), "--model", "base", "--output_format", "vtt", "--output_dir", str(tmp_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            if wh_res.returncode != 0:
                raise RuntimeError(f"Whisper transcription failed:\n{wh_res.stderr[:400]}")
            vtts = list(tmp_dir.glob("*.vtt"))
            if not vtts:
                raise RuntimeError("Whisper completed without emitting a .vtt file.")
            vtt_file = vtts[0]
            source_kind = "whisper (base)"

        raw_text = vtt_file.read_text(encoding="utf-8", errors="replace")
        ext = "vtt" if args.format == "vtt" else args.format
        out_path = out_dir / f"{sanitize_filename(title)}.{ext}"

        if args.format == "vtt":
            out_path.write_text(raw_text, encoding="utf-8")
            raw_ct = len(raw_text.splitlines())
            dedup_ct = raw_ct
        else:
            entries, raw_ct = parse_and_deduplicate_captions(raw_text)
            rendered = render_transcript(entries, args.format, title=title, source_url=args.url, timestamp_interval=args.timestamp_interval)
            out_path.write_text(rendered, encoding="utf-8")
            dedup_ct = len(entries)

    print(
        json.dumps(
            {
                "status": "ok",
                "title": title,
                "caption_source": source_kind,
                "output_path": str(out_path),
                "raw_caption_lines": raw_ct,
                "deduplicated_lines": dedup_ct,
            },
            indent=2,
        )
    )
    return 0


def clean_local_file(args: argparse.Namespace) -> int:
    src = Path(args.clean_file).resolve()
    if not src.is_file():
        raise RuntimeError(f"Subtitle file not found: {src}")

    raw_text = src.read_text(encoding="utf-8", errors="replace")
    entries, raw_ct = parse_and_deduplicate_captions(raw_text)
    fmt = "txt" if args.format == "vtt" else args.format
    rendered = render_transcript(entries, fmt, title=src.stem, timestamp_interval=args.timestamp_interval)

    out_dir = Path(args.out_dir).resolve() if args.out_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"\.[a-z]{2}(?:-[A-Za-z0-9]+)?$", "", src.stem)
    out_path = out_dir / f"{sanitize_filename(stem)}.{fmt}"
    out_path.write_text(rendered, encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "caption_source": "local-file",
                "input_path": str(src),
                "output_path": str(out_path),
                "raw_caption_lines": raw_ct,
                "deduplicated_lines": len(entries),
            },
            indent=2,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract and deduplicate media transcripts (YouTube/web URLs or local VTT/SRT).")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--probe", metavar="URL", help="Inspect video metadata, duration, and available caption tracks without downloading")
    mode.add_argument("--url", metavar="URL", help="Download and deduplicate captions from a video URL")
    mode.add_argument("--clean-file", metavar="PATH", help="Deduplicate and format an existing local .vtt or .srt file")

    parser.add_argument("--lang", default="en", help="Preferred subtitle language code (default: en)")
    parser.add_argument("--format", choices=["txt", "md", "vtt"], default="txt", help="Output format: txt, md (with timestamps), or raw vtt")
    parser.add_argument("--timestamp-interval", type=int, default=60, help="Seconds between [MM:SS] markers in md format (default: 60, 0 to disable)")
    parser.add_argument("--out-dir", default=".", help="Directory to write cleaned transcript (default: current directory)")
    parser.add_argument("--allow-whisper", action="store_true", help="Permit audio download + local Whisper fallback if zero captions exist")

    args = parser.parse_args()
    try:
        if args.probe:
            print(json.dumps(probe_media(args.probe), indent=2))
            return 0
        if args.url:
            return extract_from_url(args)
        if args.clean_file:
            return clean_local_file(args)
        return 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
