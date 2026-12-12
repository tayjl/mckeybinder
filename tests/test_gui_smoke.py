import tkinter as tk
from tkinter import ttk

import pytest

from mckeybinder.apply import list_backups
from mckeybinder.demo import make_demo_env
from mckeybinder.gui.widgets import Expander
from mckeybinder.gui.window import App, _summary
from mckeybinder.keys import display_name
from mckeybinder.options import UNBOUND, Binding
from mckeybinder.profile import load_profile


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    r.withdraw()
    yield r
    r.destroy()


def test_demo_walkthrough(root, tmp_path):
    env = make_demo_env(tmp_path)
    app = App(root, env.roots, env.profile_path, demo=True, lister=lambda: [])  # nothing "running"
    by_name = {i.name: i for i in app.instances}

    # first run: baseline import from FTB One
    assert not app.profile.baseline
    app.select_instance(by_name["FTB One"])
    app.use_as_baseline()
    assert load_profile(env.profile_path).baseline

    # a pack without options.txt just shows the hint
    app.select_instance(by_name["Fresh Pack"])

    # plan for the second pack: accept all, apply, restore
    new = by_name["New Pack"]
    app.select_instance(new)
    assert len(app.plan.review) == 3 and len(app.plan.suggested) == 2
    app.accept_all()
    app.check_status()
    before = new.options_path.read_bytes()
    app.apply()
    assert len(list_backups(new.options_path)) == 1
    assert new.options_path.read_bytes() != before
    assert load_profile(env.profile_path).remembered  # saved after apply
    app.restore()
    assert new.options_path.read_bytes() == before
    root.update()
    env.cleanup()


def test_ctrl_m_is_not_a_conflict_with_m(root, tmp_path):
    env = make_demo_env(tmp_path)
    app = App(root, env.roots, env.profile_path, demo=True, lister=lambda: [])
    app.select_instance(next(i for i in app.instances if i.name == "FTB One"))
    app.use_as_baseline()
    app.select_instance(next(i for i in app.instances if i.name == "New Pack"))
    key_id = app.plan.review[0].key_id
    plain_m = Binding("key.keyboard.m")
    app.set_custom(app.plan.review[1].key_id, plain_m)
    app.set_custom(key_id, plain_m)
    assert app.rows[key_id].warn.grid_info()  # same key, same modifier: warned
    app.set_custom(key_id, Binding("key.keyboard.m", "CONTROL"))
    assert not app.rows[key_id].warn.grid_info()  # Ctrl+M differs from M: no warning
    app.set_custom(key_id, Binding("key.keyboard.m", "SHIFT"))
    assert not app.rows[key_id].warn.grid_info()
    env.cleanup()


def _plan_app(root, tmp_path):
    env = make_demo_env(tmp_path)
    app = App(root, env.roots, env.profile_path, demo=True, lister=lambda: [])
    by = {i.name: i for i in app.instances}
    app.select_instance(by["FTB One"])
    app.use_as_baseline()
    app.select_instance(by["New Pack"])
    return env, app


def _walk(w):
    yield w
    for c in w.winfo_children():
        yield from _walk(c)


def test_cap_always_reflects_selection(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    k = app.plan.review[0].key_id
    r = app.rows[k]
    assert not r.custom_radio.winfo_manager()  # no "Your pick" until a key was chosen
    app.set_custom(k, Binding("key.keyboard.t"))
    assert r.cap.cget("text") == "T" and r.var.get() == "custom"
    assert r.custom_radio.cget("text") == "Your pick" and r.custom_radio.winfo_manager()
    app.rows[k].var.set("unbound")
    app._set_mode(r)
    assert r.cap.cget("text") == "Unbound"
    r.var.set("rec")
    app._set_mode(r)
    assert r.cap.cget("text") == display_name(r.entry.recommendation.binding)
    env.cleanup()


def test_accept_all_keeps_users_own_picks(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    k0, k1 = (e.key_id for e in app.plan.review[:2])
    app.set_custom(k0, Binding("key.keyboard.f9"))
    app.rows[k1].var.set("unbound")
    app._set_mode(app.rows[k1])
    app.accept_all()
    assert app.rows[k0].mode == "custom" and app.rows[k0].cap.cget("text") == "F9"
    assert app.rows[k1].mode == "unbound"
    assert all(app.rows[e.key_id].mode == "rec" for e in app.plan.review[2:] + app.plan.suggested)
    env.cleanup()


def test_summary_headline_and_primary_button(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    assert app.summary_lbl.cget("text") == "3 need a look"
    accent = [w for w in _walk(app.shell) if isinstance(w, ttk.Button) and str(w.cget("style")) == "Accent.TButton"]
    assert [w.cget("text") for w in accent] == ["Apply changes"]
    app.plan.review.clear()
    assert _summary(app.plan) == "All set. Nothing needs a look."
    env.cleanup()


def test_clash_shows_in_bottom_bar(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    a, b = (e.key_id for e in app.plan.review[:2])
    app.set_custom(a, Binding("key.keyboard.f9"))
    app.set_custom(b, Binding("key.keyboard.f9"))
    assert "clash" in app.status_lbl.cget("text") and "Apply will refuse" in app.status_lbl.cget("text")
    assert str(app.apply_btn.cget("state")) == "normal"
    app.set_custom(b, Binding("key.keyboard.f10"))
    assert "clash" not in app.status_lbl.cget("text")
    env.cleanup()


def test_conflicting_cap_is_amber(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    a, b = (e.key_id for e in app.plan.review[:2])
    app.set_custom(a, Binding("key.keyboard.f9"))
    app.set_custom(b, Binding("key.keyboard.f9"))
    ra = app.rows[a]
    assert ra.conflict and ra.cap.cget("bg") == app.theme.c["warn_bg"] and ra.warn.cget("text").startswith("Also used by")
    app.set_custom(b, Binding("key.keyboard.f9", "CONTROL"))
    assert not ra.conflict and ra.cap.cget("bg") == app.theme.c["bg"]
    env.cleanup()


def test_clear_key_in_chooser_leaves_unbound(root, tmp_path, monkeypatch):
    env, app = _plan_app(root, tmp_path)
    r = app.rows[app.plan.review[0].key_id]
    monkeypatch.setattr("mckeybinder.gui.window.ask_key", lambda *a: UNBOUND)
    app._choose(r)
    assert r.mode == "unbound" and r.var.get() == "unbound"
    env.cleanup()


def test_choices_survive_theme_toggle(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    k0, k1 = (e.key_id for e in app.plan.review[:2])
    app.set_custom(k0, Binding("key.keyboard.t"))
    app.rows[k1].var.set("unbound")
    app._set_mode(app.rows[k1])
    sug = app.plan.suggested[0].key_id
    app.rows[sug].on.set(True)
    app._toggle_suggestion(app.rows[sug])
    app.dark_var.set(True)
    app._toggle_dark()
    assert app.theme.name == "dark"
    assert app.rows[k0].mode == "custom" and app.rows[k0].cap.cget("text") == "T"
    assert app.rows[k1].mode == "unbound" and app.rows[k1].var.get() == "unbound"
    assert app.rows[sug].mode == "rec" and app.rows[sug].on.get()
    env.cleanup()


def test_selected_instance_is_highlighted(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    sel = app.tree.selection()
    assert sel and app._ids[sel[0]].name == "New Pack"
    env.cleanup()


def test_welcome_offers_vanilla_baseline(root, tmp_path):
    env = make_demo_env(tmp_path)
    app = App(root, env.roots, env.profile_path, demo=True, lister=lambda: [])
    assert any(isinstance(w, ttk.Button) and w.cget("text") == "Use Vanilla as my baseline" for w in _walk(app.content))
    app.use_vanilla_as_baseline()
    assert app.profile.baseline
    env.cleanup()


def test_tab_order_accept_rows_apply(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    order = [w for w in _walk(app.shell) if isinstance(w, (ttk.Button, ttk.Radiobutton, ttk.Checkbutton))]
    text = lambda w: w.cget("text")  # noqa: E731
    pos = {text(w): i for i, w in reversed(list(enumerate(order)))}
    assert pos["Accept all recommended"] < pos["Use recommended"] < pos["Apply changes"]
    env.cleanup()


def test_expanders_open_close_and_count(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    exps = [w for w in _walk(app.content) if isinstance(w, Expander)]
    assert len(exps) == bool(app.plan.applied) + bool(app.plan.kept) >= 1
    assert f"({len(app.plan.applied)})" in exps[0].btn.cget("text")
    assert not app.plan.kept or f"({len(app.plan.kept)})" in exps[1].btn.cget("text")
    for e in exps:
        e.toggle()
        assert e._body.winfo_manager() and e.btn.cget("text").startswith("▾")
        e.toggle()
        assert not e._body.winfo_manager() and e.btn.cget("text").startswith("▸")
    env.cleanup()


def test_my_keybinds_groups_and_buttons(root, tmp_path):
    env, app = _plan_app(root, tmp_path)
    app.show_mine()
    root.update()
    tv = app.mine_tv
    groups = tv.get_children()
    assert tv.item(groups[0], "text").startswith("Movement")
    assert [g for g in groups if tv.item(g, "open")] == ["g:Movement"]
    assert str(app.mine_change.cget("state")) == "disabled" and str(app.mine_clear.cget("state")) == "disabled"
    assert tv.item(tv.get_children(groups[0])[0], "text") and not tv.item(groups[0], "text").startswith("Minecraft")
    tv.selection_set(groups[0])
    root.update()
    assert str(app.mine_change.cget("state")) == "disabled"  # a group is not a keybind
    tv.selection_set(tv.get_children(groups[0])[0])
    root.update()
    assert str(app.mine_change.cget("state")) == "normal"
    app.mine_find.set("zzzz-nothing")
    assert not tv.get_children()
    env.cleanup()
