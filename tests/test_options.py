from mckeybinder.options import UNBOUND, Binding, OptionsFile, find_conflicts

from conftest import FIXTURE


def test_fixture_round_trip_is_byte_identical():
    raw = FIXTURE.read_bytes()
    assert OptionsFile.load(FIXTURE).to_text().encode("utf-8") == raw


def test_fixture_parses_expected_counts():
    binds = OptionsFile.load(FIXTURE).binds()
    assert len(binds) > 300
    assert sum(b.is_unbound for b in binds.values()) > 100
    assert binds["key.attack"] == Binding("key.mouse.left")


def test_modifier_parsing():
    binds = OptionsFile.load(FIXTURE).binds()
    assert binds["key.jei.focusSearch"] == Binding("key.keyboard.f", "CONTROL")
    assert binds["key.integratedterminals.terminal.tab.previous"] == Binding("key.keyboard.tab", "SHIFT")
    assert binds["key.inventorysorter.itemin"] == Binding("key.mouse.100")
    assert binds["keybind.sophisticatedbackpacks.toggle_upgrade_1"] == Binding("key.keyboard.z", "ALT")


def test_odd_ids_and_duplicates_survive():
    text = "key_Reload Menu | CTRL + ALT + :key.keyboard.r\nkey_a.b:key.keyboard.c\nkey_a.b:key.keyboard.c\n"
    o = OptionsFile(text)
    assert o.binds()["Reload Menu | CTRL + ALT + "] == Binding("key.keyboard.r")
    assert o.set_binding("a.b", Binding("key.keyboard.x", "ALT"))
    assert o.to_text() == "key_Reload Menu | CTRL + ALT + :key.keyboard.r\nkey_a.b:key.keyboard.x:ALT\nkey_a.b:key.keyboard.x:ALT\n"


def test_set_binding_only_touches_that_line_and_keeps_line_endings():
    for eol in ("\r\n", "\n"):
        text = eol.join(["version:3465", "key_key.attack:key.mouse.left", "lang:en_us", "key_x.y:key.keyboard.q:SHIFT"])
        o = OptionsFile(text)  # no trailing newline on purpose
        o.set_binding("x.y", UNBOUND)
        assert o.to_text() == eol.join(["version:3465", "key_key.attack:key.mouse.left", "lang:en_us",
                                        "key_x.y:key.keyboard.unknown"])


def test_none_modifier_normalised_but_untouched_lines_stay_identical():
    text = "key_a.b:key.keyboard.c:NONE\n"
    o = OptionsFile(text)
    assert o.binds()["a.b"] == Binding("key.keyboard.c")
    assert o.to_text() == text


def test_set_unknown_id_returns_false():
    assert OptionsFile("key_a:key.keyboard.b\n").set_binding("nope", UNBOUND) is False


def test_binding_helpers():
    assert Binding.from_short("b+ALT") == Binding("key.keyboard.b", "ALT")
    assert Binding.from_short("mouse.middle") == Binding("key.mouse.middle")
    assert Binding.from_short("keypad.8").to_value() == "key.keyboard.keypad.8"
    assert Binding("key.keyboard.b", "ALT").short() == "Alt+B"
    assert Binding("key.mouse.middle").short() == "Middle mouse"


def test_find_conflicts_needs_same_key_and_modifier_and_ignores_unbound():
    b = Binding
    binds = {"a": b("key.keyboard.r"), "b": b("key.keyboard.r"), "c": b("key.keyboard.r", "ALT"),
             "d": UNBOUND, "e": UNBOUND}
    assert find_conflicts(binds) == {b("key.keyboard.r"): ["a", "b"]}
