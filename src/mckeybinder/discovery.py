"""Find Minecraft instances across launchers. Read-only."""
from __future__ import annotations

import configparser
from collections.abc import Mapping
import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Instance:
    launcher: str  # "ftb" | "prism" | "modrinth" | "curseforge" | "vanilla"
    name: str
    path: Path  # instance root
    options_path: Path | None  # None -> pack never launched ("launch the pack once first")
    mc_version: str | None = None
    loader: str | None = None


@dataclass
class Roots:
    """Launcher data directories. Any may be None/absent; override all of them in tests."""

    ftb_instances: Path | None = None
    prism_instances: Path | None = None
    modrinth_profiles: list[Path] = field(default_factory=list)
    curseforge_instances: Path | None = None
    vanilla: Path | None = None


def default_roots(env: Mapping[str, str] | None = None) -> Roots:
    env = os.environ if env is None else env
    local, roaming, home = env.get("LOCALAPPDATA"), env.get("APPDATA"), env.get("USERPROFILE")
    p = lambda base, *rest: Path(base, *rest) if base else None  # noqa: E731
    return Roots(
        ftb_instances=p(local, ".ftba", "instances"),
        prism_instances=p(roaming, "PrismLauncher", "instances"),
        modrinth_profiles=[x for x in (p(roaming, "ModrinthApp", "profiles"),
                                       p(roaming, "com.modrinth.theseus", "profiles")) if x],
        curseforge_instances=p(home, "curseforge", "minecraft", "Instances"),
        vanilla=p(roaming, ".minecraft"),
    )


def discover(roots: Roots | None = None) -> list[Instance]:
    """All instances found, grouped by launcher, sorted by name within a launcher."""
    roots = roots or default_roots()
    found: list[Instance] = []
    found += _ftb(roots.ftb_instances)
    found += _prism(roots.prism_instances)
    for d in roots.modrinth_profiles:
        found += _modrinth(d)
    found += _curseforge(roots.curseforge_instances)
    found += _vanilla(roots.vanilla)
    return found


def _subdirs(root: Path | None) -> list[Path]:
    try:
        return sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name.lower()) if root else []
    except OSError:
        return []


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _opts(*candidates: Path) -> Path | None:
    return next((c for c in candidates if c.is_file()), None)


def _ftb(root: Path | None) -> list[Instance]:
    out = []
    for d in _subdirs(root):
        meta = _json(d / "instance.json")
        if not meta:
            continue
        out.append(Instance("ftb", meta.get("name") or d.name, d, _opts(d / "options.txt"),
                            meta.get("mcVersion"), meta.get("modLoader")))
    return out


_PRISM_LOADERS = {"net.minecraftforge": "forge", "net.neoforged": "neoforge",
                  "net.fabricmc.fabric-loader": "fabric", "org.quiltmc.quilt-loader": "quilt"}


def _prism(root: Path | None) -> list[Instance]:
    out = []
    for d in _subdirs(root):
        cfg = d / "instance.cfg"
        if not cfg.is_file():
            continue  # e.g. the "_LAUNCHER_TEMP" or group dirs
        name = d.name
        try:
            parser = configparser.ConfigParser(interpolation=None)
            parser.read_string(cfg.read_text(encoding="utf-8-sig"))
            name = parser.get("General", "name", fallback=name) or name
        except (OSError, configparser.Error):
            pass
        mc = loader = None
        for comp in _json(d / "mmc-pack.json").get("components", []):
            uid, ver = comp.get("uid"), comp.get("version")
            if uid == "net.minecraft":
                mc = ver
            elif uid in _PRISM_LOADERS:
                loader = f"{_PRISM_LOADERS[uid]} {ver}" if ver else _PRISM_LOADERS[uid]
        out.append(Instance("prism", name, d,
                            _opts(d / ".minecraft" / "options.txt", d / "minecraft" / "options.txt"),
                            mc, loader))
    return out


def _modrinth(root: Path | None) -> list[Instance]:
    out = []
    for d in _subdirs(root):
        # Older profile.json carried metadata; current apps keep it in app.db, so fall back to the folder name.
        meta = _json(d / "profile.json").get("metadata", {})
        out.append(Instance("modrinth", meta.get("name") or d.name, d, _opts(d / "options.txt"),
                            meta.get("game_version"), meta.get("loader")))
    return out


def _curseforge(root: Path | None) -> list[Instance]:
    out = []
    for d in _subdirs(root):
        meta = _json(d / "minecraftinstance.json")
        loader = (meta.get("baseModLoader") or {}).get("name")
        out.append(Instance("curseforge", meta.get("name") or d.name, d, _opts(d / "options.txt"),
                            meta.get("gameVersion"), loader))
    return out


def _vanilla(root: Path | None) -> list[Instance]:
    if not root or not root.is_dir():
        return []
    return [Instance("vanilla", "Vanilla", root, _opts(root / "options.txt"))]
