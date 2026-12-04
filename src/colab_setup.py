"""Helper integrasi Google Colab & sinkronisasi Google Drive untuk CoastWatch AI."""
from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_URL = "https://github.com/redoomp4/CoastWatch-AI.git"
REQUIRED_IMPORTS = [
    ("rasterio", "rasterio"),
    ("geopandas", "geopandas"),
    ("pystac_client", "pystac-client"),
    ("planetary_computer", "planetary-computer"),
    ("skimage", "scikit-image"),
]


def is_colab() -> bool:
    return "google.colab" in sys.modules


def mount_drive(mount_point: str = "/content/drive") -> Path:
    if not is_colab():
        return Path(mount_point)
    from google.colab import drive  # type: ignore

    mp = Path(mount_point)
    if not (mp / "MyDrive").exists():
        drive.mount(mount_point)
    return mp


def install_missing_packages() -> list[str]:
    """Pasang hanya paket geospasial yang belum tersedia di runtime (aman untuk Google Colab)."""
    missing = []
    for mod, pkg in REQUIRED_IMPORTS:
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *missing])
    return missing


def ensure_project(
    repo_url: str = REPO_URL,
    target_dir: str | Path | None = None,
    use_drive: bool = True,
    drive_dir: str = "/content/drive/MyDrive/CoastWatch-AI",
) -> Path:
    """Pastikan repository tersedia, paket terpasang, dan COASTWATCH_ROOT mengarah ke root proyek."""
    if is_colab():
        install_missing_packages()
        if use_drive:
            mount_drive()
            root = Path(drive_dir)
        else:
            root = Path(target_dir) if target_dir else Path("/content/CoastWatch-AI")
        if not (root / "src").exists():
            root.parent.mkdir(parents=True, exist_ok=True)
            subprocess.check_call(["git", "clone", repo_url, str(root)])
        elif (root / ".git").exists():
            try:
                subprocess.check_call(["git", "-C", str(root), "fetch", "origin", "main", "-q"])
                subprocess.check_call(["git", "-C", str(root), "checkout", "origin/main", "--", "src", "tools", "tests", "requirements.txt"])
            except Exception as exc:
                print("Info sinkronisasi kode Git:", exc)
    else:
        cwd = Path.cwd()
        root = Path(target_dir) if target_dir else (cwd.parent if cwd.name == "notebooks" else cwd)

    root = root.resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    os.environ["COASTWATCH_ROOT"] = str(root)
    return root


def sync_to_drive(
    src_root: str | Path,
    drive_dir: str = "/content/drive/MyDrive/CoastWatch-AI",
    subdirs: tuple[str, ...] = ("dataset/labels", "outputs"),
) -> list[str]:
    """Salin folder label manusia & output model ke Google Drive agar aman dari reset runtime Colab."""
    if is_colab():
        mount_drive()
    src = Path(src_root).resolve()
    dst = Path(drive_dir).resolve()
    dst.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for rel in subdirs:
        s = src / rel
        d = dst / rel
        if s.exists():
            if s.resolve() != d.resolve():
                shutil.copytree(s, d, dirs_exist_ok=True)
            copied.append(str(d))
    return copied
