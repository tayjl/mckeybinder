"""Applying a plan to an instance's options.txt: running check, backup, write, restore."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .discovery import Instance
from .options import Binding, OptionsFile, find_conflicts
from .plan import Plan, is_vanilla_key
from .profile import Profile, remember

BACKUP_INFIX = ".mckeybinder-"
BACKUPS_KEPT = 10
RUNNING, NOT_RUNNING, UNKNOWN = "running", "not_running", "unknown"
_REMEMBER_SOURCES = {"remembered", "convention"}  # 'nearest'/'default' picks are arbitrary, not preferences
_PS_UTF8 = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "


def _java_command_lines() -> list[str]:
    """Command lines of all java/javaw processes. Raises on any failure (caller maps to UNKNOWN)."""
    if sys.platform == "win32":
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
               _PS_UTF8 + "Get-CimInstance Win32_Process -Filter \"Name='java.exe' OR Name='javaw.exe'\" "
               "| Select-Object -ExpandProperty CommandLine | ConvertTo-Json -Compress"]
    else:
        cmd = ["ps", "-eo", "args="]
    # errors="replace": a stray non-UTF-8 byte must not kill the reader thread (stdout would be None).
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                         check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    if sys.platform != "win32":
        return [ln for ln in out.splitlines() if "java" in ln]
    if not out:
        return []
    data = json.loads(out)
    if data is None:
        return []
    return [data] if isinstance(data, str) else [s for s in data if s]


def _norm(s: str) -> str:
    return s.replace("\\", "/").lower().rstrip("/")


def minecraft_status(instance_path: str | Path,
                     lister: Callable[[], list[str]] = _java_command_lines) -> str:
    """RUNNING if a java process references the instance dir, NOT_RUNNING, or UNKNOWN if detection failed."""
    try:
        lines = lister()
    except Exception:  # noqa: BLE001 - any failure must degrade to UNKNOWN, never crash the GUI
        return UNKNOWN
    # The path must end at a boundary so ".../Pack" doesn't match ".../Pack 2".
    pat = re.compile(re.escape(_norm(str(instance_path))) + r"""(?=$|[/"';]|\s-)""")
    return RUNNING if any(pat.search(_norm(ln)) for ln in lines) else NOT_RUNNING


@dataclass
class ApplyResult:
    ok: bool
    status: str  # RUNNING / NOT_RUNNING / UNKNOWN (process check)
    message: str
    backup_path: Path | None = None
    changes: dict[str, Binding] = field(default_factory=dict)  # key id -> binding actually written
    skipped: list[str] = field(default_factory=list)  # planned key ids that are not in options.txt


def list_backups(options_path: str | Path) -> list[Path]:
    """mckeybinder backups of this options.txt, oldest first (timestamped names sort chronologically)."""
    p = Path(options_path)
    pat = re.compile(re.escape(p.name + BACKUP_INFIX) + r"\d{8}-\d{6}\.bak")
    return sorted(f for f in p.parent.glob(f"{p.name}{BACKUP_INFIX}*.bak") if pat.fullmatch(f.name))


def make_backup(options_path: str | Path, now: datetime | None = None) -> Path:
    p = Path(options_path)
    stamp = now or datetime.now()
    while True:  # never overwrite: on a same-second collision move the stamp forward
        dest = p.with_name(f"{p.name}{BACKUP_INFIX}{stamp:%Y%m%d-%H%M%S}.bak")
        if not dest.exists():
            break
        stamp += timedelta(seconds=1)
    shutil.copy2(p, dest)
    return dest


def prune_backups(options_path: str | Path, keep: int = BACKUPS_KEPT) -> None:
    """Delete all but the newest ``keep`` mckeybinder backups (never other files). Best effort."""
    for old in list_backups(options_path)[:-keep]:
        try:
            old.unlink()
        except OSError:
            pass


def _write_atomic(dest: Path, data: bytes) -> None:
    """Write ``data`` next to ``dest`` under a unique tmp name, then os.replace over it."""
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=dest.name + ".", suffix=".mckeybinder.tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
    finally:
        Path(tmp).unlink(missing_ok=True)  # no-op after a successful replace


def _fail(status: str, message: str) -> ApplyResult:
    return ApplyResult(False, status, message)


def _read_only_message(path: Path) -> str | None:
    if path.is_file() and not os.access(path, os.W_OK):
        return f"{path.name} is read-only. Clear the read-only flag (file Properties) and retry."
    return None


def apply_plan(instance: Instance, plan: Plan, profile: Profile,
               overrides: Mapping[str, Binding] | None = None, reject: Iterable[str] = (), *,
               ignore_unknown_status: bool = False,
               lister: Callable[[], list[str]] = _java_command_lines) -> ApplyResult:
    """Back up then write the resolved plan into the instance's options.txt.

    Refuses when Minecraft looks running. If detection fails (UNKNOWN) it also refuses
    unless ``ignore_unknown_status`` is True, so the GUI can warn and retry. Also refuses when the
    change set would create a NEW clash (clashes already in the pack are left alone), and does
    nothing (no backup, no write) when nothing would change.
    Accepted choices for mod keys are recorded in ``profile.remembered`` (caller saves the profile).
    """
    if instance.options_path is None or not Path(instance.options_path).is_file():
        return _fail(UNKNOWN, "No options.txt yet - launch the pack once first.")
    status = minecraft_status(instance.path, lister)
    if status == RUNNING:
        return _fail(status, "Minecraft appears to be running for this instance. Close it first.")
    if status == UNKNOWN and not ignore_unknown_status:
        return _fail(status, "Could not check whether Minecraft is running. Close it, then retry.")
    opts_path = Path(instance.options_path)
    if (problem := _read_only_message(opts_path)):
        return _fail(status, problem)

    overrides = dict(overrides or {})
    planned = plan.resolve(overrides, reject)
    try:
        opts = OptionsFile.load(opts_path)
    except OSError as e:
        return _fail(status, f"Could not read {opts_path.name}: {e}")
    before_text, before = opts.to_text(), opts.binds()
    skipped = [k for k in planned if k not in before]
    changes = {k: b for k, b in planned.items() if k in before and before[k] != b}
    for key_id, b in changes.items():
        opts.set_binding(key_id, b)
    if not changes or opts.to_text() == before_text:
        return ApplyResult(True, status, "Nothing to change - already up to date.", None, {}, skipped)

    pre = find_conflicts(before)
    new_clashes = {b: ids for b, ids in find_conflicts(opts.binds()).items()
                   if (set(ids) & set(changes)) - set(pre.get(b, ()))}
    if new_clashes:
        lines = "; ".join(f"{b.short()}: {', '.join(ids)}" for b, ids in new_clashes.items())
        return _fail(status, f"Not applied - these changes would create keybind clashes: {lines}")

    backup = None
    try:
        backup = make_backup(opts_path)
        _write_atomic(opts_path, opts.to_text().encode("utf-8", errors="surrogateescape"))
    except OSError as e:
        if backup is not None:
            backup.unlink(missing_ok=True)  # nothing was written, so the backup is just clutter
        return _fail(status, f"Could not write {opts_path.name}: {e}")
    prune_backups(opts_path)

    for e in (*plan.review, *plan.suggested):
        if e.key_id in changes and not is_vanilla_key(e.key_id) and (
                e.key_id in overrides or (e.recommendation and e.recommendation.source in _REMEMBER_SOURCES)):
            remember(profile, e.key_id, changes[e.key_id])
    msg = f"Applied {len(changes)} binds."
    if skipped:
        msg += f" Skipped {len(skipped)} not found in options.txt."
    return ApplyResult(True, status, msg, backup, changes, skipped)


def restore_latest_backup(instance: Instance, *,
                          lister: Callable[[], list[str]] = _java_command_lines,
                          ignore_unknown_status: bool = False) -> ApplyResult:
    """Copy the newest backup back over options.txt (the backup file itself is kept).

    The current options.txt is backed up first, so a restore can itself be undone.
    """
    if instance.options_path is None:
        return _fail(UNKNOWN, "No options.txt for this instance.")
    status = minecraft_status(instance.path, lister)
    if status == RUNNING or (status == UNKNOWN and not ignore_unknown_status):
        return _fail(status, "Close Minecraft (or confirm) before restoring.")
    opts_path = Path(instance.options_path)
    backups = list_backups(opts_path)
    if not backups:
        return _fail(status, "No backup found.")
    source = backups[-1]  # chosen before the safety backup below becomes the newest
    if (problem := _read_only_message(opts_path)):
        return _fail(status, problem)
    safety = None
    try:
        data = source.read_bytes()
        if opts_path.is_file():
            safety = make_backup(opts_path)
        _write_atomic(opts_path, data)
    except OSError as e:
        if safety is not None:
            safety.unlink(missing_ok=True)
        return _fail(status, f"Could not restore {source.name}: {e}")
    prune_backups(opts_path)
    return ApplyResult(True, status, f"Restored {source.name}", source)
