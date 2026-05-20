import queue
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent

CLAUDE_DIR = Path.home() / ".claude"


class _Handler(FileSystemEventHandler):
    def __init__(self, event_queue: queue.Queue):
        self._queue = event_queue

    def on_created(self, event: FileSystemEvent):
        self._queue.put(("created", event.src_path))

    def on_modified(self, event: FileSystemEvent):
        self._queue.put(("modified", event.src_path))

    def on_deleted(self, event: FileSystemEvent):
        self._queue.put(("deleted", event.src_path))


class ClaudeWatcher:
    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._observer = Observer()
        self._handler = _Handler(self._queue)

    def start(self):
        if CLAUDE_DIR.exists():
            self._observer.schedule(self._handler, str(CLAUDE_DIR), recursive=True)
        self._observer.start()

    def stop(self):
        self._observer.stop()
        self._observer.join()

    def drain(self) -> bool:
        """Empty the event queue. Returns True if any events were present."""
        had_events = False
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                had_events = True
            except queue.Empty:
                break
        return had_events
