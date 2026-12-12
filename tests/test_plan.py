import json
from collections import Counter

from mckeybinder.options import UNBOUND, Binding, OptionsFile, find_conflicts
from mckeybinder.plan import compute_plan, is_vanilla_key
from mckeybinder.profile import Profile
from mckeybinder.recommend import CONVENTIONS_PATH, load_conventions, match_rule, movement_keys

from conftest import FIXTURE

K = lambda s: Binding.from_short(s)  # noqa: E731

# A realistic non-default user: ESDF movement plus a few habits.
ESDF = {
    "key.forward": "e", "key.left": "s", "key.back": "d", "key.right": "f", "key.jump": "space",
    "key.sprint": "left.control", "key.drop": "q", "key.inventory": "tab", "key.chat": "t",
    "key.playerlist": "grave.accent", "key.swapOffhand": "x", "key.command": "slash",
    "keybind.sophisticatedbackpacks.open_backpack": "b", "key.jei.showRecipe": "r", "key.jei.showUses": "u",
    "key.ftbchunks.map": "m", "key.curios.open.desc": "g", "key.ftbultimine": "z",
}


def esdf_profile() -> Profile:
    return Profile(baseline={k: K(v) for k, v in ESDF.items()})


def test_groups_on_ftb_one_fixture():
    binds = OptionsFile.load(FIXTURE).binds()
    plan = compute_plan(binds, esdf_profile())
    assert {e.key_id for e in plan.applied} <= set(ESDF)
    assert all(e.source == "baseline" and e.target != e.current for e in plan.applied)
    assert plan.review and plan.kept
    # unbound-by-default keys must not flood review
    assert all(not e.current.is_unbound for e in plan.review)
    assert len(plan.review) < 60
    assert all(e.target == UNBOUND and e.recommendation for e in plan.review)
    assert all(e.target == e.current for e in plan.kept)
    # every key is accounted for exactly once
    listed = len(plan.applied) + len(plan.review) + len(plan.kept) + len(plan.suggested)
    assert listed + plan.unchanged_count == len(binds)


def test_accept_all_yields_no_conflicts_on_fixture():
    binds = OptionsFile.load(FIXTURE).binds()
    plan = compute_plan(binds, esdf_profile())
    baseline_before = find_conflicts(binds)
    final = plan.final_binds()
    touched = {e.key_id for e in (*plan.applied, *plan.review, *plan.suggested)}
    new_bindings = {final[k] for k in touched if not final[k].is_unbound}
    for b, ids in find_conflicts(final).items():
        # only pre-existing conflicts among untouched default keys may remain
        assert b not in new_bindings, (b, ids)
    assert any(find_conflicts(final))  # fixture has intrinsic default clashes we deliberately leave
    assert len(find_conflicts(final)) < len(baseline_before)
    assert all(e.recommendation.binding is not None for e in plan.review)


def test_every_review_entry_was_actually_clashing():
    binds = OptionsFile.load(FIXTURE).binds()
    plan = compute_plan(binds, esdf_profile())
    applied_bindings = {e.target for e in plan.applied} | {binds[k] for k in ESDF if k in binds and binds[k] == K(ESDF[k])}
    assert all(e.current in applied_bindings for e in plan.review)


def test_clash_unbinds_and_recommends_convention_keys():
    binds = {
        "key.chat": K("k"), "key.drop": K("l"),
        "keybind.sophisticatedbackpacks.open_backpack": K("k"),  # clashes with baseline chat=k
        "key.ftbchunks.map": K("l"),  # clashes with baseline drop=l
        "key.mod.other": K("n"),  # no clash -> kept
    }
    prof = Profile(baseline={"key.chat": K("k"), "key.drop": K("l")})
    plan = compute_plan(binds, prof)
    assert [e.key_id for e in plan.review] == ["keybind.sophisticatedbackpacks.open_backpack", "key.ftbchunks.map"]
    bp, mp = plan.review
    assert bp.recommendation.binding == K("b") and bp.recommendation.reason == "Convention: backpacks usually on B"
    assert mp.recommendation.binding == K("m") and mp.recommendation.source == "convention"
    assert [e.key_id for e in plan.kept] == ["key.mod.other"]
    assert plan.applied == []
    final = plan.final_binds()
    assert final["keybind.sophisticatedbackpacks.open_backpack"] == K("b")
    assert plan.resolve(reject=["key.ftbchunks.map"])["key.ftbchunks.map"] == UNBOUND


def test_convention_falls_to_next_preferred_when_taken():
    binds = {"key.drop": K("b"), "key.travelersbackpack.inventory": K("b"), "key.ftbchunks.map": K("b")}
    plan = compute_plan(binds, Profile(baseline={"key.drop": K("b")}))
    recs = {e.key_id: e.recommendation.binding for e in plan.review}
    assert recs["key.travelersbackpack.inventory"] != K("b") and recs["key.ftbchunks.map"] == K("m")
    assert len({r for r in recs.values()}) == 2  # no shared recommendation


def test_suggested_only_for_strong_convention_on_unbound_keys():
    binds = {
        "gui.xaero_new_waypoint": UNBOUND,  # strong convention -> suggested
        "key.tacz.fire_mode": UNBOUND,  # weak -> not suggested
        "key.some.random": UNBOUND,  # no rule -> not suggested
        "key.hotbar.1": UNBOUND,  # vanilla
    }
    plan = compute_plan(binds, Profile())
    assert [e.key_id for e in plan.suggested] == ["gui.xaero_new_waypoint"]
    s = plan.suggested[0]
    assert s.recommendation.binding == K("b") and s.target == UNBOUND == s.current
    assert plan.resolve() == {"gui.xaero_new_waypoint": K("b")}
    assert plan.resolve(reject=["gui.xaero_new_waypoint"]) == {}
    assert plan.resolve(overrides={"gui.xaero_new_waypoint": K("n")}) == {"gui.xaero_new_waypoint": K("n")}


def test_suggestion_never_reuses_a_taken_key():
    binds = {"key.drop": K("b"), "gui.xaero_new_waypoint": UNBOUND}
    plan = compute_plan(binds, Profile())
    assert plan.suggested[0].recommendation.binding == K("n")


def test_remembered_applied_and_baseline_wins_over_remembered():
    binds = {"mod.a": K("x"), "mod.b": K("y"), "mod.c": K("z"), "key.vanilla.thing": K("h")}
    prof = Profile(baseline={"mod.a": K("h")}, remembered={"mod.b": K("h"), "mod.c": K("q")})
    plan = compute_plan(binds, prof)
    by = {e.key_id: e for e in plan.applied}
    assert by["mod.a"].source == "baseline" and by["mod.a"].target == K("h")
    assert by["mod.c"].source == "remembered" and by["mod.c"].target == K("q")
    assert "mod.b" not in by  # remembered h lost to baseline h
    # vanilla key on h clashes with baseline mod.a=h -> review (vanilla flagged)
    [r] = plan.review
    assert r.key_id == "key.vanilla.thing" and r.target == UNBOUND and r.current == K("h")
    assert plan.final_binds()["mod.a"] == K("h")


def test_recommender_prefers_remembered_choice_when_free():
    from mckeybinder.recommend import Recommender
    rec = Recommender(set(), set(), {"mod.a": K("j")}, {}, load_conventions())
    r = rec.preferred("mod.a")
    assert (r.binding, r.source) == (K("j"), "remembered") and "Remembered" in r.reason
    assert rec.preferred("mod.a") is None  # now reserved: never hands out the same key twice


def test_unseen_nonclashing_defaults_stay_and_vanilla_ids():
    binds = {"key.attack": K("mouse.left"), "mod.x": K("p")}
    plan = compute_plan(binds, Profile())
    assert plan.applied == plan.review == plan.suggested == []
    assert [e.key_id for e in plan.kept] == ["mod.x"]
    assert plan.resolve() == {}
    assert is_vanilla_key("key.hotbar.3") and is_vanilla_key("key.attack") and not is_vanilla_key("key.jei.bookmark")


def test_plan_is_deterministic():
    binds = OptionsFile.load(FIXTURE).binds()
    a, b = compute_plan(binds, esdf_profile()), compute_plan(binds, esdf_profile())
    assert a == b


def test_nearest_key_uses_user_movement_not_wasd():
    binds = {"key.drop": K("p"), "mod.x": K("p")}
    prof = Profile(baseline={"key.drop": K("p"), "key.forward": K("i"), "key.left": K("j"), "key.back": K("k"), "key.right": K("l")})
    binds.update({"key.forward": K("w"), "key.left": K("a"), "key.back": K("s"), "key.right": K("d")})
    plan = compute_plan(binds, prof)
    [e] = plan.review
    assert e.recommendation.source == "nearest"
    assert e.recommendation.binding.key in {"key.keyboard.u", "key.keyboard.o", "key.keyboard.m", "key.keyboard.comma",
                                           "key.keyboard.semicolon", "key.keyboard.8", "key.keyboard.9"}
    assert movement_keys({}) == ["key.keyboard.w", "key.keyboard.a", "key.keyboard.s", "key.keyboard.d"]


def test_recommendations_skip_unsafe_keys_and_run_out_gracefully():
    # Occupy every plain grid key: nothing plain left, falls to keypad/combos but never escape/F-keys.
    from mckeybinder.recommend import GRID, UNSAFE_KEYS
    binds = {f"fill.{k}": Binding(k) for k in GRID}
    binds["mod.clash"] = K("a")
    plan = compute_plan(binds, Profile(baseline={"fill.key.keyboard.a": K("a")}))
    [e] = plan.review
    assert e.recommendation.binding is not None and e.recommendation.binding.key not in UNSAFE_KEYS
    assert e.recommendation.binding not in set(binds.values())


def test_conventions_file_is_valid_and_matches_real_ids():
    data = json.loads(CONVENTIONS_PATH.read_text(encoding="utf-8"))
    rules = load_conventions()
    assert len(rules) == len(data["rules"]) >= 40
    assert len({r.id for r in rules}) == len(rules)
    for r in rules:
        assert r.strength in {"strong", "weak"} and r.source and r.label and r.patterns
    cases = {
        "keybind.sophisticatedbackpacks.open_backpack": "b", "key.travelersbackpack.inventory": "b",
        "key.occultism.backpack": "b", "key.ftbchunks.map": "m", "gui.xaero_open_map": "m",
        "key.journeymap.map_toggle_alt": "m", "key.jei.showRecipe": "r", "key.jei.showUses": "u",
        "key.jei.bookmark": "a", "zoomify.key.zoom": "c", "key.camerautils.zoom": "c",
        "key.curios.open.desc": "g", "key.ftbultimine": "grave.accent", "key.veinmining.activate.desc": "grave.accent",
        "key.scguns.reload": "r", "keybind.ironjetpacks.engine": "v", "keybind.ironjetpacks.hover": "h",
        "key.voice_chat": "v", "key.voice_chat_group": "g", "key.disable_voice_chat": "n",
        "keybind.name.EMOTE_WHEEL": "b", "key.ae2.wireless_terminal": "g+CONTROL",
        "key.mekanism.head_mode": "keypad.8", "gui.xaero_new_waypoint": "b", "gui.xaero_waypoints_key": "u",
        "key.toolbelt.open": "r", "key.refinedstorage.open_wireless_grid": "g+CONTROL",
        "keybind.sophisticatedcore.sort": "mouse.middle", "key.ping-wheel.mark-location": "mouse.5",
        "key.xaero_zoom_in": "i", "key.xaero_zoom_out": "o", "key.journeymap.zoom_in": "equal",
        "key.tacz.reload": "r",
    }
    for key_id, short in cases.items():
        rule = match_rule(key_id, rules)
        assert rule and rule.preferred[0] == K(short), (key_id, rule and rule.id)
    for not_a_convention in ("mod.chiselsandbits.keys.key.zoom", "iris.keybind.reload", "key.debug.reloadChunk",
                             "key.shipping.location", "key.somemod.reload", "key.somemod.config_reload",
                             "keybind.sophisticatedbackpacks.toggle_upgrade_1_x_unrelated_jei"):
        r = match_rule(not_a_convention, rules)
        assert r is None or r.id not in {"zoom", "gun-reload", "ping"}, not_a_convention
    assert {r.id: r.strength for r in rules}["zoom"] == "weak"


def test_convention_coverage_of_requested_topics():
    ids = " ".join(r.id for r in load_conventions())
    for topic in ("backpack", "map", "recipe-viewer", "zoom", "accessories", "ftb-quests", "ultimine", "inventory-sort",
                  "tool-belt", "gun-reload", "jetpack", "mekanism", "create", "wireless", "emote", "voice", "toms-storage"):
        assert topic in ids, topic
    assert Counter(r.strength for r in load_conventions())["strong"] >= 10


def test_duplicate_baseline_binds_apply_first_and_review_the_rest():
    binds = {"mod.x": K("p"), "mod.y": K("p"), "mod.z": K("t")}
    prof = Profile(baseline={"mod.x": K("q"), "mod.y": K("q")})  # the user's own binds use Q twice
    plan = compute_plan(binds, prof)
    assert [e.key_id for e in plan.applied] == ["mod.x"] and plan.applied[0].target == K("q")
    [e] = plan.review
    assert e.key_id == "mod.y" and e.recommendation and e.recommendation.reason.startswith("Your keybinds use Q twice")
    assert e.recommendation.binding not in (None, K("q"))
    final = plan.final_binds()
    assert not find_conflicts({k: v for k, v in final.items() if k.startswith("mod.")})
    assert plan.final_binds()["mod.y"] == e.recommendation.binding  # applied deterministically
    assert compute_plan(binds, prof).review[0].recommendation == e.recommendation
