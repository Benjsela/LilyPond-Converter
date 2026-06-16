"""AI proofread: compare a rendered score against the original scan.

The verification loop is what makes the whole pipeline trustworthy. Comparing two
images measure-by-measure is far more reliable for a model than transcribing from
scratch, so this is where the AI earns its place.
"""
from __future__ import annotations

from pathlib import Path

from . import ai

_SYSTEM = """You are a meticulous music proofreader. You are given two images of the \
same passage: the ORIGINAL reference score and a RENDERED engraving produced from a \
transcription. Find every place the rendering does not match the original.

Work measure by measure. For each discrepancy report:
- the measure number (and staff/voice if relevant),
- what the original shows,
- what the rendering shows.

Focus on musical content: pitches, octaves, accidentals, rhythms/durations, ties,
rests, time/key signatures, missing or extra measures. Ignore pure layout/spacing,
font, and page-break differences — those don't matter.

If the two match, say so plainly. End with a short prioritized list of the most
important fixes. Be concrete; cite measure numbers."""


def proofread(original: Path, rendered: Path) -> str:
    """Return the model's discrepancy report comparing original vs rendered."""
    return ai.generate(
        system=_SYSTEM,
        blocks=[
            ai.text("ORIGINAL reference score:"),
            ai.image(original),
            ai.text("RENDERED engraving from the transcription:"),
            ai.image(rendered),
            ai.text("List every musical discrepancy, measure by measure."),
        ],
        max_tokens=8000,
        step="proofread",
    ).strip()
