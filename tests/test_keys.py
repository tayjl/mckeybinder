import pytest

from mckeybinder.keys import (binding_from_keysym, binding_from_mouse, display_name, humanise_id, key_name,
                              keysym_to_key, pick_modifier)
from mckeybinder.options import UNBOUND, Binding


@pytest.mark.parametrize("keysym,expected", [
    ("a", "key.keyboard.a"), ("A", "key.keyboard.a"), ("7", "key.keyboard.7"), ("F5", "key.keyboard.f5"),
    ("F12", "key.keyboard.f12"), ("Left", "key.keyboard.left"), ("space", "key.keyboard.space"),
    ("Shift_L", "key.keyboard.left.shift"), ("Control_R", "key.keyboard.right.control"),
    ("grave", "key.keyboard.grave.accent"), ("bracketleft", "key.keyboard.left.bracket"),
    ("KP_1", "key.keyboard.keypad.1"), ("KP_Add", "key.keyboard.keypad.add"), ("KP_End", "key.keyboard.keypad.1"),
    ("Prior", "key.keyboard.page.up"), ("exclam", "key.keyboard.1"), ("asciitilde", "key.keyboard.grave.accent"),
    ("Caps_Lock", "key.keyboard.caps.lock"),
])
def test_keysym_to_key(keysym, expected):
    assert keysym_to_key(keysym) == expected


def test_unmappable_keysym():
    assert keysym_to_key("XF86AudioMute") is None
    assert binding_from_keysym("XF86AudioMute", set()) is None


def test_modifier_choice_and_binding():
    assert pick_modifier({"SHIFT", "CONTROL"}) == "CONTROL"
    assert pick_modifier(set()) is None
    assert binding_from_keysym("f", {"CONTROL"}) == Binding("key.keyboard.f", "CONTROL")


def test_mouse_buttons():
    assert binding_from_mouse(2, set()) == Binding("key.mouse.middle")
    assert binding_from_mouse(4, {"ALT"}) == Binding("key.mouse.4", "ALT")
    assert binding_from_mouse(9, set()) is None


@pytest.mark.parametrize("binding,text", [
    (Binding("key.keyboard.left.shift"), "Left Shift"),
    (Binding("key.mouse.4"), "Mouse 4"),
    (Binding("key.mouse.middle"), "Middle mouse"),
    (Binding("key.keyboard.f", "CONTROL"), "Ctrl + F"),
    (Binding("key.keyboard.keypad.1"), "Keypad 1"),
    (Binding("key.keyboard.grave.accent"), "` (Grave)"),
    (Binding("key.keyboard.f11"), "F11"),
    (Binding("key.keyboard.page.up", "SHIFT"), "Shift + Page Up"),
    (UNBOUND, "Unbound"),
    (None, "Unbound"),
])
def test_display_name(binding, text):
    assert display_name(binding) == text


def test_key_name_roundtrips_every_mapped_keysym_to_text():
    for ks in ("a", "F1", "KP_5", "Up", "minus", "Super_L"):
        assert key_name(keysym_to_key(ks))


@pytest.mark.parametrize("key_id,vanilla,text", [
    ("keybind.sophisticatedbackpacks.open_backpack", False, "Sophisticated Backpacks: Open backpack"),
    ("key.jei.focusSearch", False, "JEI: Focus search"),
    ("key.attack", True, "Minecraft: Attack"),
    ("key.hotbar.3", True, "Minecraft: Hotbar 3"),
    ("key.ftbultimine", False, "FTB Ultimine"),
    ("quark.keybind.camera_mode", False, "Quark: Camera mode"),
    ("mod.chiselsandbits.keys.key.redo", False, "Chisels & Bits: Redo"),
    ("key.unknownmod.some_action", False, "Unknownmod: Some action"),
    ("Reload Menu | CTRL + ALT + .", False, "Reload Menu | CTRL + ALT + ."),
])
def test_humanise_id(key_id, vanilla, text):
    assert humanise_id(key_id, vanilla) == text


def test_modifier_makes_a_different_binding_not_a_conflict():
    from mckeybinder.keys import clashes_with
    m, ctrl_m, shift_m = Binding("key.keyboard.m"), Binding("key.keyboard.m", "CONTROL"), Binding("key.keyboard.m", "SHIFT")
    binds = {"a": m, "b": ctrl_m, "c": shift_m, "d": UNBOUND, "e": UNBOUND}
    assert clashes_with(binds, "b") == [] and clashes_with(binds, "a") == [] and clashes_with(binds, "c") == []
    assert clashes_with(binds, "d") == []  # unbound never clashes
    binds["x"] = Binding("key.keyboard.m", "CONTROL")
    assert clashes_with(binds, "b") == ["x"] and clashes_with(binds, "x") == ["b"]


def test_categorise_groups_and_drops_minecraft_prefix():
    from mckeybinder.keys import categorise, short_name
    assert categorise("key.forward", True) == ("Movement", "Forward")
    assert categorise("key.hotbar.3", True)[0] == "Inventory"
    assert categorise("key.chat", True) == ("Gameplay", "Chat")
    assert categorise("key.jei.focusSearch", False)[0] == "JEI"
    assert short_name("key.chat", True) == "Chat"
    assert short_name("key.jei.focusSearch", False).startswith("JEI: ")
