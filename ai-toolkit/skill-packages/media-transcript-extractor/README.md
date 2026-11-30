# Media Transcript Extractor (`media-transcript-extractor`)

A cross-platform **video/talk transcript extractor and WebVTT/SRT rolling-caption deduplicator** powered by Python 3 and `yt-dlp` across Windows, macOS, and Linux.

---

## Why This Skill Exists

Raw YouTube auto-generated `.vtt` files repeat every spoken line 2–4 times across progressive karaoke cues—inflating token counts by 3–4x and cluttering summaries. Meanwhile, naive shell scripts break on Windows paths or silently download huge audio files and multi-GB Whisper models when captions are missing.

`media-transcript-extractor` enforces a clean **probe → manual subs → auto subs → user-gated Whisper fallback** pipeline and ships a zero-dependency VTT/SRT cleaner (`extract_transcript.py`) that outputs crisp plain text (`.txt`) or periodic `[MM:SS]` timestamped Markdown (`.md`).

---

## Package Contents

```text
media-transcript-extractor/
├── README.md                                        # Overview, CLI usage, installation & helper prompts
├── SKILL.md                                         # Self-contained 4-step extraction & resource-gate protocol (<= 150 lines)
├── references/
│   └── yt-dlp-and-vtt-cleanup.md                    # Cross-OS yt-dlp install options, VTT dedup details & offline MP4/MP3 flags
└── scripts/
    └── extract_transcript.py                        # Cross-platform URL probe, priority extractor & offline VTT/SRT deduplicator
```

---

## Quick CLI Usage

```bash
# 1. Probe metadata, duration, caption tracks, and audio size without downloading media
python scripts/extract_transcript.py --probe "https://www.youtube.com/watch?v=..."

# 2. Extract clean timestamped Markdown ([MM:SS] anchors every 60s)
python scripts/extract_transcript.py --url "https://www.youtube.com/watch?v=..." --format md --timestamp-interval 60

# 3. Clean & deduplicate an existing local .vtt or .srt file offline (zero yt-dlp required)
python scripts/extract_transcript.py --clean-file talk.en.vtt --format txt
```

---

## Installation

Copy `media-transcript-extractor/` into your target environment (zero `.prompt.md` shims required):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/media-transcript-extractor/` or `~/.agents/skills/media-transcript-extractor/`
- **VS Code / GitHub Copilot:** `.github/skills/media-transcript-extractor/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/media-transcript-extractor/`, `.claude/skills/media-transcript-extractor/`, or `.codex/skills/media-transcript-extractor/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/media-transcript-extractor` or paste directly into chat:

- **Extract Clean Timestamped Talk Notes:**
  `"Use media-transcript-extractor to fetch and deduplicate the transcript from [URL] as timestamped Markdown with 60-second markers."`
- **Clean a Messy Local Subtitle File:**
  `"Use media-transcript-extractor to strip rolling duplicates and tags from [path/to/captions.vtt] into clean readable text."`
