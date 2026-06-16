"""LilyPond .ly -> PNG / PDF, the deterministic render step (no AI).

PNG is what the proofread step diffs against the original scan; PDF is for you.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RenderResult:
    png: Path | None
    pdf: Path | None
    log: str


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise RuntimeError(
            f"`{tool}` not found on PATH. Install it: brew install lilypond"
        )
    return path


def render(ly: Path, out_dir: Path, *, png: bool = True, pdf: bool = True,
           resolution: int = 200) -> RenderResult:
    """Render a .ly file. Returns paths to the produced PNG/PDF."""
    ly = Path(ly)
    if not ly.exists():
        raise FileNotFoundError(ly)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_base = out_dir / ly.stem  # lilypond appends .png/.pdf

    tool = _require("lilypond")
    cmd = [tool, "-dno-point-and-click"]
    if png:
        # higher-res PNG so the vision model can read the engraving clearly
        cmd += ["--png", f"-dresolution={resolution}"]
    if pdf:
        cmd += ["--pdf"]
    cmd += [f"--output={out_base}", str(ly)]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    log = (proc.stdout + proc.stderr).strip()
    if proc.returncode != 0:
        raise RuntimeError(f"lilypond failed (exit {proc.returncode}):\n{log}")

    # NB: build paths by appending, not Path.with_suffix — stems like
    # "twinkle.clean" would otherwise have ".clean" stripped as a suffix.
    png_path = out_dir / (ly.stem + ".png") if png else None
    pdf_path = out_dir / (ly.stem + ".pdf") if pdf else None
    # Multi-page scores produce name-page1.png etc.; surface the first page.
    if png and png_path is not None and not png_path.exists():
        alt = sorted(out_dir.glob(f"{ly.stem}-page*.png"))
        png_path = alt[0] if alt else None
    if pdf and pdf_path is not None and not pdf_path.exists():
        pdf_path = None

    return RenderResult(png=png_path, pdf=pdf_path, log=log)
