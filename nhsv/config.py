"""Settings from ~/.config/nhsv/config.toml. Standard library only."""
import dataclasses
import os
import tomllib
from pathlib import Path


@dataclasses.dataclass
class Config:
    delay: float = 0.08
    fast_delay: float = 0.005
    max_pause: float = 1.0
    level_pause: float = 1.0
    end_pause: float = 8.0
    resume: bool = False  # True: a stopped game continues where it stopped; False: the next start shows the next game
    random_start: float = 0.6  # chance that a new replay starts at a random point instead of the start
    jobs: int = 4  # nhsv-prep worker processes (each may need up to about 3 GB for a long game)
    archives: list = dataclasses.field(default_factory=list)
    xlogs: list = dataclasses.field(default_factory=list)


def _xdg(var, default):
    return Path(os.environ.get(var) or Path.home() / default) / "nhsv"


def data_dir():
    return _xdg("XDG_DATA_HOME", ".local/share")


def state_dir():
    return _xdg("XDG_STATE_HOME", ".local/state")


def cache_dir():
    return _xdg("XDG_CACHE_HOME", ".cache")


def config_path():
    return _xdg("XDG_CONFIG_HOME", ".config") / "config.toml"


def load_config(path=None):
    path = Path(path) if path else config_path()
    try:
        raw = tomllib.loads(path.read_text())
    except FileNotFoundError:  # no config file: all defaults
        return Config()
    known = {f.name for f in dataclasses.fields(Config)}
    return Config(**{k: v for k, v in raw.items() if k in known})
