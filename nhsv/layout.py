"""Find message, map and status on an emulated screen and rebuild a classic 80x24 frame."""
import re

from .cells import BLANK, BOLD, H, REVERSE, W, blank_frame
from .status import LEADING_LEVEL, names_level

BORDER_H = set("─-")
BORDER_V = set("│|")
MAP_ROWS = 21


def grid(screen):
    """pyte screen -> rows of (ch, fg, bg, attr) cells."""
    rows = []
    for y in range(screen.lines):
        line = screen.buffer[y]
        rows.append([(c.data or " ", c.fg, c.bg, (BOLD if c.bold else 0) | (REVERSE if c.reverse else 0))
                     for c in (line[x] for x in range(screen.columns))])
    return rows


def _text(row, start=0):
    return "".join(c[0] for c in row[start:]).rstrip()


def _is_border_row(row):
    chars = [c[0] for c in row if c[0] != " "]
    return len(chars) >= 40 and sum(ch in BORDER_H for ch in chars) >= 0.9 * len(chars)


def _status_panel_left(rows, r1):
    """Column of the left border of a curses status panel at status row r1, or None.

    The status row starts with a vertical border, and the row above has horizontal border characters over
    the panel's width (other panels, such as the inventory, may continue to the right).
    """
    if r1 < 2:
        return None
    c0 = next((i for i, c in enumerate(rows[r1]) if c[0] != " "), None)
    if c0 is None or rows[r1][c0][0] not in BORDER_V:
        return None
    above = [c[0] for c in rows[r1 - 1][c0 + 1:c0 + 1 + W]]
    return c0 if len(above) == W and sum(ch in BORDER_H for ch in above) >= 0.9 * W else None


def _copy(rows, r0, c0, out, out_row, n_rows):
    for i in range(n_rows):
        src = rows[r0 + i] if 0 <= r0 + i < len(rows) else []
        out[out_row + i] = [src[c0 + j] if 0 <= c0 + j < len(src) else BLANK for j in range(W)] + \
            out[out_row + i][W:]


def _status_rows(rows):
    """(first, last) status row: the lowest row naming the level and a row with 'St:' one or two rows above.

    A level name other than 'Dlvl:' (Quest, Ludios, Endgame) also needs 'HP:' in the status rows, so a
    message starting with 'Fire' or 'Water' is not taken for a status line.
    """
    for r2 in range(len(rows) - 1, 0, -1):
        text = _text(rows[r2])
        if names_level(text):
            for r1 in (r2 - 1, r2 - 2):
                if r1 >= 0 and "St:" in _text(rows[r1]):
                    if "Dlvl:" in text or any("HP:" in _text(rows[r]) for r in range(r1, r2 + 1)):
                        return r1, r2
    return None


ALIGNMENTS = ("Lawful", "Neutral", "Chaotic", "Unaligned")


def fold_status(lines):
    """Two classic status lines from NetHack's two or three status lines (statuslines:3)."""
    if len(lines) != 3:
        return list(lines)
    first, middle, last = (re.sub(r" {2,}", " ", s.strip()) for s in lines)
    align, _, middle = middle.partition(" ") if middle.split(" ", 1)[0] in ALIGNMENTS else ("", "", middle)
    m = LEADING_LEVEL.match(last)
    dlvl, rest = (m.group(1), last[m.end():].strip()) if m else ("", last)
    return [f"{first} {align}".strip(), " ".join(p for p in (dlvl, middle, rest) if p)]


def _set_line(out, row, text):
    width = len(out[row])
    text = text[:width]
    out[row] = [(ch, "default", "default", 0) for ch in text] + [BLANK] * (width - len(text))


def _last_message(rows, lo, hi, c0):
    """Newest non-empty line of the message area: rows lo..hi-1, the 80 columns from c0, borders skipped."""
    for r in range(hi - 1, lo - 1, -1):
        segment = "".join(c[0] for c in rows[r][c0:c0 + W]).strip(" │|")
        if not segment or sum(ch in BORDER_H for ch in segment) >= 0.9 * len(segment):
            continue
        return segment.rstrip()
    return ""


def detect(rows):
    """Where message, map and status are on this screen, or None when it shows no status lines.

    Returns {"kind": "tty"|"curses", "r1", "r2" (status rows), "map_top", "col" (first map column),
    "boxed" (curses panels with borders)}.
    """
    found = _status_rows(rows)
    if not found:
        return None
    r1, r2 = found
    c0 = _status_panel_left(rows, r1)
    if c0 is not None:
        return {"kind": "curses", "r1": r1, "r2": r2, "map_top": r1 - 2 - MAP_ROWS, "col": c0 + 1, "boxed": True}
    below_map_empty = all(not _text(rows[r][:W]) for r in range(1 + MAP_ROWS, r1))
    if r1 == 22 or (r1 > 23 and below_map_empty and any(_text(rows[r]) for r in range(1, 1 + MAP_ROWS))):
        return {"kind": "tty", "r1": r1, "r2": r2, "map_top": 1, "col": 0, "boxed": False}
    return {"kind": "curses", "r1": r1, "r2": r2, "map_top": r1 - MAP_ROWS, "col": 0, "boxed": False}


MENU_MIN_OFFX = 10  # wintty.c: a menu that would start at column 10 or less is shown full-screen instead
MAX_W, MAX_H = 160, 50  # largest canvas kept; larger recordings are fitted to it like a smaller terminal


def canvas_size(geo, cols, rows):
    """(width, height) of the classic-layout canvas for a screen of cols x rows.

    tty keeps the recorded size up to MAX_W x MAX_H (25 or 26 rows only add status lines, folded into two);
    curses keeps the width, so pop-up menus can stand right of the map, and 24 rows.
    """
    width = max(W, min(cols, MAX_W))
    if geo["kind"] == "tty" and rows > H + 2:
        return width, min(rows, MAX_H)
    return width, H


def _wrap(cells, width):
    """Message cells as lines shorter than width, broken at spaces like tty NetHack (topl.c)."""
    lines, start = [], 0
    while len(cells) - start > width - 1:
        spaces = [i for i in range(start + 1, start + width - 1) if cells[i][0] == " "]
        brk = spaces[-1] if spaces else start + width - 1
        lines.append(cells[start:brk])
        start = brk + 1 if spaces else brk
    lines.append(cells[start:])
    return lines


INDENT = 3  # menu lines may start a little right of the menu's left edge (items after a header)
GAP = 20  # spaces inside a menu line stay below this (column layouts such as the spell menu)


def _wide_menu(rows, r1):
    """(left column, bottom row) of a tty menu whose lines run past column 80, or None.

    wintty.c draws a menu from row 0 at column offx and clears each of its rows from offx to the right; the map
    may run up to offx - 1. offx can lie left of column 80 (NAO's build: min(min(82, cols / 2), cols - width - 1)),
    so the left edge is the leftmost column where a word of row 0 starts (offy is 0, so the first menu line is
    there) and from which row 0 and every line past column 80 read as menu text: no gap of GAP spaces (the map
    left of the menu is further away, or touches it with a wall) and no word running across it. The bottom row
    is the last menu line, which may lie on the status rows (a long menu covers them).
    """
    if not rows or len(rows[0]) <= W:
        return None
    n = min(r1, len(rows))
    wide = [r for r in range(n) if any(c[0] != " " for c in rows[r][W:])]
    if not wide or wide == [0]:  # only row 0 runs past column 80: a long message (fit_body wraps it)
        return None

    def ch(r, x):
        return rows[r][x][0] if 0 <= x < len(rows[r]) else " "

    def crossed(r, x):  # a word runs across column x
        return ch(r, x - 1).isalnum() and ch(r, x).isalnum()

    def gapped(r, x):  # a run of GAP spaces between column x and the end of row r's text
        text = "".join(c[0] for c in rows[r][x:]).rstrip()
        return " " * GAP in text.lstrip() or len(text) - len(text.lstrip()) >= GAP

    lines = sorted(set(wide) | {0})
    width = len(rows[0])
    x0 = next((x for x in range(width) if ch(0, x) != " " and ch(0, x - 1) == " "
               and not any(crossed(r, x) or gapped(r, x) for r in lines)), None)
    if x0 is None:  # no first line in row 0: a menu right of column 80 starts where its lines start
        firsts = [next(x for x in range(W, len(rows[r])) if ch(r, x) != " ") for r in wide]
        if any(crossed(r, W) for r in wide):
            return None
        x0 = min(firsts)
    bottom = max(wide)
    for r in range(bottom + 1, len(rows)):  # short menu lines below, such as '(end)'
        if not any(ch(r, x0 + i) != " " for i in range(INDENT + 1)) or crossed(r, x0):
            break
        bottom = r
    return x0, bottom


def _pad(row, width):
    row = row[:width]
    return row + [BLANK] * (width - len(row))


PAGE_MARK = re.compile(r"\((end|\d+ of \d+)\)")


def _window_below_map(rows, r1):
    """(left column, bottom row) of a window that runs below the map rows (a tall screen), or None."""
    below = [r for r in range(1 + MAP_ROWS, min(r1, len(rows))) if _text(rows[r])]
    if not below:
        return None
    x0 = min(next(c for c, cell in enumerate(rows[r]) if cell[0] != " ") for r in below)
    return x0, max(below)


def _first_page(rows, window, tw, thb):
    """A window taller than thb rows, full-screen as wintty.c pages it: its first thb - 1 lines, then a page
    marker. The recorded marker stays when it names a page of several; else '(1 of n)' for this screen."""
    x0, bottom = window
    lines = [_pad(rows[r][x0:], tw) for r in range(min(bottom + 1, len(rows)))]
    while lines and not _text(lines[-1]):
        lines.pop()
    recorded = _text(lines[-1]).strip() if lines else ""
    if PAGE_MARK.fullmatch(recorded):
        lines.pop()
    per = thb - 1
    pages = max(1, -(-len(lines) // per))
    mark = recorded if PAGE_MARK.fullmatch(recorded) and recorded not in ("(end)", "(1 of 1)") else f"(1 of {pages})"
    out = lines[:per] + [[BLANK] * tw for _ in range(per - len(lines[:per]))]
    return out + [_pad([(ch, "default", "default", 0) for ch in mark], tw)]


def fit_body(rows, r1, tw, thb):
    """Message line, map and menus of a tty-layout screen (status from row r1) as thb rows of tw columns.

    What fits stays in place. A menu that does not fit is placed as wintty.c would on a tw x (thb + 2) terminal:
    at offx = tw - width - 1, full-screen when that is 10 or less (standard build, whose menus are right-aligned),
    or at min(min(82, tw / 2), tw - width - 1) (H2344_BROKEN, NAO's build); a menu taller than the screen is
    full-screen and shows its first page (_first_page). A message longer than the line wraps at a space onto the
    next lines.
    """
    out = [_pad(rows[r], tw) if r < min(r1, len(rows)) else [BLANK] * tw for r in range(thb)]
    cols = max((len(row) for row in rows), default=W)
    menu = _wide_menu(rows, r1) if cols > W else None
    window = menu or _window_below_map(rows, r1)
    if window and window[1] >= thb:
        return _first_page(rows, window, tw, thb)
    if menu:
        x0, bottom = menu
        width = max(max((c for c in range(x0, len(rows[r])) if rows[r][c][0] != " "), default=x0) - x0 + 1
                    for r in range(min(bottom + 1, len(rows))))
        if x0 + width <= tw and bottom < thb:
            return out  # fits where it is
        if x0 + width >= cols - 1:  # right-aligned: the standard build
            new_x = max(MENU_MIN_OFFX, tw - width - 1)
            full = new_x == MENU_MIN_OFFX
        else:  # NAO's build (H2344_BROKEN)
            new_x, full = max(0, min(min(82, tw // 2), tw - width - 1)), False
        full = full or bottom >= thb
        for r in range(thb if full else bottom + 1):
            left = [] if full else out[r][:new_x]
            src = rows[r] if r < len(rows) else []
            out[r] = left + [src[x0 + j] if x0 + j < len(src) else BLANK for j in range(tw - len(left))]
    elif rows and any(c[0] != " " for c in rows[0][tw:]):
        end = max(c for c in range(len(rows[0])) if rows[0][c][0] != " ") + 1
        for i, line in enumerate(_wrap(rows[0][:end], tw)[:thb]):
            out[i] = _pad(line, tw)
    return out


WORDS = re.compile(r"[A-Za-z]{2,} +[A-Za-z]{2,}")
LONG_WORD = re.compile(r"[A-Za-z]{4,}")


def _is_text(line):
    """True for a line of words: two words of 2+ letters, or a word of 4+ letters with 3+ different letters
    (a row of monsters such as 'oooo' or 'dd' is not text)."""
    return bool(WORDS.search(line)) or any(len(set(w)) >= 3 for w in LONG_WORD.findall(line))


def _popups(rows, geo):
    """(pop-up menus as lists of cell rows, rows with the pop-ups blanked, (first, last) row of each pop-up)
    for a curses screen.

    A pop-up is a box drawn with line characters that overlaps the inside of the map panel and is not the map
    panel itself.
    """
    top, col = geo["map_top"], geo["col"]
    found, masked, spans = [], rows, []
    for y, row in enumerate(rows):
        x = -1
        while True:
            x = next((i for i in range(x + 1, len(row)) if row[i][0] == "┌"), None)
            if x is None:
                break
            x2 = x + 1
            while x2 < len(row) and row[x2][0] == "─":
                x2 += 1
            if x2 >= len(row) or row[x2][0] != "┐" or x2 - x < 3 or (y, x) == (top - 1, col - 1):
                continue
            y2 = y + 1
            while y2 < len(rows) and x2 < len(rows[y2]) and rows[y2][x][0] == "│" and rows[y2][x2][0] == "│":
                y2 += 1
            if y2 < top or y > top + MAP_ROWS - 1 or x2 < col or x > col + W - 1:
                continue  # not over the map
            lines = [rows[r][x + 1:x2] for r in range(y + 1, y2)]
            while lines and not "".join(c[0] for c in lines[-1]).strip():
                lines.pop()
            if not any(_is_text("".join(c[0] for c in line)) for line in lines):
                continue  # a room drawn with the same line characters: map, not a pop-up
            ends = [max((i for i, c in enumerate(line) if c[0] != " "), default=-1) + 1 for line in lines]
            found.append([line[:max(ends, default=0)] for line in lines])
            last = min(y2 + 1, len(rows))  # the bottom border row, when drawn
            spans.append((y, last - 1))
            masked = list(masked)
            for r in range(y, last):
                masked[r] = masked[r][:x] + [BLANK] * (min(x2 + 1, len(masked[r])) - x) + masked[r][x2 + 1:]
    return found, masked, spans


def _place_popup(out, popup, tw, thb):
    """Put a curses pop-up menu on the canvas like a tty menu: right of the map when it fits there."""
    width = max((len(line) for line in popup), default=0)
    if not width:
        return
    new_x = tw - width - 1
    full = new_x <= MENU_MIN_OFFX or len(popup) > thb
    if full:
        new_x = 0
        for r in range(thb):
            out[r] = [BLANK] * tw
    for r, line in enumerate(popup[:thb]):
        out[r] = out[r][:new_x] + _pad(line, tw - new_x)


def cut(rows, geo, prev_status=None, size=(W, H)):
    """(frame of size (width, height), {"kind", "msg", "status", "carried", "partial"}) using a geometry from
    detect().

    The frame has the classic layout: message on row 0, the map in rows 1-21 and columns 0-79, the status
    lines on the last two rows; menus stand right of the map when there is room (see fit_body). When the
    screen has no status lines at the geometry's rows (a redraw or a full-screen menu), the previous status
    lines are used.
    """
    tw, th = size
    out = blank_frame(tw, th)
    r1, r2, top, col = geo["r1"], geo["r2"], geo["map_top"], geo["col"]
    tty = geo["kind"] == "tty"
    popups, src, spans = ([], rows, []) if tty else _popups(rows, geo)
    end = col + W if geo["boxed"] else None  # a curses panel ends at its border; other panels may follow
    menu = _wide_menu(rows, r1) if tty and rows and len(rows[0]) > W else None
    if menu:
        end = menu[0]  # a tty menu right of the map may cover the status rows' right side
    raw = [_text(src[r][:end], col).rstrip(" │|") if r < len(src) else "" for r in range(r1, r2 + 1)]
    covered = any(a <= r2 and b >= r1 for a, b in spans)  # a pop-up over the status panel: its text is partial
    covered = covered or (menu is not None and menu[1] >= r1)  # so is a tty menu running over the status rows
    carried = not names_level(raw[-1]) or (covered and bool(prev_status))
    status = list(prev_status) if carried and prev_status else fold_status(raw)
    copied = tty and not carried and r2 == r1 + 1
    if tty:
        msg = _text(rows[0])
        out[:th - 2] = fit_body(rows, r1, tw, th - 2)
        if copied:
            limit = min(tw, end or tw)
            for i, r in enumerate((r1, r2)):
                out[th - 2 + i] = _pad(rows[r][:limit], tw)
    else:
        _copy(src, top, col, out, 1, MAP_ROWS)
        msg = _last_message(src, 0, max(top - (1 if geo["boxed"] else 0), 0), col)
        _set_line(out, 0, msg)
        for popup in popups:
            _place_popup(out, popup, tw, th - 2)
    for i, s in enumerate(status):
        if not copied or len(s) > tw:
            _set_line(out, th - 2 + i, shorten_status(s, tw))
    # partial: the status rows were covered and no earlier status was known, so the status shown is incomplete
    return out, {"kind": geo["kind"], "msg": msg, "status": status, "carried": carried,
                 "partial": covered and not prev_status}


def extract(rows):
    """(80x24 frame, info) for a screen with status lines, or (None, {})."""
    geo = detect(rows)
    return (None, {}) if geo is None else cut(rows, geo)


# Removed in this order until the line fits: gold, power, experience points, armour class. Group 1, if any, stays.
LOW_PRIORITY = [r"\$:\d+", r"Pw:\d+\(\d+\)", r"(Xp:\d+)/\d+", r"AC:-?\d+"]


def _text_of(cells):
    return "".join(c[0] for c in cells)


def _squeeze(cells):
    """Cells without leading and trailing blanks and with runs of blanks shortened to one."""
    out = [c for i, c in enumerate(cells) if c[0] != " " or (i and cells[i - 1][0] != " ")]
    while out and out[0][0] == " ":
        out.pop(0)
    while out and out[-1][0] == " ":
        out.pop()
    return out


def shorten_cells(cells, width=W):
    """A status line as cells, shortened to width like shorten_status; the cells kept keep their colours."""
    text = _text_of(cells)
    start = len(text) - len(text.lstrip())
    cells = cells[start:start + len(text.strip())]
    if len(cells) <= width:
        return cells
    cells = _squeeze(cells)
    for pattern in LOW_PRIORITY:
        if len(cells) <= width:
            break
        m = re.search(pattern, _text_of(cells))
        if m:
            keep = m.end(1) if m.groups() else m.start()
            cells = _squeeze(cells[:keep] + cells[m.end():])
    return cells[:width]


def shorten_status(line, width=W):
    return _text_of(shorten_cells([(ch, "default", "default", 0) for ch in line], width))
