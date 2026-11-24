"""80x24 frames as lists of cells: (ch, fg, bg, attr). Standard library only."""
W, H = 80, 24
BOLD, REVERSE = 1, 2
BLANK = (" ", "default", "default", 0)


def blank_frame(width=W, height=H):
    return [[BLANK] * width for _ in range(height)]
