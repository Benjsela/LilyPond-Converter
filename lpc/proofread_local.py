"""Fully-local proofread: structured OMR-diff, no model, no network.

Compares two inputs and reports musical discrepancies. Each input may be:
  - an image/PDF      -> run OMR (Audiveris) to get MusicXML, then compare
  - a MusicXML file   -> use directly

Typical uses:
  - round-trip check:   proofread-local original_scan.png  output/piece.png
        (OMR the scan, OMR the rendered engraving, diff the two readings)
  - reference check:    proofread-local original_scan.png  reference.musicxml
        (diff the scan's OMR against an independent/known-good MusicXML)
  - pure MusicXML diff: proofread-local a.musicxml  b.musicxml   (no OMR needed)

Note on circularity: if the candidate MusicXML was itself produced by OMR of the
same scan, comparing it back against that scan's OMR is trivially identical and
proves nothing. For a meaningful local check, the two sides must come from
different reads — e.g. the round-trip variant above, or an independent reference.
"""
from __future__ import annotations

from pathlib import Path

from . import mxldiff, omr


def _as_score(path, work_dir) -> mxldiff.Score:
    path = Path(path)
    if path.suffix.lower() in omr.IMAGE_SUFFIXES:
        xml = omr.recognize(path, work_dir)
        return mxldiff.load(xml)
    return mxldiff.load(path)


def proofread_local(reference, candidate, work_dir) -> list[str]:
    """Diff `reference` vs `candidate` (each an image/PDF or MusicXML)."""
    ref = _as_score(reference, work_dir)
    cand = _as_score(candidate, work_dir)
    return mxldiff.compare(ref, cand)
