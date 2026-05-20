import sys

# Hide the console window on Windows when running as a packaged exe.
# PyInstaller's windowed bootloader (runw.exe) is flagged by Windows Defender
# as Trojan:Win64/Malgent!MSR, so we build with --console and hide the window
# programmatically instead.
if sys.platform == "win32":
    import ctypes
    ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)

from core.store import SessionStore
from core.watcher import ClaudeWatcher
from core.parser import load_all_sessions
from ui.app import App


def main():
    store = SessionStore()
    store.update_sessions(load_all_sessions())
    watcher = ClaudeWatcher()
    watcher.start()
    App(store, watcher).mainloop()


if __name__ == "__main__":
    main()
