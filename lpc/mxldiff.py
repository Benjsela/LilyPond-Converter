"""Structured MusicXML comparison — the engine for the fully-local proofread.

Instead of asking a vision model to eyeball two score images, we parse two
MusicXML files into a normalized note sequence and diff them measure by measure.
Deterministic, inspectable, no model, no network.

Stdlib only (xml.etree + zipfile, so it also reads compressed .mxl).

Limitations (v1): events are compared positionally within each measure in
document order. Heavily multi-voiced measures (independent simultaneous voices
with backup/forward) may mis-align; pitches, durations, rests, chords, measure
counts, and time/key signatures are all compared.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Event:
    voice: str
    is_rest: bool
    is_chord: bool
    step: str | None
    alter: int
    octave: int | None
    dur_q: float  # duration in quarter notes

    def pitch(self) -> str:
        if self.is_rest:
            return "rest"
        acc = "#" * self.alter if self.alter > 0 else "b" * (-self.alter)
        return f"{self.step}{acc}{self.octave}"

    def label(self) -> str:
        tag = "chord:" if self.is_chord else ""
        return f"{tag}{self.pitch()}/{self.dur_q:g}"


@dataclass
class Measure:
    number: str
    time: tuple[int, int] | None
    key: int | None
    events: list[Event]


@dataclass
class Part:
    id: str
    measures: list[Measure]


@dataclass
class Score:
    parts: list[Part]


# --- XML helpers (namespace-tolerant) ----------------------------------------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find(el, name):
    for c in list(el):
        if _local(c.tag) == name:
            return c
    return None


def _children(el, name):
    return [c for c in list(el) if _local(c.tag) == name]


def _text(el, name):
    c = _find(el, name)
    return c.text.strip() if (c is not None and c.text and c.text.strip()) else None


# --- loading -----------------------------------------------------------------

def load(path) -> Score:
    """Parse a MusicXML file (.xml / .musicxml / compressed .mxl) into a Score."""
    path = Path(path)
    data = _read_xml_bytes(path)
    root = ET.fromstring(data)
    return _parse_score(root)


def _read_xml_bytes(path: Path) -> bytes:
    if path.suffix.lower() == ".mxl" or zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return z.read(_mxl_rootfile(z))
    return path.read_bytes()


def _mxl_rootfile(z: zipfile.ZipFile) -> str:
    try:
        croot = ET.fromstring(z.read("META-INF/container.xml"))
        for rf in croot.iter():
            if _local(rf.tag) == "rootfile" and rf.get("full-path"):
                return rf.get("full-path")
    except KeyError:
        pass
    for name in z.namelist():
        if name.lower().endswith(".xml") and not name.startswith("META-INF"):
            return name
    raise ValueError("no MusicXML rootfile found inside the .mxl archive")


def _parse_score(root) -> Score:
    parts: list[Part] = []
    for part_el in _children(root, "part"):
        pid = part_el.get("id", "")
        measures: list[Measure] = []
        divisions, time, key = 1, None, None  # persist across measures
        for m_el in _children(part_el, "measure"):
            num = m_el.get("number", "?")
            events: list[Event] = []
            for child in list(m_el):
                tag = _local(child.tag)
                if tag == "attributes":
                    d = _text(child, "divisions")
                    if d:
                        divisions = int(d)
                    t = _find(child, "time")
                    if t is not None:
                        b, bt = _text(t, "beats"), _text(t, "beat-type")
                        if b and bt:
                            time = (int(b), int(bt))
                    k = _find(child, "key")
                    if k is not None:
                        f = _text(k, "fifths")
                        if f is not None:
                            key = int(f)
                elif tag == "note":
                    events.append(_parse_note(child, divisions))
            measures.append(Measure(num, time, key, events))
        parts.append(Part(pid, measures))
    return Score(parts)


def _parse_note(note, divisions: int) -> Event:
    is_chord = _find(note, "chord") is not None
    is_rest = _find(note, "rest") is not None
    voice = _text(note, "voice") or "1"
    dur_text = _text(note, "duration")
    dur_q = round(int(dur_text) / divisions, 4) if dur_text else 0.0

    step = alter = octave = None
    alter = 0
    p = _find(note, "pitch")
    if p is not None:
        step = _text(p, "step")
        a = _text(p, "alter")
        alter = int(float(a)) if a else 0
        o = _text(p, "octave")
        octave = int(o) if o else None
    return Event(voice, is_rest, is_chord, step, alter, octave, dur_q)


# --- comparison --------------------------------------------------------------

def _fmt_time(t):
    return f"{t[0]}/{t[1]}" if t else "?"


def compare(a: Score, b: Score) -> list[str]:
    """Return a list of human-readable musical differences. Empty == match.

    By convention A is the reference (e.g. the original score's OMR) and B is the
    candidate under test.
    """
    out: list[str] = []
    if len(a.parts) != len(b.parts):
        out.append(f"part count differs: reference={len(a.parts)} candidate={len(b.parts)}")

    for pi, (pa, pb) in enumerate(zip(a.parts, b.parts), 1):
        prefix = "" if len(a.parts) == 1 else f"part {pi} "
        if len(pa.measures) != len(pb.measures):
            out.append(f"{prefix}measure count differs: "
                       f"reference={len(pa.measures)} candidate={len(pb.measures)}")

        for ma, mb in zip(pa.measures, pb.measures):
            num = ma.number
            if ma.time != mb.time:
                out.append(f"{prefix}m{num}: time signature "
                           f"reference={_fmt_time(ma.time)} candidate={_fmt_time(mb.time)}")
            if ma.key != mb.key:
                out.append(f"{prefix}m{num}: key (fifths) "
                           f"reference={ma.key} candidate={mb.key}")

            ea, eb = ma.events, mb.events
            if len(ea) != len(eb):
                out.append(f"{prefix}m{num}: note count "
                           f"reference={len(ea)} candidate={len(eb)}")
            for i, (xa, xb) in enumerate(zip(ea, eb), 1):
                if xa.label() != xb.label():
                    out.append(f"{prefix}m{num} note {i}: "
                               f"reference={xa.label()} candidate={xb.label()}")
    return out
