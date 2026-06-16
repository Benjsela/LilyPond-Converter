# LilyPondConverter

A pipeline for converting existing sheet music (scans/PDFs of classical scores) into
clean, idiomatic [LilyPond](https://lilypond.org/) source.

## The pipeline

```
  (image / scan)
        │
        ▼
   ┌─────────┐   OMR (optical music recognition)   ← external: Audiveris, etc.
   │ MusicXML │   produces a .musicxml / .xml file
   └─────────┘
        │
        ▼  convert        musicxml2ly      [deterministic — no AI]
   ┌─────────┐
   │  raw .ly │
   └─────────┘
        │
        ▼  cleanup         Claude (opus 4.8)  [AI — optional]
   ┌──────────┐
   │ clean .ly │   idiomatic, readable LilyPond
   └──────────┘
        │
        ▼  render          lilypond           [deterministic]
   ┌───────────────┐
   │ PNG / PDF out  │
   └───────────────┘
        │
        ▼  proofread       Claude vision      [AI — optional]
   compare rendered output to the original scan, list discrepancies
   ──────────────────────► loop until clean
```

**Where the reliability lives:** image → MusicXML (OMR) is the hard, error-prone
step. MusicXML → LilyPond is solved and deterministic (`musicxml2ly`). The AI's job
here is *cleanup* and *proofreading by comparison* — both far more reliable than
asking a model to transcribe a dense score from scratch.

> **Tip for classical music:** before transcribing an image, check whether the work
> already exists digitally — the [Mutopia Project](https://www.mutopiaproject.org/)
> has free scores already in LilyPond, and IMSLP / MuseScore often have MusicXML you
> can feed straight into `convert`. OCR'ing a Bach prelude that already exists as
> clean MusicXML is wasted effort.

## Install

System tools (already present on this machine):

```sh
brew install lilypond        # provides lilypond + musicxml2ly
```

Python deps (for the AI proofreading/cleanup steps):

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # only needed for cleanup/proofread
```

### Choosing the AI backend (Claude or a local model)

The `cleanup` and `proofread` steps run through a pluggable backend, selectable
per step. See `.env.example` for all knobs. The recommended split:

```sh
# cleanup is text-only LilyPond reformatting — a local code model handles it well:
export LPC_CLEANUP_BACKEND=local
export LPC_LOCAL_MODEL=qwen2.5-coder:7b      # via Ollama: `ollama pull qwen2.5-coder`

# proofreading needs to read dense notation in images — keep this on Claude:
export LPC_PROOFREAD_BACKEND=claude
export ANTHROPIC_API_KEY=sk-ant-...
```

`local` works with any OpenAI-compatible server (Ollama, LM Studio, llama.cpp,
vLLM) — set `LPC_LOCAL_BASE_URL` (default `http://localhost:11434/v1`, Ollama).
**Feasibility:** local models do **cleanup** credibly (bigger = safer — a 7B may
occasionally alter a note, so the proofread loop matters).

### Two ways to proofread

| | `proofread` (AI vision) | `proofread-local` (OMR-diff) |
|---|---|---|
| How | a model compares two **images** | parse both sides to **MusicXML**, diff structurally |
| Reads notation via | the model's own vision | a purpose-built OMR engine (Audiveris) |
| Backend | Claude (best), or a local VLM (weak at notation) | fully local, deterministic, no model |
| Output | prose discrepancy report | exact per-note differences w/ measure numbers |

`proofread-local` accepts an image/PDF (→ OMR) or a MusicXML on **either** side:

```sh
# round-trip: OMR the scan, OMR the rendered engraving, diff the two readings
python pipeline.py proofread-local original.png output/piece.png

# reference check: scan's OMR vs a known-good / independent MusicXML
python pipeline.py proofread-local original.png reference.musicxml

# pure structured diff of two MusicXML files (no OMR, no install needed)
python pipeline.py mxldiff a.musicxml b.musicxml
```

> **Avoid the circular check:** if the candidate MusicXML was itself produced by
> OMR of the same scan, diffing it back against that scan's OMR is trivially
> identical and proves nothing. Use the round-trip variant, or an independent
> reference, so the two sides come from different reads.

### OMR front-end (image → MusicXML)

Only needed if you're starting from a scan/photo rather than existing MusicXML.
The pipeline wraps [Audiveris](https://github.com/Audiveris/audiveris) (free, open
source). It isn't on Homebrew — install the release for your platform:

- Download: https://github.com/Audiveris/audiveris/releases
  The macOS installer bundles its own Java, so your system Java version doesn't
  matter. (Building from source instead needs Java 17+.)

Then make the pipeline able to find it — add it to PATH, or point an env var at it:

```sh
export AUDIVERIS_BIN=/Applications/Audiveris.app/Contents/MacOS/Audiveris
# or, if you have the jar:  export AUDIVERIS_JAR=/path/to/audiveris.jar
```

Audiveris output is a *rough* MusicXML — that's what the `cleanup` and `proofread`
steps are for. Commercial OMR (PhotoScore, SmartScore, ScanScore) is more accurate
on dense scores; [oemer](https://github.com/BreezeWhite/oemer) is a pip-installable
deep-learning alternative with no Java dependency.

## Usage

```sh
# OMR — only if starting from a scan (needs Audiveris installed):
python pipeline.py omr input/prelude.png                   # -> work/prelude.mxl

# Deterministic core (works without an API key):
python pipeline.py convert input/prelude.musicxml          # -> work/prelude.ly
python pipeline.py render  work/prelude.ly                 # -> output/prelude.{png,pdf}

# cleanup (AI: claude or local code model):
python pipeline.py cleanup   work/prelude.ly               # -> work/prelude.clean.ly

# proofread — two ways:
#   (a) AI vision: compare original scan vs rendered engraving
python pipeline.py proofread input/prelude.png output/prelude.png
#   (b) fully local OMR-diff: structured MusicXML comparison, no model
python pipeline.py proofread-local input/prelude.png output/prelude.png
python pipeline.py mxldiff a.musicxml b.musicxml           # raw structured diff

# Whole thing end to end. Accepts MusicXML or an image/PDF (runs OMR first).
# --original enables the proofread loop against the reference scan.
python pipeline.py run input/prelude.png --original input/prelude.png --cleanup
python pipeline.py run input/prelude.musicxml --original input/prelude.png
```

Run `python pipeline.py --help` for all options.

## Layout

```
input/    your source files (MusicXML, and the original scan images for proofreading)
work/     intermediate .ly files
output/   rendered PNG / PDF
lpc/      the pipeline modules
```
