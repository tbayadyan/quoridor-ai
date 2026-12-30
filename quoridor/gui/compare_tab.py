"""Compare tab: run all three agents on the same position and compare metrics."""

import tkinter as tk
from tkinter import ttk

from ..agents import AGENTS
from . import help_texts
from .common import (AGENT_COLORS, AGENT_KEYS, AutoWrapLabel, BarChart, BoardView, Card,
                     HelpPanel, PositionChooser, ScrollableFrame, SearchSettings, Worker,
                     col_id, fmt_int, fmt_value, make_tree)

TIME_CAP = 120


class CompareTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.worker = Worker(app.root)
        self.results = {}
        self.current = None
        self.cancelled = False
        self.game = None

        self.columnconfigure(0, weight=2)
        self.columnconfigure(1, weight=3, minsize=440)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.board = BoardView(left)
        self.board.grid(row=0, column=0, sticky="nsew")
        legend = ttk.Frame(left)
        legend.grid(row=1, column=0, pady=(6, 0))
        for key in AGENT_KEYS:
            tk.Label(legend, text="   ", bg=AGENT_COLORS[key]).pack(side="left", padx=(12, 4))
            ttk.Label(legend, text=f"{AGENTS[key].short} = {AGENTS[key].name}").pack(side="left")

        scroller = ScrollableFrame(self)
        scroller.grid(row=0, column=1, sticky="nsew")
        side = scroller.inner
        side.columnconfigure(0, weight=1)

        box = Card(side, text="Setup")
        box.grid(row=0, column=0, sticky="ew")
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="Position").grid(row=0, column=0, sticky="w", pady=2)
        self.chooser = PositionChooser(box, app, default="Start position 7x7")
        self.chooser.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        self.chooser.bind_change(self.load_position)
        ttk.Label(box, text="Search").grid(row=1, column=0, sticky="nw", pady=2)
        self.settings = SearchSettings(box, depth=2, seconds=1.0, max_depth=5)
        self.settings.grid(row=1, column=1, sticky="w", padx=6, pady=2)
        row = ttk.Frame(box)
        row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.run_btn = ttk.Button(row, text="Run all three agents", style="Accent.TButton",
                                  command=self.run)
        self.run_btn.pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Cancel", command=self.cancel).pack(side="left", padx=(6, 0))
        self.progress = ttk.Label(box, text="", style="Muted.TLabel")
        self.progress.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))

        res = Card(side, text="Results")
        res.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        res.columnconfigure(0, weight=1)
        cols = ("Agent", "Move", "Score", "Nodes", "Leaf evals", "Cut-offs", "Time ms", "Depth", "Pruning %")
        frame, self.table = make_tree(res, cols, (170, 60, 80, 80, 86, 80, 76, 60, 90), height=3)
        frame.grid(row=0, column=0, sticky="ew")
        for col in cols:      # keep headings readable; scroll sideways instead
            self.table.column(col_id(col), stretch=False)
        xs = ttk.Scrollbar(res, orient="horizontal", command=self.table.xview)
        self.table.configure(xscrollcommand=xs.set)
        xs.grid(row=1, column=0, sticky="ew")
        for key in AGENT_KEYS:
            self.table.tag_configure(key, foreground=AGENT_COLORS[key])
        self.verdict = AutoWrapLabel(res, text="")
        self.verdict.grid(row=2, column=0, sticky="ew", pady=(6, 0))

        chart_box = Card(side, text="Chart")
        chart_box.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        chart_box.columnconfigure(0, weight=1)
        chart_box.rowconfigure(0, weight=1)
        # The chart starts small and grows into any free space, so the column
        # never needs a scrollbar. The metric menu sits in the chart's corner
        # (where its title would be) instead of taking a row of its own.
        self.chart = BarChart(chart_box, height=130)
        self.chart.grid(row=0, column=0, sticky="nsew")
        self.metric = tk.StringVar(value="Positions visited")
        cb = ttk.Combobox(chart_box, textvariable=self.metric, state="readonly", width=17,
                          values=("Positions visited", "Time (ms)", "Depth reached"))
        cb.place(in_=self.chart.canvas, x=8, y=5)
        cb.bind("<<ComboboxSelected>>", lambda e: self.draw_chart())
        side.rowconfigure(2, weight=1)

        HelpPanel(side, help_texts.COMPARE, height=6).grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.load_position()

    # ------------------------------------------------------------
    def load_position(self):
        self.game = self.chooser.game()
        self.results = {}
        self.board.markers = []
        self.board.set_game(self.game)
        self.table.delete(*self.table.get_children())
        self.verdict.configure(text=f"{len(self.game.legal_moves())} legal moves for "
                                    f"{'Player 1' if self.game.turn == 0 else 'Player 2'} in this position.")
        self.chart.clear("Run the agents to see the chart.")

    def run(self):
        if self.worker.busy:
            return
        self.load_position()
        if self.game.is_over():
            self.verdict.configure(text="This game is already over.")
            return
        self.cancelled = False
        kwargs = dict(self.settings.kwargs())
        if "depth" in kwargs:
            kwargs["time_cap"] = TIME_CAP
        snapshot = self.game.clone()
        self.run_btn.configure(state="disabled")

        def work():
            for key in AGENT_KEYS:
                if self.cancelled:
                    break
                agent = AGENTS[key]()
                self.current = agent
                self.worker.post(self.progress.configure, {"text": f"{agent.name} is searching..."})
                result = agent.choose_move(snapshot, **kwargs)
                self.worker.post(self._show_result, key, result)
            self.current = None

        self.worker.run(work, lambda _: self._finished())

    def cancel(self):
        self.cancelled = True
        if self.current is not None:
            self.current.cancel()

    def _finished(self):
        self.run_btn.configure(state="normal")
        self.progress.configure(text="Cancelled." if self.cancelled else "Done.")
        self._write_verdict()

    def _show_result(self, key, result):
        self.results[key] = result
        mm = self.results.get("minimax")
        pruning = ""
        if mm is not None and not mm.stopped and not result.stopped and "depth" in self.settings.kwargs():
            pruning = f"{(1 - result.nodes / mm.nodes) * 100:.1f}"
        move = self.game.move_name(result.move) if result.move else "-"
        score = fmt_value(result.value) if not result.stopped else f"stopped after {TIME_CAP} s"
        self.table.insert("", "end", tags=(key,), values=(
            result.agent, move, score, fmt_int(result.nodes), fmt_int(result.leaves),
            fmt_int(result.cutoffs), f"{result.time_ms:.1f}", result.depth, pruning))
        self.board.markers = [(r.move, AGENT_COLORS[k], AGENTS[k].short)
                              for k, r in self.results.items() if r.move is not None]
        self.board.redraw()
        self.draw_chart()

    def _write_verdict(self):
        r = self.results
        mm, ab, od = r.get("minimax"), r.get("alphabeta"), r.get("ordered")
        g = self.game
        lines = []
        fixed = "depth" in self.settings.kwargs()
        if fixed and mm and ab and not mm.stopped and not ab.stopped:
            if mm.move == ab.move and mm.value == ab.value:
                lines.append(f"Minimax and alpha-beta chose the same move ({g.move_name(mm.move)}) "
                             f"and score, as they must at the same depth.")
            else:
                lines.append("WARNING: minimax and alpha-beta disagree. At the same depth this "
                             "should never happen.")
            visited = (f"Positions visited: minimax {fmt_int(mm.nodes)}, alpha-beta "
                       f"{fmt_int(ab.nodes)} ({(1 - ab.nodes / mm.nodes) * 100:.0f}% fewer)")
            if od and not od.stopped:
                visited += (f", with ordering {fmt_int(od.nodes)} "
                            f"({(1 - od.nodes / mm.nodes) * 100:.0f}% fewer, all {od.depth} rounds)")
            lines.append(visited + ".")
            if od and not od.stopped:
                if od.value == mm.value and od.move != mm.move:
                    lines.append(f"Ordering picked another, equally good move ({g.move_name(od.move)}).")
                if od.nodes > ab.nodes:
                    lines.append("Ordering cost more here: on a small position its extra shallow "
                                 "rounds outweigh what the better order saves.")
        elif fixed and mm and mm.stopped:
            lines.append(f"Minimax did not finish within {TIME_CAP} s: this is exactly the "
                         f"problem alpha-beta pruning solves.")
        elif not fixed and r:
            parts = [f"{res.agent} reached depth {res.depth}" for res in r.values()]
            lines.append(f"With {self.settings.describe()}: " + ", ".join(parts) + ".")
            lines.append("Faster pruning turns into a deeper search in the same time.")
        self.verdict.configure(text="\n".join(lines))

    def draw_chart(self):
        if not self.results:
            return
        metric = self.metric.get()
        keys = [k for k in AGENT_KEYS if k in self.results]
        if metric == "Positions visited":
            vals = [self.results[k].nodes for k in keys]
            log, unit = True, "positions"
        elif metric == "Time (ms)":
            vals = [self.results[k].time_ms for k in keys]
            log, unit = True, "ms"
        else:
            vals = [self.results[k].depth for k in keys]
            log, unit = False, "plies"
        # one group with one bar per agent, so each bar gets its agent's colour
        self.chart.show("", [""], [AGENTS[k].name for k in keys], [vals],
                        [AGENT_COLORS[k] for k in keys], log=log, unit=unit)
