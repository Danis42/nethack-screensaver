# NHSV: NetHack screensaver

A terminal screensaver that replays **real NetHack 5.0 games played by humans**. When your zsh prompt has been
idle for a while, it plays one recorded game from the first turn to its ascension or death. The quiet parts
are sped up, and the game is credited at the end. Each start picks a new game, and 6 in 10 start at a random
point instead of turn 1.

It comes with 63 games: one ascension for nearly every role, race, gender and alignment, plus a few special
ones (deaths with the Amulet in hand, the fastest and the longest ascension, unusual deaths). In total that
is about 100 hours of play. [GAMES.md](GAMES.md) lists them all.

**All recordings come from [nethack.alt.org](https://alt.org/nethack/) (NAO)**. See
[Where the games come from](#where-the-games-come-from).

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/Danis42/nethack-screensaver/main/install.sh | sh
```

or, from a clone of this repository, `sh install.sh`.

You need Linux with `python3` 3.11 or newer, `bash`, `tar` and `curl` or `wget`. No other packages are
needed, and the installer never uses root. It:

- copies the program to `~/.local/share/nhsv/app` and links `~/.local/bin/nhsv`;
- downloads the replays (about 105 MB, checked against a SHA-256) into `~/.local/share/nhsv/replays`;
- adds one marked line to `~/.zshrc` so the screensaver starts after 5 minutes idle at the prompt. Set
  `NHSV_NO_HOOK=1` when you run the installer to skip this.

Run the same command again to update. To remove everything, run `sh ~/.local/share/nhsv/app/uninstall.sh`.

## Use

- `nhsv` starts it by hand in any terminal.
- `p` pauses and resumes. While paused, `→` shows the next frame and `←` the previous one.
- Any other key returns to the prompt.
- `NHSV_IDLE=600` (seconds, set before the hook line in `~/.zshrc`) changes the idle time. The idle start
  needs zsh, but `nhsv` itself runs in any shell.

The terminal should be at least 80x24. Games played on a bigger terminal keep their wide menus and long
messages (up to 160x50) when yours is big enough. On a smaller terminal they are placed the way NetHack would
place them.

Optional settings in `~/.config/nhsv/config.toml` (defaults shown):

```toml
delay = 0.08        # seconds per frame when something happens
fast_delay = 0.005  # seconds per frame in quiet stretches
max_pause = 1.0     # longest pause taken from the recording
level_pause = 1.0   # pause on a level change
end_pause = 8.0     # how long the final screen and credit stay
resume = false      # true: a stopped game continues where it stopped
random_start = 0.6  # chance that a game starts at a random point
```

## Where the games come from

Every game in this screensaver was played by a human on the public server
[nethack.alt.org](https://alt.org/nethack/). NAO records every game as a ttyrec and offers them for public
download in its [archive](https://alt.org/nethack/). The replays here were built from that archive
(`altorg-ttyrec-2026-partial-20260801`). Each recording was redrawn as a standard NetHack screen and stored
compressed; nothing in the play was changed. **Player names are replaced with made-up names** of the same
length: the player of each game and other players seen in it (bones, the high-score list), both on screen
and in [GAMES.md](GAMES.md). Each game is still credited as played on
nethack.alt.org, with its month.

Thanks to the NAO maintainers for running the server and keeping its archive public, and to the players
whose games are shown. **If one of the games is yours and you want it removed, please open an issue**, and it
will be taken out of the next release.

NetHack is by the NetHack DevTeam, under the [NetHack General Public
License](https://nethack.org/common/license.html).

## License

The program (everything in this repository) is under the MIT License, see [LICENSE](LICENSE). The recorded
games belong to their players and come from the public archive of nethack.alt.org. The MIT License does not
cover them.
