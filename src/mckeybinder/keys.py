"""Pure helpers: Tk events -> Minecraft key names, and readable names for keys and bind ids. No Tk import."""
from __future__ import annotations

import re

from .options import Binding, find_conflicts

_KB = "key.keyboard."

# Tk keysym -> Minecraft key name (after "key.keyboard.").
_SPECIAL = {
    "space": "space", "Return": "enter", "Tab": "tab", "BackSpace": "backspace", "Delete": "delete",
    "Insert": "insert", "Home": "home", "End": "end", "Prior": "page.up", "Next": "page.down",
    "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "Caps_Lock": "caps.lock", "Num_Lock": "num.lock", "Scroll_Lock": "scroll.lock", "Pause": "pause",
    "Print": "print.screen", "Menu": "menu",
    "Shift_L": "left.shift", "Shift_R": "right.shift", "Control_L": "left.control",
    "Control_R": "right.control", "Alt_L": "left.alt", "Alt_R": "right.alt",
    "Super_L": "left.win", "Super_R": "right.win", "Win_L": "left.win", "Win_R": "right.win",
    "grave": "grave.accent", "minus": "minus", "equal": "equal", "bracketleft": "left.bracket",
    "bracketright": "right.bracket", "backslash": "backslash", "semicolon": "semicolon",
    "apostrophe": "apostrophe", "comma": "comma", "period": "period", "slash": "slash",
    "KP_Add": "keypad.add", "KP_Subtract": "keypad.subtract", "KP_Multiply": "keypad.multiply",
    "KP_Divide": "keypad.divide", "KP_Decimal": "keypad.decimal", "KP_Enter": "keypad.enter",
    "KP_Equal": "keypad.equal",
    # Keypad with NumLock off reports navigation keysyms.
    "KP_Insert": "keypad.0", "KP_End": "keypad.1", "KP_Down": "keypad.2", "KP_Next": "keypad.3",
    "KP_Left": "keypad.4", "KP_Begin": "keypad.5", "KP_Right": "keypad.6", "KP_Home": "keypad.7",
    "KP_Up": "keypad.8", "KP_Prior": "keypad.9", "KP_Delete": "keypad.decimal",
}
# What a US keyboard types with Shift held, so Shift+1 still captures "1" plus the Shift modifier.
_SHIFTED = {
    "exclam": "1", "at": "2", "numbersign": "3", "dollar": "4", "percent": "5", "asciicircum": "6",
    "ampersand": "7", "asterisk": "8", "parenleft": "9", "parenright": "0", "underscore": "minus",
    "plus": "equal", "braceleft": "bracketleft", "braceright": "bracketright", "bar": "backslash",
    "colon": "semicolon", "quotedbl": "apostrophe", "less": "comma", "greater": "period",
    "question": "slash", "asciitilde": "grave",
}
for _k, _v in _SHIFTED.items():
    _SPECIAL[_k] = _SPECIAL.get(_v, _v)

# Modifier keysyms -> options.txt modifier.
MODIFIER_KEYSYMS = {"Shift_L": "SHIFT", "Shift_R": "SHIFT", "Control_L": "CONTROL", "Control_R": "CONTROL",
                    "Alt_L": "ALT", "Alt_R": "ALT"}
_MOD_ORDER = ("CONTROL", "ALT", "SHIFT")  # only one modifier fits in options.txt; first held wins

# Mouse: Tk button number -> Minecraft name (after "key.mouse.").
_MOUSE = {1: "left", 2: "middle", 3: "right", 4: "4", 5: "5"}


def keysym_to_key(keysym: str) -> str | None:
    """Tk keysym -> Minecraft key id (``key.keyboard.a``), or None if we can't map it."""
    if len(keysym) == 1 and keysym.isascii() and keysym.isalnum():
        return _KB + keysym.lower()
    if re.fullmatch(r"F([1-9]|1\d|2[0-5])", keysym):
        return _KB + keysym.lower()
    if m := re.fullmatch(r"KP_([0-9])", keysym):
        return f"{_KB}keypad.{m[1]}"
    name = _SPECIAL.get(keysym)
    return _KB + name if name else None


def mouse_button_to_key(button: int) -> str | None:
    name = _MOUSE.get(button)
    return f"key.mouse.{name}" if name else None


def pick_modifier(held: set[str]) -> str | None:
    """Choose the modifier to store from the set of held modifiers (SHIFT/CONTROL/ALT)."""
    return next((m for m in _MOD_ORDER if m in held), None)


def binding_from_keysym(keysym: str, held_modifiers: set[str]) -> Binding | None:
    key = keysym_to_key(keysym)
    return Binding(key, pick_modifier(held_modifiers)) if key else None


def binding_from_mouse(button: int, held_modifiers: set[str]) -> Binding | None:
    key = mouse_button_to_key(button)
    return Binding(key, pick_modifier(held_modifiers)) if key else None


_MOD_NAMES = {"SHIFT": "Shift", "CONTROL": "Ctrl", "ALT": "Alt"}
_PLAIN = {"page.up": "Page Up", "page.down": "Page Down", "grave.accent": "` (Grave)", "left.bracket": "[",
          "right.bracket": "]", "backslash": "\\", "semicolon": ";", "apostrophe": "'", "comma": ",",
          "period": ".", "slash": "/", "minus": "-", "equal": "=", "left.win": "Left Win", "right.win": "Right Win",
          "print.screen": "Print Screen"}
_KEYPAD = {"add": "+", "subtract": "-", "multiply": "*", "divide": "/", "decimal": ".", "enter": "Enter",
           "equal": "="}


def key_name(key: str) -> str:
    """``key.keyboard.left.shift`` -> ``Left Shift``; ``key.mouse.4`` -> ``Mouse 4``."""
    if key.startswith("key.mouse."):
        n = key.removeprefix("key.mouse.")
        return {"left": "Left mouse", "right": "Right mouse", "middle": "Middle mouse"}.get(n, f"Mouse {n}")
    n = key.removeprefix(_KB)
    if n.startswith("keypad."):
        k = n.removeprefix("keypad.")
        return f"Keypad {_KEYPAD.get(k, k)}"
    if n in _PLAIN:
        return _PLAIN[n]
    if len(n) == 1:
        return n.upper()
    if re.fullmatch(r"f\d+", n):
        return n.upper()
    return n.replace(".", " ").title()


def display_name(b: Binding | None) -> str:
    """Readable text for a binding: ``Ctrl + F``, ``Left Shift``, ``Mouse 4``, ``Unbound``."""
    if b is None or b.is_unbound:
        return "Unbound"
    name = key_name(b.key)
    return f"{_MOD_NAMES.get(b.modifier, (b.modifier or '').title())} + {name}" if b.modifier else name


# ---- readable bind ids -------------------------------------------------------------------------

MOD_NAMES = {
    "jei": "JEI", "ae2": "Applied Energistics 2", "ftbchunks": "FTB Chunks", "ftbultimine": "FTB Ultimine",
    "ftbteams": "FTB Teams", "sophisticatedbackpacks": "Sophisticated Backpacks",
    "simplybackpacks": "Simply Backpacks", "ironjetpacks": "Iron Jetpacks", "ars_nouveau": "Ars Nouveau",
    "ars_elemental": "Ars Elemental", "craftingtweaks": "Crafting Tweaks", "refinedstorage": "Refined Storage",
    "refinedstorageaddons": "Refined Storage Addons", "integratedterminals": "Integrated Terminals",
    "integrateddynamics": "Integrated Dynamics", "pneumaticcraft": "PneumaticCraft", "buildinggadgets": "Building Gadgets",
    "chiselsandbits": "Chisels & Bits", "immersiveengineering": "Immersive Engineering",
    "immersivepetroleum": "Immersive Petroleum", "the_bumblezone": "The Bumblezone", "toms_storage": "Tom's Storage",
    "inventorysorter": "Inventory Sorter", "industrialforegoing": "Industrial Foregoing", "sfm": "Super Factory Manager",
    "cofh": "CoFH", "mekanism": "Mekanism", "mekanismadditions": "Mekanism Additions", "occultism": "Occultism",
    "evilcraft": "EvilCraft", "hexerei": "Hexerei", "aether": "The Aether", "quark": "Quark", "create": "Create",
    "tetra": "Tetra", "supplementaries": "Supplementaries", "simplemagnets": "Simple Magnets",
    "mininggadgets": "Mining Gadgets", "advancedperipherals": "Advanced Peripherals", "toastcontrol": "Toast Control",
    "structurecompass": "Structure Compass", "lightoverlay": "Light Overlay", "modernfix": "ModernFix",
    "botania_corporea_request": "Botania", "hammerlib": "HammerLib", "findme": "FindMe", "curios": "Curios",
    "cyclic": "Cyclic", "configured": "Configured", "placebo": "Placebo", "neat": "Neat",
}
_NOISE = {"key", "keys", "keybind", "keybinds", "keyinfo", "binding", "mod"}
_VANILLA_LABEL = "Minecraft"


def _words(s: str) -> str:
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", s.replace("_", " ").replace("-", " "))
    return " ".join(s.split()).lower()


def _mod_label(seg: str) -> str:
    return MOD_NAMES.get(seg.lower()) or _words(seg).title()


def humanise_id(key_id: str, is_vanilla: bool = False) -> str:
    """``keybind.sophisticatedbackpacks.open_backpack`` -> ``Sophisticated Backpacks: Open backpack``."""
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", key_id):
        return key_id  # odd ids (spaces, pipes) are already human text
    parts = key_id.split(".")
    if parts[0] == "key" and len(parts) > 1:  # `key.jei.x`, `key.attack`
        parts = parts[1:]
    elif parts[0] in {"keybind", "mod"}:
        parts = parts[1:]
    if is_vanilla or len(parts) == 1:
        action = " ".join(_words(p) for p in parts)
        action = action.capitalize()
        return f"{_VANILLA_LABEL}: {action}" if is_vanilla else _mod_label(parts[0])
    mod, rest = parts[0], [p for p in parts[1:] if p.lower() not in _NOISE] or parts[1:]
    action = " ".join(_words(p) for p in rest).strip().capitalize()
    return f"{_mod_label(mod)}: {action}"


_MOVEMENT = {"forward", "back", "left", "right", "jump", "sneak", "sprint"}
_INVENTORY = {"inventory", "drop", "swapOffhand", "pickItem", "saveToolbarActivator", "loadToolbarActivator"}
CATEGORY_ORDER = ["Movement", "Gameplay", "Inventory"]  # then one group per mod, alphabetical


def categorise(key_id: str, is_vanilla: bool) -> tuple[str, str]:
    """(group, action) for a bind id. Vanilla actions drop the repeated "Minecraft:" prefix."""
    label = humanise_id(key_id, is_vanilla)
    if is_vanilla:
        name = key_id[4:]
        group = "Movement" if name in _MOVEMENT else "Inventory" if name in _INVENTORY or name.startswith("hotbar.") \
            else "Gameplay"
        return group, label.removeprefix(f"{_VANILLA_LABEL}: ")
    group, sep, action = label.partition(": ")
    return (group, action) if sep else (label, label)


def short_name(key_id: str, is_vanilla: bool) -> str:
    """Readable action name; for vanilla actions without the "Minecraft:" prefix."""
    return categorise(key_id, is_vanilla)[1] if is_vanilla else humanise_id(key_id, False)


GROUP_ORDER = ["ftb", "prism", "modrinth", "curseforge", "vanilla"]
LAUNCHER_NAMES = {"ftb": "FTB App", "prism": "Prism", "modrinth": "Modrinth", "curseforge": "CurseForge",
                  "vanilla": "Vanilla"}


def clashes_with(final_binds: dict[str, Binding], key_id: str) -> list[str]:
    """Other ids sharing this id's exact (key, modifier) in ``final_binds``; Ctrl+M never clashes with M."""
    b = final_binds.get(key_id)
    if b is None or b.is_unbound:
        return []
    return [k for k in find_conflicts(final_binds).get(b, []) if k != key_id]
