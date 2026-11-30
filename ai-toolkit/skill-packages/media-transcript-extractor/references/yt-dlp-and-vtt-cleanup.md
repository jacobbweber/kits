# `yt-dlp` Track Priority, VTT Deduplication & Offline Media Reference

## 1. Cross-Platform `yt-dlp` Installation Options

Check `yt-dlp --version` or `python -m yt_dlp --version` before proposing installation. If missing, offer the cleanest native option for the user's OS:

| Platform / Manager | Command |
| :--- | :--- |
| **Python (`pip` / `uv` — All OS)** | `python -m pip install -U yt-dlp` or `uv tool install yt-dlp` |
| **Windows (`winget`)** | `winget install yt-dlp.yt-dlp` |
| **macOS (`brew`)** | `brew install yt-dlp` |
| **Linux (`apt` / `pipx`)** | `pipx install yt-dlp` *(preferred over stale distro `apt` builds)* |

*(Note: `yt-dlp` updates frequently to keep pace with platform player changes; upgrading via `pip install -U yt-dlp` resolves most `HTTP 403` extractor errors.)*

---

## 2. Why WebVTT Deduplication Matters for Agents

Auto-generated YouTube `.vtt` files render progressive two-line karaoke captions:

```text
00:00:01.040 --> 00:00:03.110
Welcome<00:00:01.480><c> to</c><00:00:01.720><c> the</c><00:00:01.960><c> architecture</c>

00:00:03.110 --> 00:00:03.120
Welcome to the architecture

00:00:03.120 --> 00:00:05.400
Welcome to the architecture
deep<00:00:03.600><c> dive</c>
```

Ingesting raw `.vtt` wastes **65–80% of context tokens** on timestamps, `<c>` tags, and tripled lines. `scripts/extract_transcript.py` strips inline timing tags, unescapes HTML entities, collapses rolling prefix/exact repeats while keeping natural spoken order, and optionally inserts clean `[MM:SS]` section markers every `N` seconds (`--timestamp-interval 60`).

---

## 3. Explicit Offline Audio / Video Archival Commands

When the user explicitly asks to download audio or video for offline viewing/editing (rather than text transcripts):

1. **Check size/formats first:**
   ```bash
   yt-dlp --list-formats "<URL>"
   ```
2. **Bounded-resolution MP4 video (`<= 1080p`, requires `ffmpeg` for stream merge):**
   ```bash
   yt-dlp -f "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best" \
     --merge-output-format mp4 \
     -o "%(title).100B [%(id)s].%(ext)s" "<URL>"
   ```
3. **Audio-only extraction (`m4a` / `mp3`):**
   ```bash
   yt-dlp -x --audio-format mp3 -o "%(title).100B [%(id)s].%(ext)s" "<URL>"
   ```
4. **Playlist safety:** Always pass `--no-playlist` on single-video requests when a URL contains both `?v=...` and `&list=...` so you never accidentally download a 50-video playlist.
