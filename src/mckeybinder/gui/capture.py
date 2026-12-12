"""Press-a-key capture dialog."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..keys import MODIFIER_KEYSYMS, binding_from_keysym, binding_from_mouse, display_name
from ..options import UNBOUND, Binding
from .widgets import Theme


class CaptureDialog(tk.Toplevel):
    """Modal. ``result`` is a Binding (UNBOUND if "Clear key"), or None if cancelled (Esc / Cancel). Tab and Enter are capturable keys."""

    def __init__(self, master, theme: Theme, title: str, current: Binding | None = None):
        super().__init__(master, background=theme.c["bg"])
        self.result: Binding | None = None
        self.title("Choose a key")
        self.transient(master.winfo_toplevel())
        self.resizable(False, False)
        self._held: set[str] = set()
        self._combo_used = False
        self._held_mod_keys: list[Binding] = []
        c = theme.c

        body = ttk.Frame(self, padding=24)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=title, style="Heading.TLabel", wraplength=430).pack(anchor="w")
        ttk.Label(body, text="Press a key or mouse button. Esc cancels.",
                  style="Muted.TLabel", wraplength=430).pack(anchor="w", pady=(4, 14))
        self.area = tk.Label(body, text="Waiting for a key…", font=theme.mono(16), bg=c["surface"], fg=c["text"],
                             highlightthickness=2, highlightbackground=c["accent"], width=26, height=3, takefocus=True)
        self.area.pack(fill="x")
        btns = ttk.Frame(body)
        btns.pack(fill="x", pady=(16, 0))
        ttk.Button(btns, text="Clear key", command=self.clear).pack(side="left")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right")

        self.area.bind("<KeyPress>", self._press)
        self.area.bind("<KeyRelease>", self._release)
        for n in (1, 2, 3, 4, 5):
            self.area.bind(f"<Button-{n}>", lambda e, n=n: self._click(n))
        self.bind("<Escape>", lambda e: self.destroy())
        self.area.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        m = master.winfo_toplevel()
        w, h = max(480, self.winfo_reqwidth()), self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{m.winfo_rootx() + (m.winfo_width() - w) // 2}+{m.winfo_rooty() + 120}")
        self.grab_set()
        self.area.focus_force()

    def clear(self) -> None:
        self.result = UNBOUND
        self.destroy()

    def _finish(self, b: Binding) -> None:
        self.result = b
        self.area.configure(text=display_name(b))
        self.after(150, self.destroy)  # a beat so the user sees what was captured

    def _press(self, e) -> str:
        if e.keysym == "Escape":
            self.destroy()
            return "break"
        if (mod := MODIFIER_KEYSYMS.get(e.keysym)):
            self._held.add(mod)
            self._held_mod_keys.append(binding_from_keysym(e.keysym, set()))
            self.area.configure(text=" + ".join(sorted(m.title() for m in self._held)) + " + …")
            return "break"
        b = binding_from_keysym(e.keysym, self._held)
        if b is None:
            self.area.configure(text="That key can't be used here")
        else:
            self._combo_used = True
            self._finish(b)
        return "break"

    def _release(self, e) -> str:
        # A modifier pressed and released on its own is itself the key (e.g. Left Shift for sneak).
        if (mod := MODIFIER_KEYSYMS.get(e.keysym)) and not self._combo_used and self.result is None:
            self._held.discard(mod)
            if not self._held and self._held_mod_keys:
                self._finish(self._held_mod_keys[-1])
        return "break"

    def _click(self, n: int) -> None:
        self.area.focus_force()
        b = binding_from_mouse(n, self._held)
        if b:
            self._combo_used = True
            self._finish(b)


def ask_key(master, theme: Theme, title: str, current: Binding | None = None) -> Binding | None:
    dlg = CaptureDialog(master, theme, title, current)
    master.wait_window(dlg)
    return dlg.result
