"""Demo mode: a throwaway copy of the test fixtures, so nothing real is ever read or written."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .discovery import Roots
from .options import UNBOUND, Binding, OptionsFile

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"

# Vanilla defaults, so the FTB One baseline has something to change in the second pack.
_VANILLA_DEFAULTS = {"sprint": "key.keyboard.left.control", "drop": "key.keyboard.q", "inventory": "key.keyboard.e",
                     "chat": "key.keyboard.t", "swapOffhand": "key.keyboard.f", "playerlist": "key.keyboard.tab"}
# New mod binds that land on keys the user's baseline already uses -> "need a look".
_EXTRA = ["key_key.newmod.open_menu:key.keyboard.z", "key_key.newmod.quick_action:key.keyboard.t",
          "key_key.newmod.toggle_view:key.keyboard.g"]
# Unbound in the demo copy, so the baseline has no claim on them and the pack can suggest Ctrl+F / Ctrl+O.
_UNBOUND = ("jei.focusSearch", "jei.toggleOverlay")


@dataclass
class DemoEnv:
    tmp: Path
    roots: Roots
    profile_path: Path

    def cleanup(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


def make_demo_env(base: Path | None = None) -> DemoEnv:
    src = FIXTURES / "ftb_one_options.txt"
    if not src.is_file():
        raise SystemExit(f"Demo mode needs the test fixtures ({src}); run it from a source checkout.")
    tmp = Path(tempfile.mkdtemp(prefix="mckeybinder-demo-", dir=base))
    text = src.read_bytes().decode("utf-8")
    for name in _UNBOUND:
        text = re.sub(rf"^key_key\.{re.escape(name)}:.*?(\r?)$", rf"key_key.{name}:key.keyboard.unknown\1",
                      text, flags=re.M)
    opts = OptionsFile(text)  # the real fixture has pack-default clashes; unbind the later ones so the demo starts clean
    seen: set[Binding] = set()
    for key_id, b in opts.binds().items():
        if not b.is_unbound and b in seen:
            opts.set_binding(key_id, UNBOUND)
        seen.add(b)
    text = opts.to_text()

    ftb = tmp / "ftb" / "FTB One"
    ftb.mkdir(parents=True)
    (ftb / "instance.json").write_text(json.dumps({"name": "FTB One", "mcVersion": "1.20.1", "modLoader": "forge"}))
    (ftb / "options.txt").write_text(text, encoding="utf-8", newline="")

    nl = "\r\n" if "\r\n" in text else "\n"
    changed = text
    for name, key in _VANILLA_DEFAULTS.items():
        changed = re.sub(rf"^key_key\.{name}:.*?(\r?)$", rf"key_key.{name}:{key}\1", changed, flags=re.M)
    changed = changed.rstrip("\r\n") + nl + nl.join(_EXTRA) + nl
    prism = tmp / "prism"
    (prism / "New Pack" / ".minecraft").mkdir(parents=True)
    (prism / "New Pack" / "instance.cfg").write_text("[General]\nname=New Pack\n")
    (prism / "New Pack" / "mmc-pack.json").write_text(json.dumps({"components": [
        {"uid": "net.minecraft", "version": "1.20.1"}, {"uid": "net.neoforged", "version": "47.1"}]}))
    (prism / "New Pack" / ".minecraft" / "options.txt").write_text(changed, encoding="utf-8", newline="")
    (prism / "Fresh Pack").mkdir()
    (prism / "Fresh Pack" / "instance.cfg").write_text("[General]\nname=Fresh Pack\n")

    van = tmp / "vanilla"
    van.mkdir()
    (van / "options.txt").write_text("version:3465\n" + "\n".join(
        f"key_key.{n}:{k}" for n, k in {"attack": "key.mouse.left", "forward": "key.keyboard.w",
                                        **_VANILLA_DEFAULTS}.items()) + "\n", encoding="utf-8")

    roots = Roots(ftb_instances=tmp / "ftb", prism_instances=prism, modrinth_profiles=[],
                  curseforge_instances=None, vanilla=van)
    return DemoEnv(tmp, roots, tmp / "profile.json")
