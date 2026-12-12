import pytest

from mckeybinder.options import Binding
from mckeybinder.profile import (Profile, ProfileError, clear_baseline, default_profile_path, import_baseline,
                                 load_profile, remember, save_profile, set_baseline)

B = Binding("key.keyboard.b")


def test_default_path_uses_appdata():
    assert str(default_profile_path({"APPDATA": "A"})).replace("\\", "/") == "A/mckeybinder/profile.json"


def test_save_load_round_trip(tmp_path):
    p = Profile()
    set_baseline(p, "key.forward", Binding("key.keyboard.e"))
    set_baseline(p, "jei.x", Binding("key.keyboard.f", "CONTROL"))
    remember(p, "mod.y", B)
    path = save_profile(p, tmp_path / "sub" / "profile.json")
    assert load_profile(path) == p
    assert '"version": 1' in path.read_text()


def test_missing_file_is_empty_and_corrupt_raises(tmp_path):
    assert load_profile(tmp_path / "none.json") == Profile()
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    with pytest.raises(ValueError):
        load_profile(bad)
    bad.write_text('{"version": 99}')
    with pytest.raises(ValueError):
        load_profile(bad)


def test_import_baseline_all_and_subset(ftb_one_path):
    p = Profile()
    n = import_baseline(p, ftb_one_path)
    assert n == len(p.baseline) > 100
    assert "key.keyboard.unknown" not in {b.key for b in p.baseline.values()}
    sub = Profile()
    assert import_baseline(sub, ftb_one_path, only=["key.forward", "key.jei.showRecipe", "key.nonexistent"]) == 2
    assert set(sub.baseline) == {"key.forward", "key.jei.showRecipe"}


def test_set_and_clear_baseline_and_remember_rules():
    p = Profile()
    remember(p, "m.k", B)
    set_baseline(p, "m.k", Binding("key.keyboard.n"))  # explicit baseline supersedes remembered
    assert "m.k" not in p.remembered
    remember(p, "m.k", B)  # ...and remembered never shadows a baseline key
    assert "m.k" not in p.remembered
    clear_baseline(p, "m.k")
    assert p.baseline == {}
    remember(p, "m.u", Binding())  # unbound choices are not remembered
    assert p.remembered == {}


def test_corrupt_profile_is_renamed_aside_and_error_is_clear(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text("{nope")
    with pytest.raises(ProfileError) as ei:
        load_profile(path)
    moved = ei.value.moved_to
    assert moved and moved.name.startswith("profile.json.corrupt-") and moved.read_text() == "{nope"
    assert not path.exists()  # a later save can't clobber real data; GUI continues with an empty profile
    assert load_profile(path) == Profile()


def test_bad_binding_strings_are_rejected_on_load(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text('{"version": 1, "baseline": {"key.jump": "space"}, "remembered": {}}')
    with pytest.raises(ProfileError):
        load_profile(path)
    assert list(tmp_path.glob("profile.json.corrupt-*"))
    path.write_text('{"version": 1, "baseline": {"key.jump": 5}}')
    with pytest.raises(ProfileError):
        load_profile(path)


def test_save_uses_unique_tmp_and_leaves_no_litter(tmp_path):
    p = Profile()
    set_baseline(p, "key.jump", Binding("key.keyboard.space"))
    (tmp_path / "profile.json.tmp").write_text("someone else's file")  # old fixed tmp name must not be touched
    save_profile(p, tmp_path / "profile.json")
    save_profile(p, tmp_path / "profile.json")
    assert (tmp_path / "profile.json.tmp").read_text() == "someone else's file"
    assert sorted(x.name for x in tmp_path.iterdir()) == ["profile.json", "profile.json.tmp"]
