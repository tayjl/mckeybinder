"""Pure plan computation: instance binds + profile -> Plan. No I/O."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

from .options import UNBOUND, Binding
from .profile import Profile
from .recommend import Recommendation, Recommender, Rule, load_conventions

_VANILLA_NAMES = {
    "attack", "use", "forward", "left", "back", "right", "jump", "sneak", "sprint", "drop", "inventory", "chat",
    "playerlist", "pickItem", "command", "socialInteractions", "screenshot", "togglePerspective", "smoothCamera",
    "fullscreen", "spectatorOutlines", "swapOffhand", "saveToolbarActivator", "loadToolbarActivator",
    "advancements", "spectatorHotbar",
}


def is_vanilla_key(key_id: str) -> bool:
    return key_id.startswith("key.") and (key_id[4:] in _VANILLA_NAMES or key_id.startswith("key.hotbar."))


@dataclass
class PlanEntry:
    key_id: str
    current: Binding  # what options.txt has now
    target: Binding  # what the plan sets by default (applied: new bind; review: UNBOUND; else == current)
    group: str  # "applied" | "review" | "suggested" | "kept"
    source: str | None = None  # applied only: "baseline" | "remembered"
    recommendation: Recommendation | None = None  # review / suggested
    is_vanilla: bool = False


@dataclass
class Plan:
    applied: list[PlanEntry] = field(default_factory=list)
    review: list[PlanEntry] = field(default_factory=list)
    suggested: list[PlanEntry] = field(default_factory=list)
    kept: list[PlanEntry] = field(default_factory=list)
    unchanged_count: int = 0  # vanilla / unbound / already-correct keys left alone (not listed)
    current: dict[str, Binding] = field(default_factory=dict)

    def resolve(self, overrides: Mapping[str, Binding] | None = None,
                reject: Iterable[str] = ()) -> dict[str, Binding]:
        """Changes to write: key id -> new Binding.

        Default = accept every recommendation. ``reject``: ids whose recommendation is declined
        (review key stays unbound, suggested key is left alone). ``overrides``: manual binding per id
        (review/suggested only; applied entries are fixed by the profile).
        """
        overrides, reject = dict(overrides or {}), set(reject)
        out = {e.key_id: e.target for e in self.applied}
        for e in self.review:
            out[e.key_id] = overrides.get(e.key_id) or (
                UNBOUND if e.key_id in reject or not (r := e.recommendation) or r.binding is None else r.binding)
        for e in self.suggested:
            if e.key_id in overrides:
                out[e.key_id] = overrides[e.key_id]
            elif e.key_id not in reject and e.recommendation and e.recommendation.binding:
                out[e.key_id] = e.recommendation.binding
        return out

    def final_binds(self, overrides: Mapping[str, Binding] | None = None,
                    reject: Iterable[str] = ()) -> dict[str, Binding]:
        """Full key id -> Binding map after ``resolve`` (for conflict checks in the GUI)."""
        return {**self.current, **self.resolve(overrides, reject)}


def compute_plan(instance_binds: Mapping[str, Binding], profile: Profile,
                 conventions: tuple[Rule, ...] | None = None,
                 defaults: Mapping[str, Binding] | None = None) -> Plan:
    """Group every key of an instance and recommend keys for the ones that clash.

    Priority: baseline > remembered > the pack's own defaults. ``defaults`` (optional) are the mods'
    original binds when known (e.g. configureddefaults/options.txt); else the current bind is used.
    """
    rules = load_conventions() if conventions is None else conventions
    defaults = defaults or {}
    plan = Plan(current=dict(instance_binds))

    targets: dict[str, tuple[Binding, str]] = {}
    claimed: set[Binding] = set()
    twice: dict[str, Binding] = {}  # baseline keys whose bind an earlier (file order) baseline key already took
    for k in instance_binds:
        b = profile.baseline.get(k)
        if b is None:
            continue
        if not b.is_unbound and b in claimed:
            twice[k] = b
            continue
        targets[k] = (b, "baseline")
        if not b.is_unbound:
            claimed.add(b)
    for k in instance_binds:  # remembered loses to baseline and to earlier remembered claims
        b = profile.remembered.get(k)
        if k not in targets and b is not None and not b.is_unbound and b not in claimed:
            targets[k] = (b, "remembered")
            claimed.add(b)

    used = set(claimed)
    review_ids: list[str] = []
    unbound_ids: list[str] = []
    for k, cur in instance_binds.items():
        vanilla = is_vanilla_key(k)
        if k in targets:
            new, src = targets[k]
            if new != cur:
                plan.applied.append(PlanEntry(k, cur, new, "applied", src, None, vanilla))
            else:
                plan.unchanged_count += 1
        elif k in twice:
            review_ids.append(k)
        elif cur.is_unbound:
            if not vanilla:
                unbound_ids.append(k)
            plan.unchanged_count += 1
        elif cur in claimed:
            review_ids.append(k)
        else:
            used.add(cur)
            if vanilla:
                plan.unchanged_count += 1
            else:
                plan.kept.append(PlanEntry(k, cur, cur, "kept"))

    habit = {b for b in (*profile.baseline.values(), *profile.remembered.values()) if not b.is_unbound} - used
    rec = Recommender(used, habit, profile.remembered, profile.baseline, rules)
    # Conventions claim their keys first (review, then suggestions); only then do the generic fallbacks
    # pick "nearest free" keys, so they can't steal a key some other mod's convention wants.
    first = {k: rec.preferred(k) for k in review_ids}
    for k in unbound_ids:
        if (r := rec.convention(k, strong_only=True)) is not None:
            plan.suggested.append(PlanEntry(k, instance_binds[k], instance_binds[k], "suggested", None, r))
            plan.unchanged_count -= 1
    for k in review_ids:
        cur = instance_binds[k]
        r = first[k] or rec.fallback(defaults.get(k, cur))
        if k in twice:
            r = replace(r, reason=f"Your keybinds use {twice[k].short()} twice. {r.reason}")
        plan.review.append(PlanEntry(k, cur, UNBOUND, "review", None, r, is_vanilla_key(k)))
    return plan
