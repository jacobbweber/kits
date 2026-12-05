---
name: media-transcript-extractor
description: >-
  Extract, deduplicate, and format clean transcripts, timestamped notes, or
  offline audio/video from YouTube and public web media URLs using yt-dlp, plus
  clean local WebVTT/SRT subtitle files. Use when the user shares a video or
  talk URL and wants a clean readable transcript, captions, timestamped
  markdown, local VTT/SRT cleanup, or explicit offline media archival.
user-invocable: true
---

# Media Transcript Extractor (`media-transcript-extractor`)

## Core Purpose
Turn online talks, videos, or messy local `.vtt`/`.srt` caption files into **clean, deduplicated, context-ready text or timestamped Markdown** across Windows, macOS, and Linux—without polluting LLM context with rolling duplicate VTT cues or downloading gigabytes of unapproved audio/models.

---

## Hard Resource & Safety Locks
- **Subtitle-First Priority Ladder:** Always attempt **manual captions** first, then **auto-generated captions**, before considering audio download or local transcription.
- **Explicit User Gate Before Heavy Downloads:** Never install multi-GB speech models (`openai-whisper` / `faster-whisper`) or download large audio/video streams silently. Run `--probe` first, report duration + estimated MB, and wait for explicit user approval.
- **Always Deduplicate Rolling Captions:** Raw auto-generated WebVTT files repeat every spoken line 2–4 times across overlapping cue windows. Always pass output through `scripts/extract_transcript.py` so rolling duplicates, `<c>` word tags, and HTML entities are stripped cleanly.
- **No Silent Package Global Installs:** Check tool availability first (`yt-dlp`); if missing, ask before installing or follow workspace Python environment conventions (`uvx`, `pip`, `winget`, `brew`).

---

## Four-Step Extraction Protocol

Run `python scripts/extract_transcript.py --help` first. Read [`references/yt-dlp-and-vtt-cleanup.md`](./references/yt-dlp-and-vtt-cleanup.md) for multi-language selection, Whisper fallback flags, and offline audio/video archival patterns.

### 1. Probe Metadata & Available Tracks *(Fast, Zero Media Download)*
When given a media URL, inspect metadata and subtitle availability first:

```bash
python scripts/extract_transcript.py --probe "<VIDEO_URL>"
```

Confirm whether manual subtitles or auto-captions exist for the target language (default `en`) and check video duration.

### 2. Extract & Deduplicate Captions
When manual or auto subtitles are available, extract and clean in one cross-platform command:

```bash
# Clean plain-text transcript (best for reading/summarizing)
python scripts/extract_transcript.py --url "<VIDEO_URL>" --lang en --format txt --out-dir ./transcripts

# Timestamped Markdown anchored every 60s (best for citing long talks/interviews)
python scripts/extract_transcript.py --url "<VIDEO_URL>" --lang en --format md --timestamp-interval 60 --out-dir ./transcripts

# Clean an existing local .vtt or .srt file directly (offline, zero yt-dlp needed)
python scripts/extract_transcript.py --clean-file path/to/raw.en.vtt --format md
```

### 3. Gated Fallback When Zero Captions Exist *(User Approval Required)*
If `--probe` reports **no** manual or auto captions:
1. Show the user the video title, duration, and estimated audio size (`MB`) from `--probe`.
2. Ask explicitly whether to download audio and run local Whisper transcription (noting if `whisper` / `ffmpeg` would need installation).
3. Only after approval, run with `--allow-whisper` (and clean up temporary audio files afterward unless the user asked to keep the audio).

### 4. Deliver Clean Output Receipt
Report:
- **Saved File Path** (clickable link) + format (`txt`, `md` with periodic `[MM:SS]` anchors, or raw `.vtt`)
- **Caption Source Used** (`manual`, `auto-generated`, `local-file`, or `whisper`)
- **Compression / Cleanup Stats** (raw cue lines vs. deduplicated output lines)
