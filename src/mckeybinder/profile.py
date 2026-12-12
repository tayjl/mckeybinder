"""User profile: baseline binds + remembered mod-key choices, stored as JSON."""
from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .options import Binding, OptionsFile

SCHEMA_VERSION = 1


def default_profile_path(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    base = env.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base, "mckeybinder", "profile.json")


class ProfileError(ValueError):
    """The profile file is unreadable. It has already been moved aside (see ``moved_to``), never overwritten."""

    def __init__(self, message: str, moved_to: Path | None = None):
        super().__init__(message)
        self.moved_to = moved_to


@dataclass
class Profile:
    """``baseline``: the user's own preferred binds. ``remembered``: choices accepted for mod keys.

    Both map key id (no ``key_`` prefix) -> Binding. Baseline wins over remembered.
    """

    baseline: dict[str, Binding] = field(default_factory=dict)
    remembered: dict[str, Binding] = field(default_factory=dict)
    version: int = SCHEMA_VERSION

    def to_json(self) -> dict:
        enc = lambda d: {k: b.to_value() for k, b in sorted(d.items())}  # noqa: E731
        return {"version": self.version, "baseline": enc(self.baseline), "remembered": enc(self.remembered)}

    @classmethod
    def from_json(cls, data: dict) -> "Profile":
        version = data.get("version", 0)
        if version != SCHEMA_VERSION:
            raise ValueError(f"unsupported profile schema version {version!r}")

        def dec(d) -> dict[str, Binding]:
            out = {}
            for k, v in (d or {}).items():
                if not isinstance(v, str) or not v.startswith("key."):
                    raise ValueError(f"bad binding {v!r} for {k!r} (expected 'key.…')")
                out[k] = Binding.from_value(v)
            return out

        return cls(dec(data.get("baseline")), dec(data.get("remembered")), version)


def load_profile(path: str | Path | None = None) -> Profile:
    """Missing file -> empty profile. An invalid file is renamed to ``profile.json.corrupt-<timestamp>``
    and ProfileError is raised, so a later save can never overwrite the real data with an empty profile."""
    path = Path(path) if path else default_profile_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Profile()
    try:
        return Profile.from_json(json.loads(text))
    except (ValueError, AttributeError, TypeError) as e:  # JSONDecodeError is a ValueError
        aside = path.with_name(f"{path.name}.corrupt-{datetime.now():%Y%m%d-%H%M%S}")
        n = 1
        while aside.exists():
            aside = path.with_name(f"{path.name}.corrupt-{datetime.now():%Y%m%d-%H%M%S}-{n}")
            n += 1
        try:
            os.replace(path, aside)
        except OSError as oe:
            raise ProfileError(f"profile {path} is not valid ({e}) and could not be moved aside: {oe}") from e
        raise ProfileError(f"profile {path} is not valid ({e}). It was kept as {aside.name}.", aside) from e


def save_profile(profile: Profile, path: str | Path | None = None) -> Path:
    path = Path(path) if path else default_profile_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(profile.to_json(), indent=2) + "\n")
        os.replace(tmp, path)  # atomic: a crash never leaves a half-written profile
    finally:
        Path(tmp).unlink(missing_ok=True)
    return path


def import_baseline(profile: Profile, options_path: str | Path, only: Iterable[str] | None = None) -> int:
    """Copy all bound (non-unknown) binds from an options.txt into the baseline.

    ``only``: restrict to these key ids. Returns the number of binds imported.
    """
    binds = OptionsFile.load(options_path).binds()
    wanted = set(only) if only is not None else None
    n = 0
    for key_id, b in binds.items():
        if b.is_unbound or (wanted is not None and key_id not in wanted):
            continue
        set_baseline(profile, key_id, b)
        n += 1
    return n


def set_baseline(profile: Profile, key_id: str, binding: Binding) -> None:
    profile.baseline[key_id] = binding
    profile.remembered.pop(key_id, None)  # an explicit baseline choice supersedes an older remembered one


def clear_baseline(profile: Profile, key_id: str) -> None:
    profile.baseline.pop(key_id, None)


def remember(profile: Profile, key_id: str, binding: Binding) -> None:
    """Record an accepted choice. Unbound choices are not remembered."""
    if not binding.is_unbound and key_id not in profile.baseline:
        profile.remembered[key_id] = binding


def forget(profile: Profile, key_id: str) -> None:
    profile.remembered.pop(key_id, None)
