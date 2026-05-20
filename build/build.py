"""Run `python build/build.py` from the project root to produce dist/claude-tracker.exe"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def build():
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
    print("\nBuild complete → dist/claude-tracker.exe")


if __name__ == "__main__":
    build()
