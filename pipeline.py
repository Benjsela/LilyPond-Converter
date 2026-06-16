#!/usr/bin/env python3
"""LilyPondConverter — orchestrate the image→MusicXML→LilyPond pipeline.

Subcommands:
  omr              image/PDF -> MusicXML      (external: Audiveris)
  convert          MusicXML -> .ly            (deterministic, musicxml2ly)
  render           .ly -> PNG/PDF             (deterministic, lilypond)
  cleanup          raw .ly -> idiomatic .ly   (AI: claude or local)
  proofread        compare two images         (AI vision: claude or local VLM)
  mxldiff          diff two MusicXML files    (deterministic, local)
  proofread-local  OMR-diff proofread         (deterministic, local; OMR needed for images)
  run              [omr] convert [+cleanup] +render [+proofread] end to end
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "work"
OUTPUT = ROOT / "output"


def _err(msg: str) -> int:
    print(f"error: {msg}", file=sys.stderr)
    return 1


def cmd_convert(args) -> int:
    from lpc import convert
    try:
        ly = convert.convert(Path(args.musicxml), args.work)
    except Exception as e:
        return _err(str(e))
    print(f"converted -> {ly}")
    return 0


def cmd_render(args) -> int:
    from lpc import render
    try:
        res = render.render(Path(args.ly), args.out,
                            png=not args.no_png, pdf=not args.no_pdf)
    except Exception as e:
        return _err(str(e))
    if res.png:
        print(f"rendered PNG -> {res.png}")
    if res.pdf:
        print(f"rendered PDF -> {res.pdf}")
    if not res.png and not res.pdf:
        print("rendered (no output files located — check the log above)")
    return 0


def cmd_omr(args) -> int:
    from lpc import omr
    try:
        xml = omr.recognize(Path(args.image), args.work, timeout=args.timeout)
    except Exception as e:
        return _err(str(e))
    print(f"recognized -> {xml}")
    return 0


def cmd_cleanup(args) -> int:
    from lpc import cleanup
    try:
        out = cleanup.cleanup(Path(args.ly), args.work)
    except Exception as e:
        return _err(str(e))
    print(f"cleaned -> {out}")
    return 0


def cmd_proofread(args) -> int:
    from lpc import proofread
    try:
        report = proofread.proofread(Path(args.original), Path(args.rendered))
    except Exception as e:
        return _err(str(e))
    print(report)
    return 0


def _print_diffs(diffs: list[str]) -> int:
    if not diffs:
        print("no musical differences ✓")
        return 0
    print(f"{len(diffs)} difference(s) found:")
    for d in diffs:
        print(f"  - {d}")
    return 1  # nonzero == differences found (like `diff`), not an error


def cmd_mxldiff(args) -> int:
    from lpc import mxldiff
    try:
        ref = mxldiff.load(Path(args.reference))
        cand = mxldiff.load(Path(args.candidate))
    except Exception as e:
        return _err(str(e))
    return _print_diffs(mxldiff.compare(ref, cand))


def cmd_proofread_local(args) -> int:
    from lpc import proofread_local
    try:
        diffs = proofread_local.proofread_local(args.reference, args.candidate, args.work)
    except Exception as e:
        return _err(str(e))
    return _print_diffs(diffs)


def cmd_run(args) -> int:
    from lpc import convert, render, omr
    try:
        source = Path(args.input)
        # If given an image/PDF, run OMR first to get MusicXML.
        if source.suffix.lower() in omr.IMAGE_SUFFIXES:
            source = omr.recognize(source, args.work, timeout=args.timeout)
            print(f"recognized -> {source}")

        ly = convert.convert(source, args.work)
        print(f"converted -> {ly}")

        if args.cleanup:
            from lpc import cleanup
            ly = cleanup.cleanup(ly, args.work)
            print(f"cleaned -> {ly}")

        res = render.render(ly, args.out)
        if res.png:
            print(f"rendered PNG -> {res.png}")
        if res.pdf:
            print(f"rendered PDF -> {res.pdf}")

        if args.original:
            if not res.png:
                return _err("no rendered PNG to proofread against")
            from lpc import proofread
            print("\n--- proofread report ---")
            print(proofread.proofread(Path(args.original), res.png))
    except Exception as e:
        return _err(str(e))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pipeline", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    o = sub.add_parser("omr", help="image/PDF -> MusicXML (Audiveris)")
    o.add_argument("image")
    o.add_argument("--work", type=Path, default=WORK)
    o.add_argument("--timeout", type=int, default=None,
                   help="seconds before giving up on Audiveris (default: none)")
    o.set_defaults(func=cmd_omr)

    c = sub.add_parser("convert", help="MusicXML -> .ly")
    c.add_argument("musicxml")
    c.add_argument("--work", type=Path, default=WORK)
    c.set_defaults(func=cmd_convert)

    r = sub.add_parser("render", help=".ly -> PNG/PDF")
    r.add_argument("ly")
    r.add_argument("--out", type=Path, default=OUTPUT)
    r.add_argument("--no-png", action="store_true")
    r.add_argument("--no-pdf", action="store_true")
    r.set_defaults(func=cmd_render)

    cl = sub.add_parser("cleanup", help="raw .ly -> idiomatic .ly (AI)")
    cl.add_argument("ly")
    cl.add_argument("--work", type=Path, default=WORK)
    cl.set_defaults(func=cmd_cleanup)

    pr = sub.add_parser("proofread", help="compare original vs rendered image (AI vision)")
    pr.add_argument("original")
    pr.add_argument("rendered")
    pr.set_defaults(func=cmd_proofread)

    md = sub.add_parser("mxldiff", help="structured diff of two MusicXML files (local)")
    md.add_argument("reference")
    md.add_argument("candidate")
    md.set_defaults(func=cmd_mxldiff)

    pl = sub.add_parser("proofread-local",
                        help="OMR-diff proofread: image/PDF or MusicXML on each side (local)")
    pl.add_argument("reference", help="original scan (image/PDF) or a MusicXML")
    pl.add_argument("candidate", help="rendered image/PDF or a MusicXML")
    pl.add_argument("--work", type=Path, default=WORK)
    pl.set_defaults(func=cmd_proofread_local)

    rn = sub.add_parser("run", help="full pipeline")
    rn.add_argument("input", help="MusicXML, or an image/PDF (runs OMR first)")
    rn.add_argument("--original", help="original scan image, enables proofreading")
    rn.add_argument("--cleanup", action="store_true", help="run the AI cleanup step")
    rn.add_argument("--timeout", type=int, default=None, help="OMR timeout in seconds")
    rn.add_argument("--work", type=Path, default=WORK)
    rn.add_argument("--out", type=Path, default=OUTPUT)
    rn.set_defaults(func=cmd_run)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
