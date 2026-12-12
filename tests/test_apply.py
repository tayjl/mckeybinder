import os
import stat
from datetime import datetime, timedelta

from mckeybinder.apply import (NOT_RUNNING, RUNNING, UNKNOWN, apply_plan, list_backups, make_backup,
                               minecraft_status, restore_latest_backup)
from mckeybinder.discovery import Instance
from mckeybinder.options import Binding, OptionsFile
from mckeybinder.plan import PlanEntry, compute_plan
from mckeybinder.profile import Profile
from mckeybinder.recommend import Recommendation

K = Binding.from_short


def _instance(tmp_path, options):
    return Instance("ftb", "FTB One", tmp_path, options)


def _setup(ftb_one_path):
    binds = OptionsFile.load(ftb_one_path).binds()
    prof = Profile(baseline={"key.drop": K("p"), "key.chat": K("keypad.1")})
    return binds, prof, compute_plan(binds, prof)


def test_status_detection(tmp_path):
    inst = tmp_path / "Instances" / "Pack One"
    lines = [f'javaw.exe -Dfoo --gameDir "{inst}" net.minecraft.Main']
    assert minecraft_status(inst, lambda: lines) == RUNNING
    assert minecraft_status(str(inst).replace("\\", "/").upper(), lambda: lines) == RUNNING  # slash/case-insensitive
    assert minecraft_status(tmp_path / "Instances" / "Pack Two", lambda: lines) == NOT_RUNNING
    assert minecraft_status(inst, lambda: []) == NOT_RUNNING

    def boom():
        raise OSError("powershell missing")

    assert minecraft_status(inst, boom) == UNKNOWN


def test_apply_backs_up_writes_and_remembers(tmp_path, ftb_one_path):
    original = ftb_one_path.read_bytes()
    binds, prof, plan = _setup(ftb_one_path)
    assert plan.review
    res = apply_plan(_instance(tmp_path, ftb_one_path), plan, prof, lister=lambda: [])
    assert res.ok and res.status == NOT_RUNNING
    assert res.backup_path.name.startswith("options.txt.mckeybinder-") and res.backup_path.name.endswith(".bak")
    assert res.backup_path.read_bytes() == original
    new = OptionsFile.load(ftb_one_path)
    assert new.binds()["key.drop"] == K("p") and new.binds()["key.chat"] == K("keypad.1")
    for e in plan.review:
        assert new.binds()[e.key_id] == e.recommendation.binding
    # only key lines changed, line endings preserved
    old_lines, new_lines = original.split(b"\r\n"), ftb_one_path.read_bytes().split(b"\r\n")
    assert len(old_lines) == len(new_lines)
    assert all(o == n for o, n in zip(old_lines, new_lines) if not o.startswith(b"key_"))
    # accepted mod-key choices are remembered; vanilla review keys are not
    # ...but only convention/remembered picks; 'nearest'/'default' fallbacks are arbitrary
    mod_review = [e for e in plan.review if not e.is_vanilla]
    assert mod_review
    for e in mod_review:
        if e.recommendation.source in ("convention", "remembered"):
            assert prof.remembered[e.key_id] == e.recommendation.binding
        else:
            assert e.key_id not in prof.remembered
    assert not any(e.key_id in prof.remembered for e in plan.review if e.is_vanilla)
    assert not list(tmp_path.glob("*.tmp"))


def test_restore_latest_backup(tmp_path, ftb_one_path):
    original = ftb_one_path.read_bytes()
    _, prof, plan = _setup(ftb_one_path)
    inst = _instance(tmp_path, ftb_one_path)
    first = apply_plan(inst, plan, prof, lister=lambda: [])
    assert ftb_one_path.read_bytes() != original
    second = make_backup(ftb_one_path)  # same-second collision must not overwrite
    assert second != first.backup_path and list_backups(ftb_one_path) == [first.backup_path, second]
    res = restore_latest_backup(inst, lister=lambda: [])
    assert res.ok and res.backup_path == second
    assert second.read_bytes() == ftb_one_path.read_bytes() != original  # latest = the post-apply copy
    ftb_one_path.write_bytes(b"x")
    first.backup_path.touch()
    assert restore_latest_backup(inst, lister=lambda: []).ok


def test_refuses_when_running_or_unknown_or_no_options(tmp_path, ftb_one_path):
    original = ftb_one_path.read_bytes()
    _, prof, plan = _setup(ftb_one_path)
    inst = _instance(tmp_path, ftb_one_path)
    res = apply_plan(inst, plan, prof, lister=lambda: [f"javaw -Dx --gameDir {tmp_path}"])
    assert not res.ok and res.status == RUNNING and ftb_one_path.read_bytes() == original and not list_backups(ftb_one_path)

    def boom():
        raise RuntimeError

    res = apply_plan(inst, plan, prof, lister=boom)
    assert not res.ok and res.status == UNKNOWN and ftb_one_path.read_bytes() == original
    assert apply_plan(inst, plan, prof, lister=boom, ignore_unknown_status=True).ok
    assert not restore_latest_backup(_instance(tmp_path, ftb_one_path), lister=lambda: [f"java {tmp_path}"]).ok
    missing = apply_plan(_instance(tmp_path, None), plan, prof, lister=lambda: [])
    assert not missing.ok and "launch the pack once" in missing.message


def test_restore_without_backup(tmp_path, ftb_one_path):
    assert not restore_latest_backup(_instance(tmp_path, ftb_one_path), lister=lambda: []).ok


def test_status_requires_path_boundary(tmp_path):
    pack, pack2 = tmp_path / "instances" / "Pack", tmp_path / "instances" / "Pack 2"
    on_pack2 = [f'javaw.exe --gameDir "{pack2}" -Xmx4G', f"java -cp {pack2}\\libs\\a.jar x"]
    assert minecraft_status(pack, lambda: on_pack2) == NOT_RUNNING
    assert minecraft_status(pack2, lambda: on_pack2) == RUNNING
    for line in (f'javaw --gameDir "{pack}" x', f"java --gameDir {pack} -Xmx2G", f"java -cp {pack}\\libs\\a.jar x",
                 f"java --gameDir {pack}"):
        assert minecraft_status(pack, lambda line=line: [line]) == RUNNING, line


def _read_only(path):
    os.chmod(path, stat.S_IREAD)
    return path


def test_read_only_options_fails_cleanly(tmp_path, ftb_one_path):
    original = ftb_one_path.read_bytes()
    _, prof, plan = _setup(ftb_one_path)
    _read_only(ftb_one_path)
    try:
        res = apply_plan(_instance(tmp_path, ftb_one_path), plan, prof, lister=lambda: [])
        assert not res.ok and "read-only" in res.message
        assert not prof.remembered
    finally:
        os.chmod(ftb_one_path, stat.S_IWRITE | stat.S_IREAD)
    assert ftb_one_path.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == ["options.txt"]  # no .bak, no .tmp


def test_write_failure_removes_backup_and_tmp(tmp_path, ftb_one_path, monkeypatch):
    original = ftb_one_path.read_bytes()
    _, prof, plan = _setup(ftb_one_path)

    def deny(src, dst):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(os, "replace", deny)
    res = apply_plan(_instance(tmp_path, ftb_one_path), plan, prof, lister=lambda: [])
    monkeypatch.undo()
    assert not res.ok and "Access is denied" in res.message and res.backup_path is None
    assert ftb_one_path.read_bytes() == original and not prof.remembered
    assert sorted(p.name for p in tmp_path.iterdir()) == ["options.txt"]


def test_restore_makes_safety_backup(tmp_path, ftb_one_path):
    original = ftb_one_path.read_bytes()
    _, prof, plan = _setup(ftb_one_path)
    inst = _instance(tmp_path, ftb_one_path)
    first = apply_plan(inst, plan, prof, lister=lambda: [])
    applied = ftb_one_path.read_bytes()
    ftb_one_path.write_bytes(applied + b"# hand edit\r\n")  # something that exists only in the current file
    res = restore_latest_backup(inst, lister=lambda: [])
    assert res.ok and res.backup_path == first.backup_path and ftb_one_path.read_bytes() == original
    backups = list_backups(ftb_one_path)
    assert len(backups) == 2 and backups[-1].read_bytes() == applied + b"# hand edit\r\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_no_diff_apply_writes_and_backs_up_nothing(tmp_path, ftb_one_path):
    _, prof, plan = _setup(ftb_one_path)
    inst = _instance(tmp_path, ftb_one_path)
    assert apply_plan(inst, plan, prof, lister=lambda: []).ok
    before, mtime, n = ftb_one_path.read_bytes(), ftb_one_path.stat().st_mtime_ns, len(list_backups(ftb_one_path))
    res = apply_plan(inst, plan, prof, lister=lambda: [])  # same plan again: everything is already in place
    assert res.ok and res.backup_path is None and not res.changes and "Nothing to change" in res.message
    assert ftb_one_path.read_bytes() == before and ftb_one_path.stat().st_mtime_ns == mtime
    assert len(list_backups(ftb_one_path)) == n


def test_missing_ids_are_skipped_not_reported_or_remembered(tmp_path):
    opts = tmp_path / "options.txt"
    opts.write_text("key_mod.a:key.keyboard.q\nkey_mod.b:key.keyboard.unknown\n")
    plan = compute_plan({"mod.a": K("q"), "mod.b": Binding(), "mod.gone": K("q")}, Profile(),
                        conventions=())
    plan.review.append(PlanEntry("mod.gone", K("q"), Binding(), "review", None,
                                 Recommendation(K("z"), "Convention: x", "convention")))
    plan.review.append(PlanEntry("mod.a", K("q"), Binding(), "review", None,
                                 Recommendation(K("y"), "Convention: x", "convention")))
    prof = Profile()
    res = apply_plan(_instance(tmp_path, opts), plan, prof, lister=lambda: [])
    assert res.ok and res.skipped == ["mod.gone"] and set(res.changes) == {"mod.a"}
    assert set(prof.remembered) == {"mod.a"}


def test_only_convention_remembered_or_override_choices_are_remembered(tmp_path):
    opts = tmp_path / "options.txt"
    opts.write_text("".join(f"key_mod.{n}:key.keyboard.q\n" for n in "abcd"))
    plan = compute_plan({f"mod.{n}": K("q") for n in "abcd"}, Profile(), conventions=())
    plan.review = [PlanEntry(f"mod.{n}", K("q"), Binding(), "review", None, Recommendation(K(k), "r", src))
                   for n, k, src in (("a", "e", "nearest"), ("b", "f", "default"), ("c", "g", "convention"),
                                     ("d", "h", "nearest"))]
    prof = Profile()
    assert apply_plan(_instance(tmp_path, opts), plan, prof, {"mod.d": K("j")}, lister=lambda: []).ok
    assert prof.remembered == {"mod.c": K("g"), "mod.d": K("j")}


def test_refuses_new_clash_but_allows_existing_ones(tmp_path):
    opts = tmp_path / "options.txt"
    opts.write_text("key_mod.a:key.keyboard.q\nkey_mod.b:key.keyboard.w\nkey_mod.c:key.keyboard.e\n"
                    "key_mod.d:key.keyboard.e\n")  # c and d already clash
    plan = compute_plan({"mod.a": K("q"), "mod.b": K("w"), "mod.c": K("e"), "mod.d": K("e")}, Profile(),
                        conventions=())
    plan.review = [PlanEntry("mod.a", K("q"), Binding(), "review", None, Recommendation(K("w"), "r", "nearest"))]
    res = apply_plan(_instance(tmp_path, opts), plan, Profile(), lister=lambda: [])
    assert not res.ok and "mod.a" in res.message and "mod.b" in res.message
    assert opts.read_text().startswith("key_mod.a:key.keyboard.q") and not list_backups(opts)
    plan.review = [PlanEntry("mod.a", K("q"), Binding(), "review", None, Recommendation(K("r"), "r", "nearest"))]
    assert apply_plan(_instance(tmp_path, opts), plan, Profile(), lister=lambda: []).ok  # c/d clash untouched


def test_backups_pruned_to_newest_ten_and_foreign_files_kept(tmp_path):
    opts = tmp_path / "options.txt"
    opts.write_text("key_mod.a:key.keyboard.q\n")
    start = datetime(2026, 1, 1, 12, 0, 0)
    old = [make_backup(opts, start + timedelta(minutes=i)) for i in range(12)]
    foreign = [tmp_path / "options.txt.mckeybinder-notes.bak", tmp_path / "options.txt.bak",
               tmp_path / "options.txt.mckeybinder.tmp"]
    for f in foreign:
        f.write_text("mine")
    plan = compute_plan({"mod.a": K("q")}, Profile(), conventions=())
    plan.review = [PlanEntry("mod.a", K("q"), Binding(), "review", None, Recommendation(K("e"), "r", "convention"))]
    res = apply_plan(_instance(tmp_path, opts), plan, Profile(), lister=lambda: [])
    kept = list_backups(opts)
    assert res.ok and len(kept) == 10 and res.backup_path == kept[-1]
    assert kept[:-1] == old[3:]  # 12 old + the new one = 13; the 3 oldest are pruned
    assert all(f.exists() for f in foreign)
