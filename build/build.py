"""Run `python build/build.py` from the project root to produce dist/claude-tracker.exe"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def backup_existing():
    existing = ROOT / "dist" / "claude-tracker.exe"
    if not existing.exists():
        return
    backup_dir = ROOT / "dist" / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    version = 1
    while (backup_dir / f"claude-tracker-v1.{version}.exe").exists():
        version += 1
    dest = backup_dir / f"claude-tracker-v1.{version}.exe"
    shutil.move(str(existing), str(dest))
    print(f"Backed up existing exe -> {dest.relative_to(ROOT)}")


def build():
    backup_existing()
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "claude-tracker",
        "--hidden-import", "customtkinter",
        "--hidden-import", "matplotlib.backends.backend_tkagg",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "watchdog.observers.winapi",
        "--hidden-import", "psutil._pswindows",
        "--collect-all", "customtkinter",
        "--collect-all", "numpy",
        str(ROOT / "main.py"),
    ]
    subprocess.run(cmd, check=True, cwd=ROOT)
    print("\nBuild complete -> dist/claude-tracker.exe")


if __name__ == "__main__":
    build()
