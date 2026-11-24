"""Numbers from the two status lines."""
import re

# The level as NetHack 5.0 names it on the status line (botl.c describe_level, dungeon.c endgamelevelname).
LEVEL = r"(Dlvl:\d+|Tutorial:\d+|Home \d+|Fort Ludios|Earth|Air|Fire|Water|Astral Plane)"
LEADING_LEVEL = re.compile(r"[\s│|]*" + LEVEL + r"(?=\s|$)")
FIELDS = {"turn": r"T:(\d+)", "dlvl": r"(?:^|(?<=[\s│|]))" + LEVEL + r"(?=\s|$)"}


def parse(lines):
    text = " ".join(lines)
    out = {k: m.group(1) if (m := re.search(p, text)) else None for k, p in FIELDS.items()}
    out["turn"] = int(out["turn"]) if out["turn"] else None
    m = re.search(r"HP:(-?\d+)\((\d+)\)", text)
    out["hp"], out["hpmax"] = (int(m.group(1)), int(m.group(2))) if m else (None, None)
    return {k: out[k] for k in ("turn", "hp", "hpmax", "dlvl")}


def names_level(line):
    """True when a status line names the level: 'Dlvl:' anywhere, or another level name as its first field."""
    return "Dlvl:" in line or LEADING_LEVEL.match(line) is not None
