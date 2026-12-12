"""Shared look: palettes, ttk styles and small widgets (scroll area, key-cap, expander)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

FONT = "Segoe UI"
MONO = "Consolas"  # key names shown alone: O and 0 must look different
SIZE = 10

PALETTES = {
    "light": dict(bg="#F6F5F2", surface="#FFFFFF", text="#2B2B2B", muted="#5F636A", dim="#575B61", border="#D9D5CC",
                  accent="#3B6EA8", accent_text="#FFFFFF", accent_hover="#325E91", warn_bg="#FFF1CC",
                  warn_text="#6B4A00", select="#D3E3F5"),
    "dark": dict(bg="#1F2224", surface="#2D3135", text="#E8E8E8", muted="#B0B5BB", dim="#B8BDC3", border="#6B727A",
                 accent="#7FA8D8", accent_text="#14202E", accent_hover="#9BBDE4", warn_bg="#4A3B16",
                 warn_text="#F2D48A", select="#34424F"),
}


class Theme:
    def __init__(self, root: tk.Misc, name: str = "light"):
        self.root = root
        self.name = name
        self.apply(name)

    @property
    def c(self) -> dict[str, str]:
        return PALETTES[self.name]

    def font(self, size: int = SIZE, bold: bool = False) -> tuple:
        return (FONT, size, "bold") if bold else (FONT, size)

    def mono(self, size: int = SIZE + 1) -> tuple:
        return (MONO, size, "bold")

    def apply(self, name: str) -> None:
        self.name = name
        c = self.c
        s = ttk.Style(self.root)
        s.theme_use("clam")
        self.root.configure(background=c["bg"])
        s.configure(".", background=c["bg"], foreground=c["text"], font=self.font(), bordercolor=c["border"],
                    lightcolor=c["bg"], darkcolor=c["bg"], focuscolor=c["accent"], troughcolor=c["bg"])
        s.configure("TFrame", background=c["bg"])
        s.configure("Surface.TFrame", background=c["surface"])
        s.configure("TLabel", background=c["bg"], foreground=c["text"])
        s.configure("Surface.TLabel", background=c["surface"])
        s.configure("Muted.TLabel", foreground=c["muted"])
        s.configure("SurfaceMuted.TLabel", background=c["surface"], foreground=c["muted"])
        s.configure("Title.TLabel", font=self.font(16, True))
        s.configure("Heading.TLabel", font=self.font(12, True))
        s.configure("Name.TLabel", background=c["surface"], font=self.font(10, True))
        s.configure("Summary.TLabel", font=self.font(12))
        s.configure("Warn.TLabel", background=c["warn_bg"], foreground=c["warn_text"], padding=(8, 4))
        s.configure("Demo.TLabel", background=c["warn_bg"], foreground=c["warn_text"], padding=(8, 2),
                    font=self.font(10, True))
        s.configure("TButton", background=c["surface"], foreground=c["text"], padding=(12, 6), borderwidth=1,
                    relief="solid", bordercolor=c["border"])
        s.map("TButton", background=[("active", c["select"]), ("disabled", c["bg"])],
              foreground=[("disabled", c["muted"])], bordercolor=[("focus", c["accent"])])
        s.configure("Accent.TButton", background=c["accent"], foreground=c["accent_text"], padding=(18, 9),
                    font=self.font(11, True), bordercolor=c["accent"])
        s.map("Accent.TButton", background=[("active", c["accent_hover"]), ("disabled", c["bg"])],
              foreground=[("disabled", c["muted"])], bordercolor=[("disabled", c["border"])])
        s.configure("Link.TButton", background=c["bg"], borderwidth=0, padding=(6, 4), foreground=c["accent"])
        s.map("Link.TButton", background=[("active", c["select"]), ("focus", c["select"])])
        s.configure("TCheckbutton", background=c["surface"], foreground=c["text"], padding=(2, 5))
        s.configure("TRadiobutton", background=c["surface"], foreground=c["text"], padding=(2, 5))
        s.configure("Panel.TCheckbutton", background=c["bg"])  # on the left panel, not on a card
        s.map("Panel.TCheckbutton", background=[("active", c["bg"])])
        s.map("TCheckbutton", background=[("active", c["surface"])])
        s.map("TRadiobutton", background=[("active", c["surface"])])
        s.configure("TEntry", fieldbackground=c["surface"], foreground=c["text"], padding=5)
        s.configure("Treeview", background=c["surface"], fieldbackground=c["surface"], foreground=c["text"],
                    rowheight=30, borderwidth=0)
        s.map("Treeview", background=[("selected", c["select"])], foreground=[("selected", c["text"])])
        s.configure("Treeview.Heading", background=c["bg"], foreground=c["muted"], font=self.font())
        s.configure("Vertical.TScrollbar", background=c["border"], arrowcolor=c["muted"], troughcolor=c["bg"])
        s.configure("TSeparator", background=c["border"])


class KeyCap(tk.Label):
    """A small bordered label that looks like a keyboard key."""

    def __init__(self, master, theme: Theme, text: str = "", **kw):
        c = theme.c
        super().__init__(master, text=text, font=theme.mono(), bg=c["bg"], fg=c["text"],
                         highlightthickness=1, highlightbackground=c["border"], padx=10, pady=3, **kw)
        self.theme = theme

    def set(self, text: str, unbound: bool = False, warn: bool = False) -> None:
        """``unbound`` mutes it (not applied); ``warn`` makes it amber (clashes with another key)."""
        c = self.theme.c
        self.configure(text=text, fg=c["warn_text"] if warn else c["muted"] if unbound else c["text"],
                       bg=c["warn_bg"] if warn else c["bg"],
                       highlightbackground=c["warn_text"] if warn else c["border"])


class ScrollFrame(ttk.Frame):
    """Vertically scrollable area; put children in ``.inner``. Keeps the focused child in view."""

    def __init__(self, master, theme: Theme):
        super().__init__(master)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=theme.c["bg"])
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))
        self.inner.bind_all("<FocusIn>", self._see, add="+")

    def _wheel(self, e) -> None:
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-e.delta / 120) * 2, "units")

    def _see(self, e) -> None:
        w = e.widget
        if not str(w).startswith(str(self.inner)) or not self.inner.winfo_height():
            return
        top = w.winfo_rooty() - self.inner.winfo_rooty()
        bottom = top + w.winfo_height()
        view_top = self.canvas.canvasy(0)
        view_h = self.canvas.winfo_height()
        total = self.inner.winfo_height()
        if top < view_top:
            self.canvas.yview_moveto(max(top - 10, 0) / total)
        elif bottom > view_top + view_h:
            self.canvas.yview_moveto((bottom - view_h + 10) / total)

    def scroll_top(self) -> None:
        self.canvas.yview_moveto(0)


class Expander(ttk.Frame):
    """A collapsed-by-default section: a toggle button plus a body built lazily on first open."""

    def __init__(self, master, title: str, build_body):
        super().__init__(master)
        self._title, self._build, self._open, self._body = title, build_body, False, None
        self.btn = ttk.Button(self, style="Link.TButton", command=self.toggle)
        self.btn.pack(anchor="w")
        self._label()

    def _label(self) -> None:
        self.btn.configure(text=f"{'▾' if self._open else '▸'}  {self._title}")

    def toggle(self) -> None:
        self._open = not self._open
        if self._open:
            if self._body is None:
                self._body = self._build(self)
            self._body.pack(fill="x", padx=(22, 0), pady=(2, 8))
        elif self._body is not None:
            self._body.pack_forget()
        self._label()
