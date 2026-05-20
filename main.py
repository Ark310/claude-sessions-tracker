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
