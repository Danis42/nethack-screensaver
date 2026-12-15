"""nhsv: play recorded NetHack games in the terminal. Standard library only."""
import argparse
import json
import os
import random
import select
import shutil
import signal
import sys
import time
from pathlib import Path

from . import replayfile
from .cells import BLANK, BOLD, H, REVERSE, W
from .layout import fit_body, shorten_cells
from .config import data_dir, load_config, state_dir

COLORS = {"black": 0, "red": 1, "green": 2, "brown": 3, "blue": 4, "magenta": 5, "cyan": 6, "white": 7}
TOO_SMALL = "Terminal too small for NetHack (need 80x24)"
NO_REPLAYS = "No replays found: run the NHSV installer again"


def _color(name, base):
    if name in COLORS:
        return str(base + COLORS[name])
    if len(name) == 6:  # pyte gives 256-colour and true-colour values as hex
        try:
            return f"{base + 8};2;{int(name[0:2], 16)};{int(name[2:4], 16)};{int(name[4:6], 16)}"
        except ValueError:  # not hex: use the default colour
            return None
    return None


def _sgr(fg, bg, attr):
    codes = ["0"]
    if attr & BOLD:
        codes.append("1")
    if attr & REVERSE:
        codes.append("7")
    codes += [c for c in (_color(fg, 30), _color(bg, 40)) if c]
    return "\x1b[" + ";".join(codes) + "m"


def render(prev, cells, offset_row, offset_col):
    """ANSI text that changes the screen from prev (None: blank) to cells."""
    out, style, cursor = [], None, None
    for r in range(len(cells)):
        if prev is not None and prev[r] is cells[r]:
            continue
        for c in range(len(cells[r])):
            cell = cells[r][c]
            if prev is not None and prev[r][c] == cell:
                continue
            if cell[1:] != style:
                style = cell[1:]
                out.append(_sgr(*style))
            if cursor != (r, c):
                out.append(f"\x1b[{offset_row + r + 1};{offset_col + c + 1}H")
            out.append(cell[0])
            cursor = (r, c + 1)
    return "".join(out)


def view(cells, cols, rows):
    """The frame as shown on a cols x rows terminal: as it is when it fits, else fitted (layout.fit_body)."""
    height, width = len(cells), len(cells[0])
    if width <= cols and height <= rows:
        return cells
    tw, th = max(W, min(width, cols)), max(H, min(height, rows))
    return fit_body(cells, height - 2, tw, th - 2) + [_status_line(row, tw) for row in cells[-2:]]


def _status_line(row, width):
    """A status row in width columns: as drawn when it fits, else shortened like at prep, keeping its colours."""
    if len("".join(c[0] for c in row).rstrip()) > width:
        row = shorten_cells(row, width)
    return (row[:width] + [BLANK] * (width - len(row)))[:width]


PAUSED = " PAUSED "
KEYS = {"p": "p", "P": "p", "r": "r", "l": "l"}  # from the launcher: pause, step right (forward), step left (back)


class Keys:
    """Control keys from the launcher (a pipe on stdin). Without a pipe, or after its end, waiting just sleeps."""

    def __init__(self, stream=None, sleep=time.sleep):
        self.stream = stream  # kept, so its file descriptor stays open
        self.fd = stream.fileno() if stream is not None and not stream.isatty() else None
        self.sleep, self.pending = sleep, []

    def wait(self, timeout):
        """The next key within timeout seconds (None: wait until a key), or None when none came."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while not self.pending:
            left = None if deadline is None else max(0.0, deadline - time.monotonic())
            if self.fd is None:
                if left is None:
                    return None  # nothing can arrive: do not block forever
                self.sleep(left)
                return None
            ready, _, _ = select.select([self.fd], [], [], left)
            if not ready:
                return None
            data = os.read(self.fd, 64)
            if not data:  # the launcher closed the pipe
                self.fd = None
                continue
            self.pending += [KEYS[ch] for ch in data.decode("latin-1") if ch in KEYS]
            if not self.pending and left == 0.0:
                return None
        return self.pending.pop(0)


class _NoKeys:
    def __init__(self, sleep):
        self.sleep = sleep

    def wait(self, timeout):
        if timeout:
            self.sleep(timeout)
        return None


def play(out, replay, start_frame, cfg, sleep=time.sleep, size=None, on_frame=lambda i: None, keys=None):
    """Play replay from start_frame; returns the index of the last frame shown.

    Keys: p pauses and resumes; while paused, r shows the next frame and l the previous one.
    """
    keys = keys or _NoKeys(sleep)
    term = (lambda: size) if size else (lambda: shutil.get_terminal_size((80, 24)))
    cols, rows = term()
    if cols < W or rows < H:
        out.write("\x1b[0m\x1b[2J\x1b[1;1H" + TOO_SMALL)
        out.flush()
        sleep(cfg.end_pause)
        return start_frame
    prev, last, pos, paused, geom = None, start_frame, start_frame, False, None
    orow = ocol = 0
    shown = None
    frames = replay.frames(pos)
    while True:
        try:
            cells, d = next(frames)
        except StopIteration:
            break
        cols, rows = term()
        shown = view(cells, cols, rows)
        g = (len(shown[0]), len(shown), cols, rows)
        if g != geom:  # new frame size or terminal size: clear and centre again
            geom, prev = g, None
            orow, ocol = max(0, (rows - len(shown)) // 2), max(0, (cols - len(shown[0])) // 2)
            out.write("\x1b[0m\x1b[2J")
        marker = f"\x1b[0;7m\x1b[{orow + 1};{ocol + len(shown[0]) - len(PAUSED) + 1}H{PAUSED}"
        out.write(render(prev, shown, orow, ocol) + (marker if paused else ""))
        out.flush()
        prev, last = shown, pos
        on_frame(pos)
        nxt, deadline = pos + 1, time.monotonic() + d
        while True:
            key = keys.wait(None if paused else max(0.0, deadline - time.monotonic()))
            if key is None:  # the frame's time is up (while paused: no key source left)
                break
            if key == "p":
                paused = not paused
                if not paused:
                    out.write(render([[None] * len(shown[0])] + prev[1:], shown, orow, ocol))  # remove the marker
                    break
                out.write(marker)
                out.flush()
            elif paused and key == "r":
                break
            elif paused and key == "l":
                nxt = max(pos - 1, 0)
                frames, prev = replay.frames(nxt), None  # redraw the whole screen
                break
        pos = nxt
    width, height = (len(shown[0]), len(shown)) if shown else (W, H)
    out.write(f"\x1b[0m\x1b[{orow + height};{ocol + 1}H\x1b[2K{replay.header.get('credit', '')[:width]}")
    out.flush()
    sleep(cfg.end_pause)
    return last


class Playlist:
    """Shuffled order of all replays, no repeats until all were shown; remembers file and frame."""

    def __init__(self, state_path, replays):
        self.path = Path(state_path)
        names = sorted(str(Path(p)) for p in replays)
        try:
            state = json.loads(self.path.read_text())
        except (OSError, ValueError):  # no state yet, or damaged: start a new order
            state = {}
        order = [p for p in state.get("order", []) if p in names]
        order += [p for p in names if p not in order]
        index = min(state.get("index", 0), len(order))
        current = order[index] if index < len(order) else None
        frame = state.get("frame", 0) if current is not None and state.get("current") == current else 0
        self.state = {"order": order, "index": index, "frame": frame}
        if index >= len(order) or not state.get("order"):
            self._reshuffle()
        self._save()

    def _reshuffle(self):
        random.shuffle(self.state["order"])
        self.state.update(index=0, frame=0)

    def _save(self):
        order, index = self.state["order"], self.state["index"]
        self.state["current"] = order[index] if index < len(order) else None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state))

    def current(self):
        if not self.state["order"]:
            return None
        return Path(self.state["order"][self.state["index"]]), self.state["frame"]

    def save_position(self, frame):
        self.state["frame"] = frame
        self._save()

    def advance(self):
        self.state.update(index=self.state["index"] + 1, frame=0)
        if self.state["index"] >= len(self.state["order"]):
            self._reshuffle()
        self._save()


RANDOM_START_END = 0.9  # a random start lies in the first 90% of a game, so some of it is left to watch


def start_frame(saved, count, cfg, rng=random):
    """First frame to show: a saved position when resuming, else a random point with chance cfg.random_start."""
    if saved and cfg.resume:
        return min(saved, count - 1)
    if count > 1 and rng.random() < cfg.random_start:
        return rng.randrange(int(count * RANDOM_START_END) or 1)
    return 0


def next_playable(playlist):
    """(path, frame) of the next replay file that still exists, or None when none of them does."""
    for _ in range(len(playlist.state["order"]) + 1):
        cur = playlist.current()
        if cur is None:
            return None
        if cur[0].exists():
            return cur
        playlist.advance()
    return None


def stopped(playlist, frame, cfg):
    """The screensaver was stopped at frame: keep the position (resume) or move on to the next replay."""
    if cfg.resume:
        playlist.save_position(frame)
    else:
        playlist.advance()


def _log(message):
    log = state_dir() / "player.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as f:
        f.write(f"{time.strftime('%F %T')} {message}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nhsv", description="Play recorded NetHack games.")
    ap.add_argument("cmd", nargs="?", choices=["play"])
    ap.add_argument("file", nargs="?")
    args = ap.parse_args(argv)
    cfg, out = load_config(), sys.stdout
    if args.cmd == "play":
        if not args.file:
            ap.error("play needs a replay file")
        try:
            replay = replayfile.read(args.file)
        except ValueError as e:  # damaged or unknown replay: a short message, not a traceback
            sys.exit(f"nhsv: {e}")
        play(out, replay, 0, cfg)
        return
    replays = sorted((data_dir() / "replays").glob("*.nhsv"))
    playlist = Playlist(state_dir() / "playlist.json", replays)
    position = {"frame": 0}
    keys = Keys(sys.stdin)

    def stop(signum, frame):
        stopped(playlist, position["frame"], cfg)
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    while True:
        cur = next_playable(playlist)
        if cur is None:
            out.write("\x1b[0m\x1b[2J\x1b[1;1H" + NO_REPLAYS)
            out.flush()
            signal.pause()
            return
        path, start = cur
        try:
            replay = replayfile.read(path)
        except ValueError as e:  # damaged or unknown replay: skip it
            _log(f"skip {path}: {e}")
            playlist.advance()
            continue
        position["frame"] = start = start_frame(start, replay.count, cfg)
        play(out, replay, start, cfg, on_frame=lambda i: position.__setitem__("frame", i), keys=keys)
        playlist.advance()
