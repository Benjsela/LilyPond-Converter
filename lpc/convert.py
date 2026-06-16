"""MusicXML -> LilyPond, the deterministic core (no AI).

Wraps LilyPond's bundled `musicxml2ly`. This step is reliable; it does not
invent notes. Anything wrong in the output came from the MusicXML / OMR upstream.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class ToolNotFound(RuntimeError):
    pass


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise ToolNotFound(
            f"`{tool}` not found on PATH. Install LilyPond (it ships with "
            f"musicxml2ly): brew install lilypond"
        )
    return path


def convert(musicxml: Path, out_dir: Path) -> Path:
    """Convert a MusicXML file to a .ly file. Returns the path to the .ly."""
    musicxml = Path(musicxml)
    if not musicxml.exists():
        raise FileNotFoundError(musicxml)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_ly = out_dir / (musicxml.stem + ".ly")

    tool = _require("musicxml2ly")
    # musicxml2ly writes <output>.ly ; --output takes the .ly path directly.
    cmd = [tool, "--output", str(out_ly), str(musicxml)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"musicxml2ly failed (exit {proc.returncode}):\n{proc.stderr.strip()}"
        )
    if not out_ly.exists():
        raise RuntimeError(
            f"musicxml2ly reported success but {out_ly} was not created.\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return out_ly
