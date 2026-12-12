"""The main window: instance list on the left, one calm view on the right."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox, ttk

from ..apply import apply_plan, minecraft_status, restore_latest_backup
from ..discovery import Instance, Roots, discover
from ..keys import (CATEGORY_ORDER, GROUP_ORDER, LAUNCHER_NAMES, categorise, clashes_with, display_name,
                    short_name)
from ..options import Binding, OptionsFile
from ..plan import Plan, PlanEntry, compute_plan, is_vanilla_key
from ..recommend import Recommendation
from ..profile import (Profile, ProfileError, clear_baseline, import_baseline, load_profile, save_profile,
                       set_baseline)
from .capture import ask_key
from .widgets import Expander, KeyCap, ScrollFrame, Theme

WRAP = 560
_REASONS = {"remembered": "You chose this in another pack", "convention": "Where most players put this",
            "default": "The mod's own default", "nearest": "Closest free key to your movement keys"}


def _summary(plan) -> str:
    n = len(plan.review)
    return f"{n} need a look" if n else "All set. Nothing needs a look."


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _reason(rec: Recommendation | None) -> str:
    """One short phrase; the key itself is already on the cap."""
    if rec is None:
        return ""
    if rec.reason.startswith("Your keybinds use"):
        return "Your own keybinds share this key"
    return _REASONS.get(rec.source, rec.reason)


def _others(ids: list[str]) -> str:
    return ", ".join([short_name(o, is_vanilla_key(o)) for o in ids[:3]] + (["…"] if len(ids) > 3 else []))


class Row:
    """UI state for one review/suggestion row. ``mode``: review rec|custom|unbound, suggestion off|rec|custom."""

    def __init__(self, entry: PlanEntry, suggested: bool):
        self.entry, self.suggested = entry, suggested
        self.mode = "off" if suggested else "rec"
        self.custom: Binding | None = None
        self.conflict = False
        self.var: tk.StringVar
        self.on: tk.BooleanVar
        self.use: ttk.Checkbutton  # suggestion toggle
        self.custom_radio: ttk.Radiobutton  # "Your pick: T", shown once a key was chosen
        self.unbound_radio: ttk.Radiobutton
        self.cap: KeyCap
        self.warn: ttk.Label

    def effective(self) -> Binding | None:
        rec = self.entry.recommendation.binding if self.entry.recommendation else None
        if self.mode == "custom":
            return self.custom
        if self.mode == "rec":
            return rec
        return None


class App:
    def __init__(self, root: tk.Tk, roots: Roots | None = None, profile_path: Path | None = None, *,
                 demo: bool = False, lister: Callable[[], list[str]] | None = None, dark: bool = False):
        self.root, self.roots, self.profile_path, self.demo = root, roots, profile_path, demo
        self._lister = {"lister": lister} if lister else {}
        try:
            self.profile: Profile = load_profile(profile_path)
        except ProfileError as e:  # the bad file is already renamed aside, so continuing empty loses nothing
            messagebox.showwarning("Profile problem", f"{e}\n\nStarting with an empty profile.", parent=root)
            self.profile = Profile()
        self.theme = Theme(root, "dark" if dark else "light")
        self.instances: list[Instance] = []
        self.current: Instance | None = None
        self.plan: Plan | None = None
        self.rows: dict[str, Row] = {}
        self.last_backup: Path | None = None
        self._ids: dict[str, Instance] = {}
        self.filter_var = tk.StringVar()
        self.dark_var = tk.BooleanVar(value=dark)
        root.title("mckeybinder — DEMO" if demo else "mckeybinder")
        root.geometry("1060x720")
        root.minsize(840, 540)
        self.shell: ttk.Frame | None = None
        self._in_mine = False
        for cls in ("TButton", "TRadiobutton", "TCheckbutton"):  # Enter activates, like Space
            root.bind_class(cls, "<Return>", lambda e: e.widget.invoke())
        self._build()
        self.reload()

    # ---- shell -------------------------------------------------------------------------------

    def _build(self) -> None:
        if self.shell:
            self.shell.destroy()
        t = self.theme
        self.shell = ttk.Frame(self.root)
        self.shell.pack(fill="both", expand=True)
        self.shell.columnconfigure(1, weight=1)
        self.shell.rowconfigure(0, weight=1)

        left = ttk.Frame(self.shell, padding=(16, 16, 8, 16))
        left.grid(row=0, column=0, sticky="ns")
        ttk.Label(left, text="Your packs", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(left, text="Filter").pack(anchor="w", pady=(10, 2))
        ttk.Entry(left, textvariable=self.filter_var, width=30).pack(fill="x")
        self.filter_var.trace_add("write", lambda *_: self._fill_tree())
        box = ttk.Frame(left)
        box.pack(fill="both", expand=True, pady=10)
        self.tree = ttk.Treeview(box, show="tree", selectmode="browse", height=14)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.column("#0", width=250)
        self.tree.tag_configure("dim", foreground=t.c["dim"])
        self.tree.tag_configure("group", font=t.font(10, True))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Button(row, text="My keybinds", command=self.show_mine).pack(side="left")
        ttk.Button(row, text="Refresh", style="Link.TButton", command=self.reload).pack(side="right")
        ttk.Checkbutton(left, text="Dark mode", style="Panel.TCheckbutton", variable=self.dark_var,
                        command=self._toggle_dark).pack(anchor="w", pady=(10, 0))

        right = ttk.Frame(self.shell, padding=(8, 16, 20, 16))
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self.head = ttk.Frame(right)
        self.head.grid(row=0, column=0, sticky="ew")
        self.head.columnconfigure(0, weight=1)
        self.content = ttk.Frame(right)
        self.content.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.bar = ttk.Frame(right)
        self.bar.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self.bar.columnconfigure(0, weight=1)

    def _toggle_dark(self) -> None:
        snap, mine = self._snapshot(), self._in_mine
        self.theme.apply("dark" if self.dark_var.get() else "light")
        self._build()
        self._fill_tree()
        if mine:
            self.show_mine()
        else:
            self._show_current()
            self._restore(snap)  # unsaved row choices survive the rebuild

    def _snapshot(self) -> dict[str, tuple[str, Binding | None]]:
        return {k: (r.mode, r.custom) for k, r in self.rows.items()}

    def _restore(self, snap: dict[str, tuple[str, Binding | None]]) -> None:
        for k, (mode, custom) in snap.items():
            r = self.rows.get(k)
            if r is None:
                continue
            r.mode, r.custom = mode, custom
            if r.suggested:
                r.on.set(mode != "off")
            else:
                r.var.set(mode)
            self._paint(r)
        self.refresh_conflicts()

    def _clear(self) -> None:
        for f in (self.head, self.content, self.bar):
            for w in f.winfo_children():
                w.destroy()
        self.bar.grid_remove()
        self.rows = {}
        self._in_mine = False

    def _title(self, text: str, sub: str = "") -> None:
        ttk.Label(self.head, text=text, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        if self.demo:
            ttk.Label(self.head, text="DEMO", style="Demo.TLabel").grid(row=0, column=1, sticky="e")
        if sub:
            ttk.Label(self.head, text=sub, style="Muted.TLabel").grid(row=1, column=0, sticky="w")

    def _message(self, big: str, small: str = "", button: tuple[str, Callable] | None = None,
                 second: tuple[str, Callable] | None = None) -> None:
        f = ttk.Frame(self.content)
        f.place(relx=0.5, rely=0.4, anchor="center")  # a calm centred block, not a corner
        ttk.Label(f, text=big, style="Heading.TLabel", wraplength=WRAP, justify="center").pack()
        if small:
            ttk.Label(f, text=small, style="Muted.TLabel", wraplength=WRAP, justify="center").pack(pady=(6, 0))
        if button:
            b = ttk.Button(f, text=button[0], style="Accent.TButton", command=button[1])
            b.pack(pady=(18, 0))
            b.focus_set()
        if second:
            ttk.Button(f, text=second[0], command=second[1]).pack(pady=(10, 0))

    # ---- instance list -----------------------------------------------------------------------

    def reload(self) -> None:
        self.instances = discover(self.roots)
        self._fill_tree()

    def _fill_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._ids = {}
        q = self.filter_var.get().strip().lower()
        for launcher in GROUP_ORDER:
            mine = [i for i in self.instances if i.launcher == launcher and q in i.name.lower()]
            if not mine:
                continue
            g = self.tree.insert("", "end", text=LAUNCHER_NAMES[launcher], open=True, tags=("group",))
            for inst in mine:
                dim = inst.options_path is None
                iid = self.tree.insert(g, "end", text=inst.name + (" · not launched yet" if dim else ""),
                                       tags=("dim",) if dim else ())
                self._ids[iid] = inst
        self._sync_tree()
        if not self.current:
            self._show_current()

    def _sync_tree(self) -> None:
        """Highlight the current instance in the list (also when it was chosen from code)."""
        for iid, inst in self._ids.items():
            if self.current and inst.path == self.current.path:
                self.tree.selection_set(iid)
                self.tree.see(iid)
                return

    def _on_select(self, _e=None) -> None:
        sel = self.tree.selection()
        if sel and sel[0] in self._ids and self._ids[sel[0]] is not self.current:
            self.select_instance(self._ids[sel[0]])

    def select_instance(self, inst: Instance) -> None:
        self.current = inst
        self._sync_tree()
        self._show_current()

    # ---- views -------------------------------------------------------------------------------

    def _show_current(self) -> None:
        self._clear()
        inst = self.current
        if inst is None:
            if self.profile.baseline:
                self._title("Pick a pack")
                self._message("Choose a pack on the left to tidy its keybinds.")
            else:
                self._title("Welcome")
                van = next((i for i in self.instances if i.launcher == "vanilla" and i.options_path), None)
                self._message("Pick the pack whose keybinds feel right",
                              "Choose it from the list on the left. Its keys become your keybinds for every other pack.",
                              second=("Use Vanilla as my baseline", self.use_vanilla_as_baseline) if van else None)
            return
        sub = " · ".join(x for x in (LAUNCHER_NAMES[inst.launcher], inst.mc_version, inst.loader) if x)
        self._title(inst.name, sub)
        if inst.options_path is None:
            self._message("Launch this pack once, then quit",
                          "Minecraft writes its keybinds the first time the pack runs. Then press Refresh.")
            return
        try:
            binds = OptionsFile.load(inst.options_path).binds()
        except OSError as e:
            self._message("Couldn't read this pack's options.txt", str(e))
            return
        if not self.profile.baseline:
            n = sum(1 for b in binds.values() if not b.is_unbound)
            self._message("Pick the pack whose keybinds feel right",
                          f"{inst.name} has {n} keys set. Use them as your keybinds for every other pack?",
                          (f"Use {inst.name}'s keybinds", self.use_as_baseline))
            return
        self.plan = compute_plan(binds, self.profile)
        self._show_plan()

    def use_vanilla_as_baseline(self) -> None:
        self.current = next(i for i in self.instances if i.launcher == "vanilla" and i.options_path)
        self.use_as_baseline()

    def use_as_baseline(self) -> None:
        assert self.current and self.current.options_path
        n = import_baseline(self.profile, self.current.options_path)
        save_profile(self.profile, self.profile_path)
        self.current = None
        self.tree.selection_remove(*self.tree.selection())
        self._clear()
        self._title("Saved")
        self._message(f"Your keybinds are saved ({n} keys).",
                      "Now choose another pack on the left, and it will be set up to match.")

    # ---- plan view ---------------------------------------------------------------------------

    def _show_plan(self) -> None:
        plan, t = self.plan, self.theme
        assert plan and self.current
        self.summary_lbl = ttk.Label(self.head, text=_summary(plan), style="Summary.TLabel")
        self.summary_lbl.grid(row=2, column=0, sticky="w", pady=(10, 0))
        if plan.review or plan.suggested:
            accept = ttk.Frame(self.head)
            accept.grid(row=3, column=0, sticky="w", pady=(12, 0))
            ttk.Button(accept, text="Accept all recommended", command=self.accept_all).pack(side="left")
            ttk.Label(accept, text="Sets every card to its recommendation. Your picks are kept.",
                      style="Muted.TLabel").pack(side="left", padx=(12, 0))

        sf = ScrollFrame(self.content, t)
        sf.pack(fill="both", expand=True)
        body = sf.inner
        if plan.review:
            ttk.Label(body, text="Need a look", style="Heading.TLabel").pack(anchor="w", pady=(4, 6))
            for e in plan.review:
                self._row(body, e, suggested=False)
        if plan.suggested:
            ttk.Label(body, text=f"Suggestions ({len(plan.suggested)})", style="Heading.TLabel").pack(anchor="w", pady=(16, 0))
            ttk.Label(body, text="Optional. Nothing here changes unless you tick it.",
                      style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
            for e in plan.suggested:
                self._row(body, e, suggested=True)
        if plan.applied:
            Expander(body, f"Applied from your keybinds ({len(plan.applied)})",
                     lambda p: self._table(p, plan.applied, changed=True)).pack(fill="x", pady=(16, 0))
        if plan.kept:
            Expander(body, f"Kept as the pack set them ({len(plan.kept)})",
                     lambda p: self._table(p, plan.kept, changed=False)).pack(fill="x", pady=(4, 0))

        self.bar.grid()
        self._mc_text = ""
        self.status_lbl = ttk.Label(self.bar, text="", style="Muted.TLabel")
        self.status_lbl.grid(row=0, column=0, sticky="w")
        self.recheck_btn = ttk.Button(self.bar, text="Check again", style="Link.TButton", command=self.check_status)
        self.apply_btn = ttk.Button(self.bar, text="Apply changes", style="Accent.TButton", command=self.apply)
        self.apply_btn.grid(row=0, column=2, sticky="e")
        self.refresh_conflicts()
        self.root.after(50, self.check_status)

    def _table(self, parent, entries: list[PlanEntry], changed: bool) -> ttk.Frame:
        f = ttk.Frame(parent)
        tv = ttk.Treeview(f, columns=("name", "key"), show="headings", height=min(len(entries), 8),
                          selectmode="browse")
        tv.heading("name", text="Action", anchor="w")
        tv.heading("key", text="Key", anchor="w")
        tv.column("name", width=300)
        tv.column("key", width=240)
        for e in entries:
            key = f"{display_name(e.current)}  →  {display_name(e.target)}" if changed else display_name(e.current)
            tv.insert("", "end", values=(short_name(e.key_id, e.is_vanilla), key))
        sb = ttk.Scrollbar(f, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="x", expand=True)
        return f

    def _row(self, parent, e: PlanEntry, suggested: bool) -> None:
        t, r = self.theme, Row(e, suggested)
        self.rows[e.key_id] = r
        card = tk.Frame(parent, bg=t.c["surface"], highlightthickness=1, highlightbackground=t.c["border"])
        card.pack(fill="x", pady=5)
        inner = ttk.Frame(card, style="Surface.TFrame", padding=12)
        inner.pack(fill="x")
        inner.columnconfigure(0, weight=1)
        ttk.Label(inner, text=short_name(e.key_id, e.is_vanilla), style="Name.TLabel").grid(row=0, column=0, sticky="w")
        rec = e.recommendation
        r.cap = KeyCap(inner, t)
        r.cap.grid(row=0, column=1, rowspan=2, sticky="ne", padx=(12, 0))
        ttk.Label(inner, text=_reason(rec), style="SurfaceMuted.TLabel",
                  wraplength=WRAP).grid(row=1, column=0, sticky="w")
        acts = ttk.Frame(inner, style="Surface.TFrame")
        acts.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        acts.columnconfigure(1, minsize=110)  # fixed columns: "Choose key…" lines up on every card
        if suggested:
            r.on = tk.BooleanVar(value=False)
            r.use = ttk.Checkbutton(acts, text="Use suggestion", variable=r.on,
                                    command=lambda: self._toggle_suggestion(r))
            r.use.configure(width=18)
            r.use.grid(row=0, column=0, sticky="w")
        else:
            r.var = tk.StringVar(value="rec")
            has_rec = bool(rec and rec.binding)
            ttk.Radiobutton(acts, text="Use recommended" if has_rec else "No free key found", value="rec", width=18,
                            variable=r.var, command=lambda: self._set_mode(r)).grid(row=0, column=0, sticky="w")
            r.custom_radio = ttk.Radiobutton(acts, text="Your pick", value="custom", variable=r.var,
                                             command=lambda: self._set_mode(r))
            r.unbound_radio = ttk.Radiobutton(acts, text="Leave unbound", value="unbound", variable=r.var,
                                              command=lambda: self._set_mode(r))
            r.unbound_radio.grid(row=0, column=2, sticky="w")
        ttk.Button(acts, text="Choose key…", command=lambda: self._choose(r)).grid(
            row=0, column=1 if suggested else 3, sticky="w", padx=(12, 0))
        r.warn = ttk.Label(inner, text="", style="Warn.TLabel", wraplength=WRAP)
        r.warn.grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))
        r.warn.grid_remove()
        self._paint(r)

    def _paint(self, r: Row) -> None:
        """The cap always shows what the current selection would write."""
        if r.suggested:
            r.use.configure(text="Your pick" if r.custom else "Use suggestion")
        elif r.custom and not r.custom_radio.winfo_manager():
            r.custom_radio.grid(row=0, column=1, sticky="w")
        if r.suggested and r.mode == "off":
            rec = r.entry.recommendation
            r.cap.set(display_name(rec.binding if rec else None), unbound=True)  # muted = not applied
        else:
            b = r.effective()
            r.cap.set(display_name(b), unbound=b is None or b.is_unbound, warn=r.conflict)

    def _set_mode(self, r: Row) -> None:
        r.mode = r.var.get()
        self._paint(r)
        self.refresh_conflicts()

    def _toggle_suggestion(self, r: Row) -> None:
        r.mode = ("custom" if r.custom else "rec") if r.on.get() else "off"
        self._paint(r)
        self.refresh_conflicts()

    def _choose(self, r: Row) -> None:
        b = ask_key(self.root, self.theme, short_name(r.entry.key_id, r.entry.is_vanilla), r.custom)
        if b is None:
            return
        if b.is_unbound:  # "Clear key"
            r.mode = "off" if r.suggested else "unbound"
            if r.suggested:
                r.on.set(False)
            else:
                r.var.set("unbound")
            self._paint(r)
            self.refresh_conflicts()
            return
        self.set_custom(r.entry.key_id, b)

    def set_custom(self, key_id: str, b: Binding) -> None:
        r = self.rows[key_id]
        r.custom, r.mode = b, "custom"
        if r.suggested:
            r.on.set(True)
        else:
            r.var.set("custom")
        self._paint(r)
        self.refresh_conflicts()

    def accept_all(self) -> None:
        for r in self.rows.values():
            if r.mode in ("custom", "unbound"):  # the user's own choice wins
                continue
            r.mode = "rec"
            if r.suggested:
                r.on.set(True)
            else:
                r.var.set("rec")
            self._paint(r)
        self.refresh_conflicts()

    def choices(self) -> tuple[dict[str, Binding], list[str]]:
        over = {k: r.custom for k, r in self.rows.items() if r.mode == "custom" and r.custom}
        reject = [k for k, r in self.rows.items() if r.mode in ("unbound", "off")]
        return over, reject

    def refresh_conflicts(self) -> None:
        """Same key AND same modifier only (core Binding equality): Ctrl+M never clashes with M."""
        if not self.plan:
            return
        final = self.plan.final_binds(*self.choices())
        for k, r in self.rows.items():
            others = clashes_with(final, k) if r.mode in ("rec", "custom") else []
            r.conflict = bool(others)
            if others:
                r.warn.configure(text="Also used by " + _others(others) + ".")
                r.warn.grid()
            else:
                r.warn.grid_remove()
            self._paint(r)
        self._update_bar()

    def _update_bar(self) -> None:
        """Bottom bar text: a clash outranks the Minecraft status (the core refuses new clashes)."""
        if not hasattr(self, "status_lbl") or not self.status_lbl.winfo_exists():
            return
        n = sum(r.conflict for r in self.rows.values())
        if n:
            self.status_lbl.configure(text=f"{_plural(n, 'pick clashes', 'picks clash')}. "
                                           f"{'Fix it' if n == 1 else 'Fix them'} or Apply will refuse.",
                                      style="Warn.TLabel")
        else:
            self.status_lbl.configure(text=self._mc_text, style="Muted.TLabel")

    # ---- apply / restore ---------------------------------------------------------------------

    def check_status(self) -> str:
        if not self.current or not self.plan or not self.apply_btn.winfo_exists():
            return ""
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            status = minecraft_status(self.current.path, **self._lister)
        finally:
            self.root.configure(cursor="")
        self.recheck_btn.grid_remove()
        if status == "running":
            self._mc_text = "Minecraft is running for this pack."
            self.apply_btn.configure(text="Close Minecraft first", state="disabled")
            self.recheck_btn.grid(row=0, column=1, padx=8)
        else:
            self._mc_text = ("Minecraft is closed." if status == "not_running"
                             else "Couldn't tell whether Minecraft is running.")
            self.apply_btn.configure(text="Apply changes", state="normal")
        self._update_bar()
        return status

    def apply(self) -> None:
        inst, plan = self.current, self.plan
        assert inst and plan
        over, reject = self.choices()
        res = apply_plan(inst, plan, self.profile, over, reject, **self._lister)
        if not res.ok and res.status == "unknown":
            if not messagebox.askyesno("Is Minecraft closed?", "I couldn't check whether Minecraft is running.\n\n"
                                       "Is it closed? Keybinds changed while it runs get overwritten when it quits.",
                                       parent=self.root):
                return
            res = apply_plan(inst, plan, self.profile, over, reject, ignore_unknown_status=True, **self._lister)
        if not res.ok:
            self.check_status()
            messagebox.showinfo("Not applied", res.message, parent=self.root)
            return
        save_profile(self.profile, self.profile_path)
        self.last_backup = res.backup_path
        if res.backup_path is None:  # nothing differed: no write, no backup
            messagebox.showinfo("Nothing to change", res.message, parent=self.root)
            return
        self._show_done(len(res.changes))

    def _show_done(self, n: int) -> None:
        self._clear()
        assert self.current
        self._title(self.current.name)
        f = ttk.Frame(self.content, padding=(0, 30, 0, 0))
        f.pack(anchor="nw")
        ttk.Label(f, text="Done.", style="Title.TLabel").pack(anchor="w")
        ttk.Label(f, text=f"{_plural(n, 'keybind', 'keybinds')} written. Backup saved:", style="Muted.TLabel"
                  ).pack(anchor="w", pady=(6, 0))
        ttk.Label(f, text=str(self.last_backup), wraplength=WRAP * 2).pack(anchor="w")
        b = ttk.Button(f, text="Restore previous", command=self.restore)
        b.pack(anchor="w", pady=(18, 0))
        b.focus_set()

    def restore(self) -> None:
        assert self.current
        res = restore_latest_backup(self.current, **self._lister)
        if not res.ok and res.status == "unknown" and messagebox.askyesno(
                "Is Minecraft closed?", "I couldn't check whether Minecraft is running. Is it closed?",
                parent=self.root):
            res = restore_latest_backup(self.current, ignore_unknown_status=True, **self._lister)
        if not res.ok:
            messagebox.showinfo("Not restored", res.message, parent=self.root)
            return
        self._show_current()
        ttk.Label(self.head, text=f"Restored. {res.message}", style="Warn.TLabel").grid(
            row=4, column=0, sticky="w", pady=(8, 0))

    # ---- my keybinds -------------------------------------------------------------------------

    def show_mine(self) -> None:
        self.current = None
        self.tree.selection_remove(*self.tree.selection())
        self._clear()
        self._in_mine = True
        self._title("My keybinds", "The keys every pack is set up to match.")
        if not self.profile.baseline:
            self._message("Nothing saved yet", "Choose the pack whose keybinds feel right from the list on the left.")
            return
        find = ttk.Frame(self.head)
        find.grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Label(find, text="Find an action").pack(side="left")
        q = tk.StringVar()
        entry = ttk.Entry(find, textvariable=q, width=32)
        entry.pack(side="left", padx=8)
        tv = ttk.Treeview(self.content, columns=("key",), show="tree headings", selectmode="browse")
        tv.heading("#0", text="Action", anchor="w")
        tv.heading("key", text="Key", anchor="w")
        tv.column("#0", width=320)
        tv.column("key", width=180)
        tv.tag_configure("group", font=self.theme.font(10, True))
        self.mine_tv, self.mine_find = tv, q
        self.bar.grid()
        warn = ttk.Label(self.bar, text="", style="Warn.TLabel")
        warn.grid(row=0, column=0, sticky="w")
        warn.grid_remove()
        btns = ttk.Frame(self.bar)
        btns.grid(row=1, column=0, sticky="w", pady=(8, 0))
        opened = {"g:Movement"}  # calm default: only Movement is expanded

        def leaf() -> str | None:
            sel = tv.selection()
            return sel[0] if sel and not sel[0].startswith("g:") else None

        def sync(_e=None) -> None:
            state = "normal" if leaf() else "disabled"
            self.mine_change.configure(state=state)
            self.mine_clear.configure(state=state)

        def fill() -> None:
            tv.delete(*tv.get_children())
            needle = q.get().strip().lower()
            groups: dict[str, list[tuple[str, str, str]]] = {}
            for k, b in self.profile.baseline.items():
                group, action = categorise(k, is_vanilla_key(k))
                if needle in action.lower() or needle in group.lower() or needle in display_name(b).lower():
                    groups.setdefault(group, []).append((k, action, display_name(b)))
            order = CATEGORY_ORDER + sorted((g for g in groups if g not in CATEGORY_ORDER), key=str.lower)
            for g in order:
                if g in groups:
                    gid = tv.insert("", "end", iid=f"g:{g}", text=f"{g}  ({len(groups[g])})", tags=("group",),
                                    open=bool(needle) or f"g:{g}" in opened)
                    for k, action, key in groups[g]:
                        tv.insert(gid, "end", iid=k, text=action, values=(key,))
            sync()

        def toggle_group(iid: str) -> None:
            now = not tv.item(iid, "open")
            tv.item(iid, open=now)
            (opened.add if now else opened.discard)(iid)

        def change(_e=None) -> None:
            sel = leaf()
            if not sel:
                return
            b = ask_key(self.root, self.theme, tv.item(sel, "text"), self.profile.baseline.get(sel))
            if b is None:
                return
            if b.is_unbound:
                clear_baseline(self.profile, sel)
            else:
                set_baseline(self.profile, sel, b)
            save_profile(self.profile, self.profile_path)
            others = clashes_with(self.profile.baseline, sel)
            if others:
                warn.configure(text="Also used by " + _others(others) + ".")
                warn.grid()
            else:
                warn.grid_remove()
            fill()
            if tv.exists(sel):
                tv.selection_set(sel)
                tv.see(sel)

        def clear() -> None:
            sel = leaf()
            if sel:
                clear_baseline(self.profile, sel)
                save_profile(self.profile, self.profile_path)
                warn.grid_remove()
                fill()

        def on_return(_e=None) -> str:
            sel = tv.selection()
            if sel and sel[0].startswith("g:"):
                toggle_group(sel[0])
            else:
                change()
            return "break"

        def on_double(e) -> None:
            if tv.identify_row(e.y) == leaf():  # a group row toggles natively; headings do nothing
                change()

        self.mine_change = ttk.Button(btns, text="Change key…", command=change)
        self.mine_change.pack(side="left")
        self.mine_clear = ttk.Button(btns, text="Clear", command=clear)
        self.mine_clear.pack(side="left", padx=8)
        ttk.Label(btns, text="Double-click a row to change it", style="Muted.TLabel").pack(side="left", padx=8)
        tv.bind("<Return>", on_return)
        tv.bind("<Double-1>", on_double)
        tv.bind("<<TreeviewSelect>>", sync)
        tv.bind("<<TreeviewOpen>>", lambda e: opened.add(tv.focus()))
        tv.bind("<<TreeviewClose>>", lambda e: opened.discard(tv.focus()))
        q.trace_add("write", lambda *_: fill())
        sb = ttk.Scrollbar(self.content, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        fill()
