from __future__ import annotations
import customtkinter as ctk
from core.store import SessionStore
from core.watcher import ClaudeWatcher
from core.parser import load_all_sessions
from ui.sessions_tab import SessionsTab
from ui.dashboard_tab import DashboardTab

_POLL_MS = 60_000


class App(ctk.CTk):
    def __init__(self, store: SessionStore, watcher: ClaudeWatcher):
        super().__init__()
        self._store = store
        self._watcher = watcher
        self._poll_id: str | None = None

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("Claude Session Tracker")
        self.geometry("1280x800")
        self.minsize(800, 600)

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_id = self.after(_POLL_MS, self._poll)

    def _build_ui(self):
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", padx=8, pady=(6, 0))
        ctk.CTkButton(
            toolbar, text="⟳ Refresh Now", width=120, height=28,
            command=self._manual_refresh,
        ).pack(side="right")

        self._tabs = ctk.CTkTabview(self)
        self._tabs.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        self._tabs.add("Sessions")
        self._tabs.add("Dashboard")

        self._sessions_tab = SessionsTab(self._tabs.tab("Sessions"), self._store)
        self._sessions_tab.pack(fill="both", expand=True)

        self._dashboard_tab = DashboardTab(
            self._tabs.tab("Dashboard"),
            self._store,
            navigate_to_session=self._go_to_session,
        )
        self._dashboard_tab.pack(fill="both", expand=True)

    def _go_to_session(self, session_id: str):
        self._tabs.set("Sessions")
        self._sessions_tab.filter_to(session_id)

    def _manual_refresh(self):
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self._poll()

    def _poll(self):
        if not self.winfo_exists():
            return
        self._watcher.drain()
        sessions = load_all_sessions()
        self._store.update_sessions(sessions)
        current = self._tabs.get()
        if current == "Sessions":
            self._sessions_tab.refresh()
        else:
            self._dashboard_tab.refresh()
        self._poll_id = self.after(_POLL_MS, self._poll)

    def _on_close(self):
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self._watcher.stop()
        self.destroy()
