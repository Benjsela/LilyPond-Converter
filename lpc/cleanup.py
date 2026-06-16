"""AI cleanup: turn raw musicxml2ly output into idiomatic, readable LilyPond.

This is a *text edit*, not a transcription — the model is reformatting code it can
see, so it can't invent notes the way it might when reading a score image. That is
exactly why this is a reliable place to use an LLM.
"""
from __future__ import annotations

from pathlib import Path

from . import ai

_SYSTEM = """You are an expert LilyPond engraver. You are given the raw output of \
`musicxml2ly`, which is correct but verbose and awkward. Rewrite it into clean, \
idiomatic, human-maintainable LilyPond.

Hard rules:
- NEVER change the musical content: pitches, durations, ties, slurs, dynamics,
  articulations, time/key signatures, and measure counts must be preserved exactly.
- You may improve ONLY the presentation: sensible variable names, \\relative blocks,
  consistent indentation, grouping into readable music expressions, removing
  redundant boilerplate and dead version cruft, and adding brief comments.
- Keep a valid \\version statement.
- Output ONLY the LilyPond source. No markdown fences, no commentary."""


def cleanup(ly: Path, out_dir: Path) -> Path:
    """Produce a cleaned `<name>.clean.ly`. Returns its path."""
    ly = Path(ly)
    source = ly.read_text()

    cleaned = ai.generate(
        system=_SYSTEM,
        blocks=[ai.text("Here is the raw musicxml2ly output. Rewrite it cleanly:\n\n"
                        + source)],
        max_tokens=16000,
        step="cleanup",
    ).strip()
    # Be forgiving if the model wrapped output in a code fence anyway.
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip() + "\n"

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (ly.stem + ".clean.ly")
    out.write_text(cleaned)
    return out
