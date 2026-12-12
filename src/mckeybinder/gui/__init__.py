"""Start the GUI."""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import messagebox

from ..demo import make_demo_env
from .window import App


def run(demo: bool = False) -> None:
    env = make_demo_env() if demo else None
    root = tk.Tk()
    try:
        App(root, env.roots if env else None, env.profile_path if env else None, demo=demo)
    except ValueError as e:  # corrupt profile.json: stop rather than overwrite it
        messagebox.showerror("mckeybinder", f"Your saved keybinds file couldn't be read:\n{e}")
        sys.exit(1)
    try:
        root.mainloop()
    finally:
        if env:
            env.cleanup()
