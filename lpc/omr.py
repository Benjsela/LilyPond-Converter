"""OMR front-end: image / PDF -> MusicXML, via Audiveris.

This is the error-prone step of the whole pipeline. Audiveris produces a
*rough* MusicXML; the downstream cleanup + proofread steps exist to catch its
mistakes. For dense polyphonic scores (Bach fugues, thick piano writing) expect
to do correction work.

Audiveris is a Java app and is NOT installed by default. We locate it via, in
order:
  1. $AUDIVERIS_BIN  — explicit path to the launcher executable
  2. $AUDIVERIS_JAR  — path to audiveris.jar (run with `java -jar`)
  3. `audiveris` / `Audiveris` on PATH
  4. the macOS app bundle in /Applications or ~/Applications

Install: https://github.com/Audiveris/audiveris/releases (the macOS installer
bundles its own Java, so the system Java version doesn't matter).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".pdf"}

_APP_CANDIDATES = [
    Path("/Applications/Audiveris.app/Contents/MacOS/Audiveris"),
    Path.home() / "Applications/Audiveris.app/Contents/MacOS/Audiveris",
]


class AudiverisNotFound(RuntimeError):
    pass


def _launcher() -> list[str]:
    """Return the command prefix used to invoke Audiveris (without CLI args)."""
    explicit = os.environ.get("AUDIVERIS_BIN")
    if explicit:
        if not Path(explicit).exists():
            raise AudiverisNotFound(f"$AUDIVERIS_BIN points at a missing file: {explicit}")
        return [explicit]

    jar = os.environ.get("AUDIVERIS_JAR")
    if jar:
        if not Path(jar).exists():
            raise AudiverisNotFound(f"$AUDIVERIS_JAR points at a missing file: {jar}")
        java = shutil.which("java")
        if not java:
            raise AudiverisNotFound("$AUDIVERIS_JAR is set but no `java` on PATH.")
        return [java, "-jar", jar]

    for name in ("audiveris", "Audiveris"):
        found = shutil.which(name)
        if found:
            return [found]

    for cand in _APP_CANDIDATES:
        if cand.exists():
            return [str(cand)]

    raise AudiverisNotFound(
        "Audiveris not found. Install it from\n"
        "  https://github.com/Audiveris/audiveris/releases\n"
        "then either add it to PATH or set one of:\n"
        "  export AUDIVERIS_BIN=/Applications/Audiveris.app/Contents/MacOS/Audiveris\n"
        "  export AUDIVERIS_JAR=/path/to/audiveris.jar"
    )


def _find_export(out_dir: Path, since_mtime: float) -> Path | None:
    """Locate the MusicXML Audiveris just wrote (it nests output in a book folder)."""
    candidates: list[Path] = []
    for pattern in ("*.mxl", "*.musicxml", "*.xml"):
        candidates += out_dir.rglob(pattern)
    # Prefer files written by this run; fall back to newest overall.
    fresh = [p for p in candidates if p.stat().st_mtime >= since_mtime - 1]
    pool = fresh or candidates
    if not pool:
        return None
    return max(pool, key=lambda p: p.stat().st_mtime)


def recognize(image: Path, out_dir: Path, *, timeout: int | None = None) -> Path:
    """Run Audiveris in batch mode on `image`. Returns the exported MusicXML path.

    Output is typically a compressed `.mxl`, which `musicxml2ly` reads directly.
    """
    image = Path(image)
    if not image.exists():
        raise FileNotFoundError(image)
    if image.suffix.lower() not in IMAGE_SUFFIXES:
        raise ValueError(
            f"{image.suffix} is not a recognized image/PDF input for OMR "
            f"({', '.join(sorted(IMAGE_SUFFIXES))})"
        )

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cmd = _launcher() + ["-batch", "-export", "-output", str(out_dir), "--", str(image)]
    start = Path(out_dir).stat().st_mtime
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    log = (proc.stdout + proc.stderr).strip()
    if proc.returncode != 0:
        raise RuntimeError(f"Audiveris failed (exit {proc.returncode}):\n{log}")

    export = _find_export(out_dir, start)
    if export is None:
        raise RuntimeError(
            "Audiveris finished but no MusicXML (.mxl/.musicxml/.xml) was found "
            f"under {out_dir}.\nAudiveris log:\n{log}"
        )
    return export
