"""Lossless parsing/writing of the keybind lines in Minecraft's options.txt.

Only the value of ``key_`` lines is ever changed; every other byte (other
lines, order, line endings, a missing final newline) round-trips untouched.
Key ids are exposed WITHOUT the ``key_`` prefix (``key.attack``,
``key.jei.focusSearch``), matching Minecraft's own mapping names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

UNKNOWN_KEY = "key.keyboard.unknown"

# Id is lazy so odd ids (spaces, '|', '+') survive; the value always starts with "key.".
_LINE_RE = re.compile(r"^key_(?P<id>.+?):(?P<key>key\.[^:]*)(?::(?P<mod>[A-Za-z_]+))?$")


@dataclass(frozen=True, order=True)
class Binding:
    """One key plus optional modifier (SHIFT/CONTROL/ALT). Hashable."""

    key: str = UNKNOWN_KEY
    modifier: str | None = None

    @property
    def is_unbound(self) -> bool:
        return self.key == UNKNOWN_KEY

    def to_value(self) -> str:
        """The text after ``key_<id>:`` in options.txt."""
        return self.key if not self.modifier else f"{self.key}:{self.modifier}"

    @classmethod
    def from_value(cls, value: str) -> "Binding":
        key, _, mod = value.partition(":")
        return cls(key, _norm_mod(mod))

    @classmethod
    def from_short(cls, text: str) -> "Binding":
        """Parse the short form used in conventions.json: ``b``, ``b+ALT``, ``mouse.middle``."""
        base, _, mod = text.partition("+")
        key = base if base.startswith("key.") else (
            f"key.{base}" if base.startswith("mouse.") else f"key.keyboard.{base}")
        return cls(key, mod.upper() or None)

    def short(self) -> str:
        """Human-friendly: ``B``, ``Alt+Z``, ``Middle mouse``, ``Unbound``."""
        if self.is_unbound:
            return "Unbound"
        name = self.key.removeprefix("key.keyboard.").removeprefix("key.mouse.")
        if self.key.startswith("key.mouse."):
            name = {"left": "Left mouse", "right": "Right mouse", "middle": "Middle mouse"}.get(
                name, f"Mouse {name}")
        else:
            name = name.replace(".", " ").upper() if len(name) == 1 else name.replace(".", " ").title()
        return f"{self.modifier.title()}+{name}" if self.modifier else name


UNBOUND = Binding()


@dataclass
class _Line:
    raw: str  # without the trailing "\r" (kept in eol)
    eol: str  # "\r" for CRLF files (the "\n" is the split separator), else ""
    key_id: str | None = None
    binding: Binding | None = None
    dirty: bool = False  # only edited lines are re-rendered


class OptionsFile:
    """Parsed options.txt. Duplicate ``key_`` ids (seen in real packs) are all kept."""

    def __init__(self, text: str):
        self._lines: list[_Line] = []
        for part in text.split("\n"):
            eol = "\r" if part.endswith("\r") else ""
            body = part[: len(part) - len(eol)]
            m = _LINE_RE.match(body)
            if m:
                self._lines.append(_Line(body, eol, m["id"], Binding(m["key"], _norm_mod(m["mod"]))))
            else:
                self._lines.append(_Line(body, eol))

    @classmethod
    def load(cls, path: str | Path) -> "OptionsFile":
        # surrogateescape keeps undecodable bytes intact on write-back.
        return cls(Path(path).read_bytes().decode("utf-8", errors="surrogateescape"))

    def to_text(self) -> str:
        out = []
        for ln in self._lines:
            if ln.dirty:
                ln.raw = f"key_{ln.key_id}:{ln.binding.to_value()}"
                ln.dirty = False
            out.append(ln.raw + ln.eol)
        return "\n".join(out)

    def save(self, path: str | Path) -> None:
        Path(path).write_bytes(self.to_text().encode("utf-8", errors="surrogateescape"))

    def binds(self) -> dict[str, Binding]:
        """key id -> current Binding (last occurrence wins for duplicated ids), file order."""
        return {ln.key_id: ln.binding for ln in self._lines if ln.key_id is not None}

    def set_binding(self, key_id: str, binding: Binding) -> bool:
        """Set every line with this id. Returns False if the id is not in the file."""
        hit = False
        for ln in self._lines:
            if ln.key_id == key_id:
                if ln.binding != binding:
                    ln.binding = binding
                    ln.dirty = True
                hit = True
        return hit


def _norm_mod(mod: str | None) -> str | None:
    mod = (mod or "").upper()
    return None if mod in ("", "NONE") else mod


def find_conflicts(binds: dict[str, Binding]) -> dict[Binding, list[str]]:
    """Bindings (not unbound) used by more than one key id. Same key AND same modifier."""
    seen: dict[Binding, list[str]] = {}
    for key_id, b in binds.items():
        if not b.is_unbound:
            seen.setdefault(b, []).append(key_id)
    return {b: ids for b, ids in seen.items() if len(ids) > 1}
