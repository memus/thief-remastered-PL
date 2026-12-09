#!/usr/bin/env python3
"""Universal game directory discovery for Thief: The Dark Project Remastered."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

GAME_FOLDER_NAME = "Thief The Dark Project Remastered"
ENV_VAR_NAME = "THIEF_GAME_DIR"
REPO_DIR = Path(__file__).resolve().parent.parent

_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"')


def read_env_var(name: str, repo_dir: Path | None = None) -> str | None:
    """Return an environment variable from os.environ or repo_dir/.env."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    base_dir = repo_dir if repo_dir is not None else REPO_DIR
    env_file = base_dir / ".env"
    if not env_file.is_file():
        return None
    prefix = f"{name}="
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith(prefix):
            parsed = stripped.split("=", 1)[1].strip().strip('"').strip("'")
            if parsed:
                return parsed
    return None


def _steam_root_candidates() -> list[Path]:
    """Return platform-specific candidate Steam installation directories."""
    home = Path.home()
    candidates: list[Path] = []
    if os.name == "nt":
        try:
            import winreg  # type: ignore[import-not-found]

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                steam_path, _ = winreg.QueryValueEx(key, "SteamPath")
                if steam_path:
                    candidates.append(Path(steam_path))
        except OSError:
            pass
        pf_x86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
        pf = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        candidates.extend([pf_x86 / "Steam", pf / "Steam"])
    elif sys.platform == "darwin":
        candidates.append(home / "Library" / "Application Support" / "Steam")
    else:
        candidates.extend(
            [
                home / ".local" / "share" / "Steam",
                home / ".steam" / "steam",
                home / ".steam" / "root",
                home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
                home / "snap" / "steam" / "common" / ".local" / "share" / "Steam",
            ]
        )
    return candidates


def _parse_libraryfolders_vdf(vdf_path: Path) -> list[Path]:
    """Extract Steam library root paths from a libraryfolders.vdf file."""
    if not vdf_path.is_file():
        return []
    try:
        text = vdf_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    paths: list[Path] = []
    for match in _VDF_PATH_RE.finditer(text):
        raw = match.group(1).replace("\\\\", "\\")
        if raw:
            paths.append(Path(raw))
    return paths


def _is_valid_game_dir(path: Path) -> bool:
    """Return True if path looks like a Thief Remastered installation."""
    return path.is_dir() and ((path / "base.kpf").is_file() or (path / "thief.kpf").is_file())


def find_game_dir(repo_dir: Path | None = None) -> Path | None:
    """Locate the game directory via THIEF_GAME_DIR/.env or Steam library auto-detection."""
    env_val = read_env_var(ENV_VAR_NAME, repo_dir=repo_dir)
    if env_val:
        return Path(env_val).expanduser()

    library_roots: list[Path] = []
    seen: set[Path] = set()

    def add_root(root: Path) -> None:
        resolved = root.expanduser()
        if resolved not in seen:
            seen.add(resolved)
            library_roots.append(resolved)

    for steam_root in _steam_root_candidates():
        add_root(steam_root)
        for vdf_rel in (Path("steamapps/libraryfolders.vdf"), Path("config/libraryfolders.vdf")):
            for lib_root in _parse_libraryfolders_vdf(steam_root / vdf_rel):
                add_root(lib_root)

    for lib_root in library_roots:
        candidate = lib_root / "steamapps" / "common" / GAME_FOLDER_NAME
        if _is_valid_game_dir(candidate):
            return candidate
    return None


def resolve_game_dir(explicit: Path | None, repo_dir: Path | None = None) -> Path | None:
    """Resolve the game directory from explicit CLI arg, THIEF_GAME_DIR/.env, or Steam."""
    if explicit is not None:
        return explicit.expanduser()
    return find_game_dir(repo_dir=repo_dir)


def missing_game_dir_message() -> str:
    """Return a clear error message when the game directory cannot be found."""
    return (
        f"ERROR: Could not locate '{GAME_FOLDER_NAME}'. "
        f"Pass --game-dir <path> or set {ENV_VAR_NAME} in the environment or .env."
    )
