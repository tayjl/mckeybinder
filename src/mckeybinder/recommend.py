"""Key recommendation: remembered -> convention -> mod default -> nearest free key.

``Recommender`` is stateful on purpose: every key it hands out is reserved, so a
batch of recommendations can never collide with each other or with a bind that
is already in use ("accept all" yields zero new conflicts).
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .options import UNBOUND, Binding

CONVENTIONS_PATH = Path(__file__).with_name("conventions.json")

# Never recommended: vanilla-reserved or awkward keys (Escape, F1-F5 help/screenshot/debug/perspective,
# F11 fullscreen, Windows/menu keys). Modifier keys, Tab, Space etc. are simply absent from the
# fallback key grid; conventions may still choose them (e.g. Caps Lock push-to-talk).
UNSAFE_KEYS = frozenset(
    "key.keyboard." + k for k in (
        "escape", "f1", "f2", "f3", "f4", "f5", "f11", "left.win", "right.win", "menu",
        "print.screen", "scroll.lock", "pause", "num.lock", "unknown",
    )
)

# QWERTY grid positions (x offset per row models the physical stagger).
_ROWS = [
    (0.0, [("grave.accent", "`"), *((str(i), str(i)) for i in range(1, 10)), ("0", "0"), ("minus", "-"), ("equal", "=")]),
    (1.5, [(c, c) for c in "qwertyuiop"] + [("left.bracket", "["), ("right.bracket", "]"), ("backslash", "\\")]),
    (1.75, [(c, c) for c in "asdfghjkl"] + [("semicolon", ";"), ("apostrophe", "'")]),
    (2.25, [(c, c) for c in "zxcvbnm"] + [("comma", ","), ("period", "."), ("slash", "/")]),
]
GRID: dict[str, tuple[float, float]] = {
    f"key.keyboard.{name}": (x0 + i, float(row)) for row, (x0, keys) in enumerate(_ROWS) for i, (name, _) in enumerate(keys)
}
_KEYPAD = [f"key.keyboard.keypad.{i}" for i in range(10)]
_DEFAULT_MOVEMENT = ["key.keyboard.w", "key.keyboard.a", "key.keyboard.s", "key.keyboard.d"]
_MOVEMENT_IDS = ("key.forward", "key.left", "key.back", "key.right")
_COMBO_MODIFIERS = ("ALT", "SHIFT", "CONTROL")  # fallback order once plain keys run out


@dataclass(frozen=True)
class Recommendation:
    binding: Binding | None  # None only when no free key exists at all
    reason: str  # human-readable, shown in the GUI
    source: str  # "remembered" | "convention" | "default" | "nearest" | "none"


@dataclass(frozen=True)
class Rule:
    id: str
    label: str
    patterns: tuple[re.Pattern, ...]
    preferred: tuple[Binding, ...]  # empty = deliberately no convention (stops fall-through to a generic rule)
    strength: str  # "strong" | "weak"
    source: str

    def matches(self, key_id: str) -> bool:
        return any(p.search(key_id) for p in self.patterns)


@lru_cache(maxsize=4)
def load_conventions(path: str | Path | None = None) -> tuple[Rule, ...]:
    data = json.loads(Path(path or CONVENTIONS_PATH).read_text(encoding="utf-8"))
    return tuple(
        Rule(r["id"], r["label"], tuple(re.compile(p) for p in r["match"]),
             tuple(Binding.from_short(k) for k in r["preferred"]), r["strength"], r["source"])
        for r in data["rules"]
    )


def match_rule(key_id: str, rules: tuple[Rule, ...]) -> Rule | None:
    """First rule (file order = specificity order) whose pattern matches the lowercased id."""
    low = key_id.lower()
    return next((r for r in rules if r.matches(low)), None)


def movement_keys(baseline: dict[str, Binding]) -> list[str]:
    """Plain grid keys the user moves with (baseline), falling back to WASD."""
    keys = [b.key for i in _MOVEMENT_IDS if (b := baseline.get(i)) and not b.modifier and b.key in GRID]
    return keys or list(_DEFAULT_MOVEMENT)


def _candidates(movement: list[str]) -> list[Binding]:
    pts = [GRID[k] for k in movement]
    dist = lambda k: sum(math.dist(GRID[k], p) for p in pts) / len(pts)  # noqa: E731
    plain = sorted((k for k in GRID if k not in UNSAFE_KEYS), key=lambda k: (round(dist(k), 6), k))
    out = [Binding(k) for k in plain] + [Binding(k) for k in _KEYPAD]
    combo_base = [k for k in plain if k not in movement and (k[len("key.keyboard."):].isalnum())]
    for mod in _COMBO_MODIFIERS:
        out += [Binding(k, mod) for k in combo_base]
    return out


class Recommender:
    """Hands out free keys; each recommendation is reserved so later ones can't repeat it.

    ``used``: bindings occupied after the plan. ``habit``: bindings the user already
    uses for keys absent from this pack; avoided by the fallback steps (not conventions).
    """

    def __init__(self, used: set[Binding], habit: set[Binding], remembered: dict[str, Binding],
                 baseline: dict[str, Binding], rules: tuple[Rule, ...]):
        self.used = used
        self.habit = habit
        self.remembered = remembered
        self.rules = rules
        self._candidates = _candidates(movement_keys(baseline))

    def _free(self, b: Binding, *, soft: bool = False) -> bool:
        return (not b.is_unbound and b.key not in UNSAFE_KEYS and b not in self.used
                and not (soft and b in self.habit))

    def _claim(self, b: Binding, reason: str, source: str) -> Recommendation:
        self.used.add(b)
        return Recommendation(b, reason, source)

    def convention(self, key_id: str, *, strong_only: bool = False) -> Recommendation | None:
        rule = match_rule(key_id, self.rules)
        if rule is None or (strong_only and rule.strength != "strong"):
            return None
        for b in rule.preferred:
            if self._free(b):
                return self._claim(b, f"Convention: {rule.label} usually on {b.short()}", "convention")
        return None

    def preferred(self, key_id: str) -> Recommendation | None:
        """Remembered choice, then convention. Run for a whole batch before any ``fallback``."""
        b = self.remembered.get(key_id)
        if b is not None and self._free(b):
            return self._claim(b, f"Remembered: you chose {b.short()} for this in another pack", "remembered")
        return self.convention(key_id)

    def fallback(self, original: Binding | None = None) -> Recommendation:
        """The mod's own default if free, else the nearest free key to the movement keys."""
        if original is not None and self._free(original, soft=True):
            return self._claim(original, f"Mod's own default ({original.short()}) is free", "default")
        for b in self._candidates:
            if self._free(b, soft=True):
                return self._claim(b, f"Nearest free key to your movement keys ({b.short()})", "nearest")
        return Recommendation(None, "No free key found", "none")


__all__ = ["Recommendation", "Recommender", "Rule", "load_conventions", "match_rule", "movement_keys", "UNBOUND"]
