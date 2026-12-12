import json

from mckeybinder.discovery import Roots, default_roots, discover


def _write(p, text="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_ftb(tmp_path):
    d = tmp_path / "ftb one"
    _write(d / "instance.json", json.dumps({"name": "FTB One", "mcVersion": "1.19.2", "modLoader": "1.19.2-forge-43.3.5"}))
    _write(d / "options.txt")
    _write(tmp_path / "unlaunched" / "instance.json", json.dumps({"name": "Fresh", "mcVersion": "1.20.1"}))
    _write(tmp_path / "categories.json")  # stray file at the root is ignored
    got = {i.name: i for i in discover(Roots(ftb_instances=tmp_path))}
    one = got["FTB One"]
    assert (one.launcher, one.mc_version, one.loader) == ("ftb", "1.19.2", "1.19.2-forge-43.3.5")
    assert one.options_path == d / "options.txt"
    assert got["Fresh"].options_path is None  # "launch the pack once first"


def test_prism(tmp_path):
    a, b = tmp_path / "dirA", tmp_path / "dirB"
    _write(a / "instance.cfg", "[General]\r\nname=Pretty Name\r\n")
    _write(a / ".minecraft" / "options.txt")
    _write(a / "mmc-pack.json", json.dumps({"components": [
        {"uid": "net.minecraft", "version": "1.20.1"}, {"uid": "net.neoforged", "version": "47.1"}]}))
    _write(b / "instance.cfg", "[General]\nname=Other\n")
    _write(b / "minecraft" / "options.txt")
    _write(tmp_path / "instgroups.json")
    (tmp_path / "no-cfg").mkdir()
    got = {i.name: i for i in discover(Roots(prism_instances=tmp_path))}
    assert set(got) == {"Pretty Name", "Other"}
    assert got["Pretty Name"].options_path == a / ".minecraft" / "options.txt"
    assert (got["Pretty Name"].mc_version, got["Pretty Name"].loader) == ("1.20.1", "neoforge 47.1")
    assert got["Other"].options_path == b / "minecraft" / "options.txt"


def test_modrinth_both_dirs(tmp_path):
    r1, r2 = tmp_path / "ModrinthApp", tmp_path / "theseus"
    _write(r1 / "Cobblemon" / "options.txt")
    _write(r2 / "Pack" / "profile.json", json.dumps({"metadata": {"name": "Display", "game_version": "1.21", "loader": "fabric"}}))
    got = {i.name: i for i in discover(Roots(modrinth_profiles=[r1, r2, tmp_path / "missing"]))}
    assert got["Cobblemon"].launcher == "modrinth" and got["Cobblemon"].options_path
    assert (got["Display"].mc_version, got["Display"].loader, got["Display"].options_path) == ("1.21", "fabric", None)


def test_curseforge(tmp_path):
    _write(tmp_path / "ATM" / "minecraftinstance.json", json.dumps({"name": "ATM 9", "gameVersion": "1.20.1", "baseModLoader": {"name": "forge-47.2"}}))
    _write(tmp_path / "ATM" / "options.txt")
    _write(tmp_path / "Bare" / "options.txt")
    got = {i.name: i for i in discover(Roots(curseforge_instances=tmp_path))}
    assert (got["ATM 9"].mc_version, got["ATM 9"].loader) == ("1.20.1", "forge-47.2")
    assert got["Bare"].launcher == "curseforge"


def test_vanilla_and_missing_roots(tmp_path):
    _write(tmp_path / "options.txt")
    [v] = discover(Roots(vanilla=tmp_path))
    assert (v.launcher, v.name, v.options_path) == ("vanilla", "Vanilla", tmp_path / "options.txt")
    assert discover(Roots(vanilla=tmp_path / "nope", ftb_instances=tmp_path / "nope")) == []


def test_default_roots_come_from_env():
    r = default_roots({"LOCALAPPDATA": "L", "APPDATA": "A", "USERPROFILE": "U"})
    assert str(r.ftb_instances).replace("\\", "/") == "L/.ftba/instances"
    assert [str(p).replace("\\", "/") for p in r.modrinth_profiles] == ["A/ModrinthApp/profiles", "A/com.modrinth.theseus/profiles"]
    assert str(r.curseforge_instances).replace("\\", "/") == "U/curseforge/minecraft/Instances"
    assert default_roots({}).ftb_instances is None
