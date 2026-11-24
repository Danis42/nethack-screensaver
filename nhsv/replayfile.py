"""The .nhsv replay file: lzma text, a JSON header line, then one line per frame. Standard library only.

Format 2. The header holds "styles", a list of [fg, bg, attr]. A frame line is the display time in ms,
then (after \\x1e) the changed rows separated by \\x1d, each "row:" followed by runs separated by \\x1f, each
"col,style,text". Every KEYFRAME_EVERY-th line starts with "k" and holds the whole screen (changes from a
blank screen), so a player can start anywhere by decoding from the nearest keyframe.
"""
import json
import lzma
import os
from pathlib import Path

from .cells import blank_frame

FORMAT = 3
KEYFRAME_EVERY = 2000


def _runs(row, prev, styles):
    """'col,style,text' runs of the cells of row that differ from prev."""
    out, c, width = [], 0, len(row)
    while c < width:
        if row[c] == prev[c]:
            c += 1
            continue
        st = styles.setdefault(row[c][1:], len(styles))
        start, text = c, []
        while c < width and row[c] != prev[c] and styles.setdefault(row[c][1:], len(styles)) == st:
            text.append(row[c][0])
            c += 1
        out.append(f"{start},{st},{''.join(text)}")
    return out


def write(path, header, frames, durations):
    styles, lines, prev = {}, [], None
    for i, (cells, d) in enumerate(zip(frames, durations)):
        key = i % KEYFRAME_EVERY == 0
        size = (len(cells[0]), len(cells))
        sized = key or prev is None or size != (len(prev[0]), len(prev))
        base = blank_frame(*size) if sized else prev
        rows = [f"{r}:" + "\x1f".join(_runs(cells[r], base[r], styles)) for r in range(len(cells))
                if cells[r] is not base[r] and cells[r] != base[r]]
        lines.append(("k" if key else "") + str(round(d * 1000)) + (f"@{size[0]}x{size[1]}" if sized else "")
                     + ("\x1e" + "\x1d".join(rows) if rows else ""))
        prev = cells
    head = {**header, "format": FORMAT, "frames": len(frames), "keyframe_every": KEYFRAME_EVERY,
            "styles": [list(s) for s in sorted(styles, key=styles.get)]}
    path = Path(path)
    part = path.with_name(path.name + ".part")  # renamed when complete: a stopped build leaves no broken replay
    try:
        with lzma.open(part, "wt", encoding="utf-8", preset=9 | lzma.PRESET_EXTREME) as f:
            f.write(json.dumps(head) + "\n" + "\n".join(lines) + "\n")
        os.replace(part, path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


class Replay:
    def __init__(self, header, lines):
        self.header, self._lines, self.count = header, lines, len(lines)
        self._styles = [tuple(s) for s in header["styles"]]
        self._every = header["keyframe_every"]

    def _apply(self, cells, body, copy):
        styles = self._styles
        for part in body.split("\x1d"):
            r, runs = part.split(":", 1)
            r = int(r)
            row = cells[r][:] if copy else cells[r]
            for run in runs.split("\x1f"):
                c, st, text = run.split(",", 2)
                c, style = int(c), styles[int(st)]
                for j, ch in enumerate(text):
                    row[c + j] = (ch, *style)
            cells[r] = row

    def frames(self, start=0):
        """Yield (cells, seconds) for every frame from start, as full frames.

        Decoding begins at the keyframe at or before start; frames before start are applied to one grid in
        place. After that only changed rows are copied, so unchanged rows are shared between frames and a
        yielded frame never changes.
        """
        cells = None
        for i in range(start - start % self._every, self.count):
            line = self._lines[i]
            key = line.startswith("k")
            head, _, body = line[key:].partition("\x1e")
            d, _, size = head.partition("@")
            if size:
                width, height = size.split("x")
                cells = blank_frame(int(width), int(height))
            elif i >= start:
                cells = cells[:]
            if body:
                self._apply(cells, body, copy=i >= start and not size)
            if i >= start:
                yield cells, int(d) / 1000


def _check(header, path):
    if not isinstance(header, dict) or header.get("format") != FORMAT:
        raise ValueError(f"unknown replay format in {path}")
    return header


def read_header(path):
    """The header alone, without decoding the frames."""
    try:
        with lzma.open(path, "rt", encoding="utf-8") as f:
            header = json.loads(f.readline())
    except (lzma.LZMAError, EOFError, OSError, ValueError) as e:  # missing, empty, not lzma, or no JSON header
        raise ValueError(f"damaged replay {path}: {e}") from e
    return _check(header, path)


def read(path):
    try:
        with lzma.open(path, "rt", encoding="utf-8") as f:
            lines = f.read().split("\n")
        header = json.loads(lines[0])
    except (lzma.LZMAError, EOFError, OSError, ValueError, IndexError) as e:  # missing, not lzma, no JSON header
        raise ValueError(f"damaged replay {path}: {e}") from e
    if lines and lines[-1] == "":
        lines.pop()
    return Replay(_check(header, path), lines[1:])
