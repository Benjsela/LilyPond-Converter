# Handoff — LilyPondConverter

_Last updated: 2026-06-15. Read this first when resuming._

## What this project is

A pipeline to convert existing sheet music (scans / PDFs of classical scores)
into clean, idiomatic **LilyPond** source. Core idea: the hard, error-prone step
is image→MusicXML (OMR); MusicXML→LilyPond is deterministic; AI is used only for
*cleanup* and *proofreading by comparison*, which are reliable uses.

```
 scan/PDF ─①OMR→ MusicXML ─②convert→ raw .ly ─③cleanup→ clean .ly ─④render→ PNG/PDF ─⑤proofread→ report ⟲
```

## ⚠️ Immediate situation (why you're restarting)

You installed **Audiveris** (the OMR engine for step ①) and the install appears
to have **crashed**. As of this handoff, Audiveris is **not detectable anywhere
on the Mac** — checked PATH, /Applications, ~/Applications, ~/Downloads, /opt,
/usr/local, home dir, mounted volumes, Spotlight, and Homebrew.

You confirmed you intended to install the **macOS app on this Mac** (not the
Linux VM). So after restart:

1. Re-run / complete the Audiveris install from
   https://github.com/Audiveris/audiveris/releases (the macOS installer bundles
   its own Java, so your system Java 11 doesn't matter).
2. Confirm where it landed, e.g.:
   ```sh
   ls -d /Applications/Audiveris*.app
   mdfind -name Audiveris
   ```
3. Point the pipeline at it (PATH, or an env var):
   ```sh
   export AUDIVERIS_BIN=/Applications/Audiveris.app/Contents/MacOS/Audiveris
   ```
4. Smoke-test discovery:
   ```sh
   python3 pipeline.py omr output/twinkle.clean.png   # should run OMR, not "not found"
   ```

**Nothing else is blocked on this.** Audiveris is only needed for step ① (and for
`proofread-local` when a side is an image). Everything else works without it.

## Status of each stage

| # | Stage | Command | Status |
|---|-------|---------|--------|
| ① | OMR (image/PDF → MusicXML) | `omr` | Code done & wired; **Audiveris not installed (crashed)** |
| ② | convert (MusicXML → .ly) | `convert` | ✅ done & verified |
| ③ | cleanup (raw .ly → idiomatic .ly) | `cleanup` | ✅ done; **local backend tested** (qwen2.5-coder:7b), Claude also available |
| ④ | render (.ly → PNG/PDF) | `render` | ✅ done & verified (fixed a multi-dot-stem bug) |
| ⑤ | proofread — local OMR-diff | `proofread-local`, `mxldiff` | ✅ **engine done & tested** (needs Audiveris only when a side is an image) |
| ⑤ | proofread — AI vision | `proofread` | Code done; **untested** — needs `ANTHROPIC_API_KEY` |

## What's verified working (all reproducible now)

- `convert` + `render` on `input/twinkle.musicxml` → correct engraving.
- **Local cleanup**: `LPC_CLEANUP_BACKEND=local LPC_LOCAL_MODEL=qwen2.5-coder:7b
  python3 pipeline.py cleanup work/twinkle.ly` → idiomatic .ly, notes byte-identical,
  ~32s. (Ollama is installed and running with several code models.)
- **mxldiff engine**: catches planted errors precisely —
  `python3 pipeline.py mxldiff input/twinkle.musicxml input/twinkle_err.musicxml`
  reports the pitch error (m3) and duration error (m4); identical files report none.

## Two proofread paths (by design)

- **`proofread` (AI vision)** — a model compares two *images*. Best on Claude;
  local VLMs are weak at reading dense notation. Needs `ANTHROPIC_API_KEY`.
- **`proofread-local` (OMR-diff)** — parse both sides to MusicXML, diff
  structurally. Fully local, deterministic. Accepts image/PDF (→OMR) or MusicXML
  on either side. **Avoid the circular check**: don't diff an OMR-derived
  candidate back against the same scan's OMR — use the round-trip
  (`proofread-local scan.png output/piece.png`) or an independent reference.

## Backend config (AI steps)

Set per-step or globally (see `.env.example`):
```sh
export LPC_BACKEND=claude            # global default: claude | local
export LPC_CLEANUP_BACKEND=local     # per-step override
export LPC_PROOFREAD_BACKEND=claude
export ANTHROPIC_API_KEY=sk-ant-...  # for claude backend
export LPC_LOCAL_MODEL=qwen2.5-coder:7b
export LPC_LOCAL_BASE_URL=http://localhost:11434/v1   # Ollama default
```
Claude model in use: `claude-opus-4-8`. **No API key is set yet** — that's the
only thing blocking the AI-vision proofread test.

## Environment facts

- LilyPond 2.24.4 + musicxml2ly: installed (`/opt/homebrew/bin`).
- Python 3.11 (pyenv). Pipeline core uses **stdlib only**; `anthropic` needed
  only for the Claude backend (`pip install -r requirements.txt`).
- Ollama installed & running; local models include qwen2.5-coder:7b/32b,
  devstral-small-2:24b, deepseek-coder-v2, qwen3:32b, etc. **No vision (VLM)
  model pulled.**
- Java 11 (Corretto) — too old for building Audiveris from source (needs 17+),
  but the macOS app bundles its own Java.

## Project layout

```
pipeline.py            CLI: omr | convert | render | cleanup | proofread |
                            mxldiff | proofread-local | run
lpc/omr.py             ① Audiveris wrapper (4-way discovery)
lpc/convert.py         ② musicxml2ly wrapper
lpc/cleanup.py         ③ AI cleanup (uses lpc/ai.py)
lpc/render.py          ④ lilypond wrapper
lpc/proofread.py       ⑤ AI vision proofread (uses lpc/ai.py)
lpc/mxldiff.py         ⑤ structured MusicXML diff engine (local)
lpc/proofread_local.py ⑤ OMR-diff wrapper (image→OMR or MusicXML)
lpc/ai.py              backend dispatcher: claude | local (OpenAI-compatible)
input/                 sample.musicxml, twinkle.musicxml, twinkle_err.musicxml
work/ output/          intermediates / renders
README.md .env.example requirements.txt .gitignore
```

## Suggested next steps (in order)

1. **After restart:** finish the Audiveris install, set `AUDIVERIS_BIN`, smoke-test
   `python3 pipeline.py omr <some image>`.
2. **First real local round-trip:** take an actual score image →
   `python3 pipeline.py run <scan.png> --cleanup` (local cleanup), then
   `python3 pipeline.py proofread-local <scan.png> output/<name>.png`.
3. **Claude-vision proofread (the other path you wanted):** set
   `ANTHROPIC_API_KEY`, run `python3 pipeline.py proofread <scan.png>
   output/<name>.png`. Use sparingly — each call sends two images.
4. **Optional, discussed but not built:** wire both proofread paths into `run`
   behind `--proofread local|claude`; add an `oemer` OMR engine (pip-installable,
   no Java) behind `--engine`; add a measure/system chunking helper for
   proofreading dense scores one system at a time.

## Not yet a git repo

This directory is **not** under version control. Consider `git init` so the
handoff/state is snapshotted before further changes.
```
