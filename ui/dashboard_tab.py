from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional
import customtkinter as ctk
from core.store import SessionStore
from core.models import Session
from ui.widgets.charts import BarChart, LineChart, fmt_tokens
from ui.sessions_tab import fmt_duration

_PERIODS = {"Day": 1, "Week": 7, "Month": 30}


class _StatCard(ctk.CTkFrame):
    def __init__(self, parent, title: str, **kwargs):
        super().__init__(parent, fg_color="#2b2b2b", corner_radius=8, **kwargs)
        ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=11), text_color="#999999").pack(pady=(10, 2))
        self._var = ctk.StringVar(value="—")
        ctk.CTkLabel(self, textvariable=self._var, font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(0, 10))

    def set(self, value: str):
        self._var.set(value)


class DashboardTab(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        store: SessionStore,
        navigate_to_session: Optional[Callable[[str], None]] = None,
        **kwargs,
    ):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._store = store
        self._navigate = navigate_to_session
        self._period = "Week"
        self._breakdown_rows: list[ctk.CTkFrame] = []
        self._build_ui()

    def _build_ui(self):
        # Period selector
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(top, text="Period:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 8))
        self._period_btns: dict[str, ctk.CTkButton] = {}
        for label in _PERIODS:
            btn = ctk.CTkButton(top, text=label, width=72, height=28,
                                command=lambda l=label: self._set_period(l))
            btn.pack(side="left", padx=3)
            self._period_btns[label] = btn
        self._highlight()

        # Stat cards
        cards = ctk.CTkFrame(self, fg_color="transparent")
        cards.pack(fill="x", padx=8, pady=4)
        self._c_input  = _StatCard(cards, "Total Input Tokens")
        self._c_output = _StatCard(cards, "Total Output Tokens")
        self._c_cache  = _StatCard(cards, "Total Cache Read")
        self._c_active = _StatCard(cards, "Active Sessions")
        for c in (self._c_input, self._c_output, self._c_cache, self._c_active):
            c.pack(side="left", fill="x", expand=True, padx=4)

        # Charts
        charts_row = ctk.CTkFrame(self, fg_color="transparent")
        charts_row.pack(fill="both", expand=True, padx=8, pady=4)
        self._bar = BarChart(charts_row, title="Token Usage by Period")
        self._bar.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._line = LineChart(charts_row, title="Token Trend")
        self._line.pack(side="left", fill="both", expand=True, padx=(4, 0))

        # Session breakdown
        ctk.CTkLabel(self, text="Session Breakdown", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=12, pady=(4, 0))
        self._breakdown = ctk.CTkScrollableFrame(self, fg_color="transparent", height=190)
        self._breakdown.pack(fill="x", padx=8, pady=(2, 8))

        self.refresh()

    def _set_period(self, label: str):
        self._period = label
        self._highlight()
        self.refresh()

    def _highlight(self):
        for label, btn in self._period_btns.items():
            btn.configure(fg_color="#1f6aa5" if label == self._period else "#3b3b3b")

    def refresh(self):
        days = _PERIODS[self._period]
        daily = self._store.get_daily_stats(days=days)
        period_sessions = self._store.get_sessions_for_period(days=days)

        # Stat cards
        total_in    = sum(d.usage.input_tokens              for d in daily)
        total_out   = sum(d.usage.output_tokens             for d in daily)
        total_cache = sum(d.usage.cache_read_input_tokens   for d in daily)
        self._c_input.set(fmt_tokens(total_in))
        self._c_output.set(fmt_tokens(total_out))
        self._c_cache.set(fmt_tokens(total_cache))
        self._c_active.set(str(self._store.get_active_session_count()))

        # Chart data
        if self._period == "Day":
            labels, in_v, out_v, cr_v, cc_v = self._hourly(period_sessions)
        else:
            labels = [d.date[5:] for d in daily]  # MM-DD
            in_v  = [d.usage.input_tokens              for d in daily]
            out_v = [d.usage.output_tokens             for d in daily]
            cr_v  = [d.usage.cache_read_input_tokens   for d in daily]
            cc_v  = [d.usage.cache_creation_input_tokens for d in daily]

        self._bar.update(labels, in_v, out_v, cr_v, cc_v)
        self._line.update(labels, in_v, out_v, cr_v, cc_v)

        # Breakdown table
        for f in self._breakdown_rows:
            f.destroy()
        self._breakdown_rows.clear()

        hdrs   = ["Name",  "Session ID",  "Project Dir",  "Input", "Output", "Cache R", "Cache C", "Msgs", "Duration"]
        widths = [150,      210,           190,            80,      80,       70,        70,        50,     85]

        hdr_row = ctk.CTkFrame(self._breakdown, fg_color="#2b2b2b", corner_radius=4)
        hdr_row.pack(fill="x", pady=(0, 1))
        self._breakdown_rows.append(hdr_row)
        for i, (h, w) in enumerate(zip(hdrs, widths)):
            ctk.CTkLabel(hdr_row, text=h, width=w, anchor="w",
                         font=ctk.CTkFont(size=10, weight="bold")).grid(row=0, column=i, padx=4, pady=2)

        for s in sorted(period_sessions, key=lambda s: s.usage.input_tokens, reverse=True):
            self._add_breakdown_row(s, widths)

    def _hourly(self, sessions: list[Session]):
        buckets: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
        for s in sessions:
            h = s.started_at.astimezone(timezone.utc).hour
            buckets[h][0] += s.usage.input_tokens
            buckets[h][1] += s.usage.output_tokens
            buckets[h][2] += s.usage.cache_read_input_tokens
            buckets[h][3] += s.usage.cache_creation_input_tokens
        hours = sorted(buckets)
        return (
            [f"{h:02d}:00" for h in hours],
            [buckets[h][0] for h in hours],
            [buckets[h][1] for h in hours],
            [buckets[h][2] for h in hours],
            [buckets[h][3] for h in hours],
        )

    def _add_breakdown_row(self, session: Session, widths: list[int]):
        sid_display = session.session_id[:20] + "…" if len(session.session_id) > 20 else session.session_id
        cwd_display = "…" + session.cwd[-26:] if len(session.cwd) > 26 else session.cwd
        cells = [
            (session.display_name,                              "w"),
            (sid_display,                                       "w"),
            (cwd_display,                                       "w"),
            (fmt_tokens(session.usage.input_tokens),            "e"),
            (fmt_tokens(session.usage.output_tokens),           "e"),
            (fmt_tokens(session.usage.cache_read_input_tokens), "e"),
            (fmt_tokens(session.usage.cache_creation_input_tokens), "e"),
            (str(session.message_count),                        "e"),
            (fmt_duration(session.duration_seconds),            "e"),
        ]
        row = ctk.CTkFrame(self._breakdown, fg_color="#1e1e1e", corner_radius=4)
        row.pack(fill="x", pady=1)
        self._breakdown_rows.append(row)
        for i, ((text, anchor), w) in enumerate(zip(cells, widths)):
            ctk.CTkLabel(row, text=text, width=w, anchor=anchor,
                         font=ctk.CTkFont(size=10)).grid(row=0, column=i, padx=4, pady=2)
        if self._navigate:
            row.bind("<Button-1>", lambda e, sid=session.session_id: self._navigate(sid))
            row.configure(cursor="hand2")
