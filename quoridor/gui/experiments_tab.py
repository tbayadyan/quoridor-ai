"""Experiments tab: batch runs on the shared test positions and AI-vs-AI games."""

import csv
import os
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..agents import AGENTS
from ..experiments import (PRESETS, RESULTS_DIR, run_games, run_positions, summarize_games,
                           summarize_positions, write_csv)
from . import help_texts, theme
from .common import (AGENT_COLORS, AGENT_KEYS, AutoWrapLabel, BarChart, Card, HelpPanel,
                     Worker, make_tree)

CHART_METRICS = (
    "Avg positions visited (fixed depth)",
    "Median decision time ms (fixed depth)",
    "Avg pruning % vs minimax (fixed depth)",
    "Avg depth reached (time limit)",
    "Win rate % (games)",
)


def _measurers():
    """Functions giving the pixel width of table text and heading text."""
    try:
        from tkinter import font as tkfont
        body = tkfont.nametofont("TkDefaultFont")
        head = tkfont.nametofont(theme.FONT_BOLD)
        return body.measure, head.measure
    except Exception:           # no real Tk fonts (test suite): estimate
        return (lambda s: 8 * len(s)), (lambda s: 9 * len(s))


class ExperimentsTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.worker = Worker(app.root)
        self.stop_event = None
        self.started = None
        self.raw_positions = []
        self.raw_games = []
        self.sum_positions = []
        self.sum_games = []

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top = ttk.Frame(self)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(3, weight=1)

        setup = Card(top, text="Settings")
        setup.grid(row=0, column=0, sticky="nsw")
        self.preset = tk.StringVar(value="quick")
        ttk.Radiobutton(setup, text="Quick (a few minutes)", variable=self.preset, value="quick",
                        command=self._apply_preset).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(setup, text="Full, as in the report (long)", variable=self.preset,
                        value="full", command=self._apply_preset).grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(setup, text="Board sizes").grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.size_vars = {}
        for i, n in enumerate((5, 7, 9)):
            var = tk.BooleanVar(value=n != 9)
            ttk.Checkbutton(setup, text=f"{n}x{n}", variable=var).grid(row=2, column=1 + i, sticky="w", pady=(4, 0))
            self.size_vars[n] = var
        self.do_positions = tk.BooleanVar(value=True)
        self.do_games = tk.BooleanVar(value=True)
        ttk.Checkbutton(setup, text="Test positions (fixed depth + time limit)",
                        variable=self.do_positions).grid(row=3, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(setup, text="AI-vs-AI games", variable=self.do_games).grid(
            row=4, column=0, columnspan=4, sticky="w")
        ttk.Label(setup, text="Seconds per move in games").grid(row=5, column=0, columnspan=2, sticky="w")
        self.game_time = tk.DoubleVar(value=PRESETS["quick"]["game_time"])
        ttk.Spinbox(setup, from_=0.1, to=10, increment=0.1, width=6,
                    textvariable=self.game_time).grid(row=5, column=2, columnspan=2, sticky="w")

        run = Card(top, text="Run")
        run.grid(row=0, column=1, sticky="nsew", padx=10)
        run.columnconfigure(0, weight=1)
        self.run_btn = ttk.Button(run, text="Run experiments", style="Accent.TButton",
                                  command=self.run)
        self.run_btn.grid(row=0, column=0, sticky="ew")
        ttk.Button(run, text="Stop", command=self.stop).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(run, text="Save CSV files...", command=self.save).grid(row=0, column=2, sticky="ew")
        self.bar = ttk.Progressbar(run, length=300, mode="determinate")
        self.bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        self.progress = AutoWrapLabel(run, text="Not started.")
        self.progress.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.elapsed = ttk.Label(run, text="", style="Muted.TLabel")
        self.elapsed.grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Button(run, text="Load saved results (full run)", command=self.load_saved).grid(
            row=4, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        HelpPanel(top, help_texts.EXPERIMENTS, height=7).grid(row=0, column=3, sticky="new")

        # ---- results
        bottom = ttk.Frame(self)
        bottom.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        # fixed 3:2 split: wide tables scroll sideways instead of pushing the chart away
        bottom.columnconfigure(0, weight=3, uniform="results")
        bottom.columnconfigure(1, weight=2, uniform="results")
        bottom.rowconfigure(0, weight=1)

        self.tables = ttk.Notebook(bottom)
        self.tables.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        pframe = ttk.Frame(self.tables)
        gframe = ttk.Frame(self.tables)
        self.tables.add(pframe, text="Test positions: summary")
        self.tables.add(gframe, text="Games: summary")
        for f in (pframe, gframe):
            f.rowconfigure(0, weight=1)
            f.columnconfigure(0, weight=1)
        frame, self.ptable = make_tree(pframe, ("(no results yet)",), (300,), height=12)
        frame.grid(row=0, column=0, sticky="nsew")
        xs = ttk.Scrollbar(pframe, orient="horizontal", command=self.ptable.xview)
        self.ptable.configure(xscrollcommand=xs.set)
        xs.grid(row=1, column=0, sticky="ew")
        frame, self.gtable = make_tree(gframe, ("(no results yet)",), (300,), height=12)
        frame.grid(row=0, column=0, sticky="nsew")
        gxs = ttk.Scrollbar(gframe, orient="horizontal", command=self.gtable.xview)
        self.gtable.configure(xscrollcommand=gxs.set)
        gxs.grid(row=1, column=0, sticky="ew")

        chart_box = Card(bottom, text="Chart")
        chart_box.grid(row=0, column=1, sticky="nsew")
        chart_box.columnconfigure(1, weight=1)
        chart_box.rowconfigure(2, weight=1)
        ttk.Label(chart_box, text="Board").grid(row=0, column=0, sticky="w")
        self.chart_size = tk.StringVar(value="5")
        cb = ttk.Combobox(chart_box, textvariable=self.chart_size, values=("5", "7", "9"),
                          width=5, state="readonly")
        cb.grid(row=0, column=1, sticky="w", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.draw_chart())
        ttk.Label(chart_box, text="Metric").grid(row=1, column=0, sticky="w")
        self.chart_metric = tk.StringVar(value=CHART_METRICS[0])
        cb2 = ttk.Combobox(chart_box, textvariable=self.chart_metric, values=CHART_METRICS,
                           width=36, state="readonly")
        cb2.grid(row=1, column=1, sticky="w", padx=4)
        cb2.bind("<<ComboboxSelected>>", lambda e: self.draw_chart())
        self.chart = BarChart(chart_box, height=240)
        self.chart.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(4, 0))
        self.chart.clear("Run the experiments to see charts.")

    # ------------------------------------------------------------------
    def _apply_preset(self):
        p = PRESETS[self.preset.get()]
        for n, var in self.size_vars.items():
            var.set(n in p["sizes"])
        self.game_time.set(p["game_time"])

    def _settings(self):
        s = dict(PRESETS[self.preset.get()])
        s["sizes"] = tuple(n for n, v in self.size_vars.items() if v.get())
        try:
            s["game_time"] = max(0.05, float(self.game_time.get()))
        except (tk.TclError, ValueError):
            pass
        return s

    def run(self):
        if self.worker.busy:
            return
        settings = self._settings()
        if not settings["sizes"]:
            messagebox.showinfo("Experiments", "Choose at least one board size.")
            return
        if not (self.do_positions.get() or self.do_games.get()):
            messagebox.showinfo("Experiments", "Choose at least one kind of experiment.")
            return
        self.stop_event = threading.Event()
        stop = self.stop_event
        do_pos, do_games = self.do_positions.get(), self.do_games.get()
        self.run_btn.configure(state="disabled")
        self.started = time.time()
        self._tick_clock()

        def progress(stage):
            def cb(i, n, text):
                self.worker.post(self._progress, stage, i, n, text)
            return cb

        def work():
            pos_rows = run_positions(settings, progress=progress("Positions"), stop_event=stop) if do_pos else []
            game_rows = []
            if do_games and not stop.is_set():
                game_rows = run_games(settings, progress=progress("Games"), stop_event=stop)
            return pos_rows, game_rows

        self.worker.run(work, self._done)

    def stop(self):
        if self.stop_event is not None:
            self.stop_event.set()
            self.progress.configure(text="Stopping after the current search...")

    def _tick_clock(self):
        if self.started is None:
            return
        secs = int(time.time() - self.started)
        self.elapsed.configure(text=f"Elapsed: {secs // 60} min {secs % 60:02d} s")
        self.after(1000, self._tick_clock)

    def _progress(self, stage, i, n, text):
        self.bar.configure(maximum=n, value=i)
        self.progress.configure(text=f"{stage} {i}/{n}: {text}")

    def _done(self, result):
        pos_rows, game_rows = result
        self.started = None
        self.run_btn.configure(state="normal")
        stopped = self.stop_event is not None and self.stop_event.is_set()
        self.progress.configure(text=("Stopped. " if stopped else "Finished. ") +
                                f"{len(pos_rows)} search results, {len(game_rows)} games.")
        self._show(pos_rows, game_rows)

    def load_saved(self):
        """Show the results of the full run that are saved in results/ (no searching).

        The full run takes 1-2 hours, so this is the way to show it in a demo.
        """
        if self.worker.busy:
            return
        pos_rows = _read_csv(os.path.join(RESULTS_DIR, "positions_raw.csv"))
        game_rows = _read_csv(os.path.join(RESULTS_DIR, "games_raw.csv"))
        if not (pos_rows or game_rows):
            messagebox.showinfo("Load", "No saved results found in the results folder. "
                                        "Run  python run_experiments.py  first.")
            return
        self.progress.configure(text=f"Loaded the saved full run: {len(pos_rows)} search results, "
                                     f"{len(game_rows)} games.")
        self._show(pos_rows, game_rows)

    def _show(self, pos_rows, game_rows):
        self.raw_positions, self.raw_games = pos_rows, game_rows
        self.sum_positions = summarize_positions(pos_rows) if pos_rows else []
        self.sum_games = summarize_games(game_rows) if game_rows else []
        self._fill(self.ptable, self.sum_positions)
        self._fill(self.gtable, self.sum_games)
        sizes = sorted({r["size"] for r in self.sum_positions + self.sum_games})
        if sizes and int(self.chart_size.get()) not in sizes:
            self.chart_size.set(str(sizes[0]))
        self.draw_chart()

    @staticmethod
    def _fill(table, rows):
        table.delete(*table.get_children())
        if not rows:
            return
        cols = list(rows[0].keys())
        table.configure(columns=cols)
        body, head = _measurers()
        for c in cols:
            title = c.replace("_", " ")
            table.heading(c, text=title)
            # wide enough for the heading and for the longest value in the column
            widest = max([head(title)] + [body(str(r.get(c, ""))) for r in rows])
            table.column(c, width=max(60, widest + 24), anchor="center", stretch=False)
        for r in rows:
            table.insert("", "end", values=[r.get(c, "") for c in cols])

    def save(self):
        if not (self.raw_positions or self.raw_games):
            messagebox.showinfo("Save", "There are no results to save yet.")
            return
        folder = filedialog.askdirectory(title="Folder for the CSV files")
        if not folder:
            return
        written = []
        if self.raw_positions:
            written.append(write_csv(self.raw_positions, os.path.join(folder, "positions_raw.csv")))
            written.append(write_csv(self.sum_positions, os.path.join(folder, "positions_summary.csv")))
        if self.raw_games:
            written.append(write_csv(self.raw_games, os.path.join(folder, "games_raw.csv")))
            written.append(write_csv(self.sum_games, os.path.join(folder, "games_summary.csv")))
        messagebox.showinfo("Save", "Saved:\n" + "\n".join(written))

    def draw_chart(self):
        size = int(self.chart_size.get())
        metric = self.chart_metric.get()
        names = [AGENTS[k].name for k in AGENT_KEYS]
        colors = [AGENT_COLORS[k] for k in AGENT_KEYS]
        if metric.endswith("(games)"):
            rows = [r for r in self.sum_games if r["size"] == size]
            if not rows:
                self.chart.clear("No game results for this board size.")
                return
            by = {r["agent"]: r["win_rate_pct"] for r in rows}
            self.chart.show(f"{metric}, {size}x{size}", [""], names,
                            [[by.get(n) for n in names]], colors, log=False, unit="%")
            return
        mode = "time" if "time limit" in metric else "depth"
        rows = [r for r in self.sum_positions if r["size"] == size and r["mode"] == mode]
        if not rows:
            self.chart.clear("No results for this board size.")
            return
        field, log, unit = {
            CHART_METRICS[0]: ("avg_nodes", True, "positions"),
            CHART_METRICS[1]: ("median_time_ms", True, "ms"),
            CHART_METRICS[2]: ("avg_pruning_pct", False, "%"),
            CHART_METRICS[3]: ("avg_depth_reached", False, "plies"),
        }[metric]
        settings = sorted({r["setting"] for r in rows})
        groups = [f"depth {s}" if mode == "depth" else f"{s:g} s" for s in settings]
        values = []
        for s in settings:
            by = {r["agent"]: r[field] for r in rows if r["setting"] == s}
            values.append([by.get(n) if by.get(n, "") != "" else None for n in names])
        self.chart.show(f"{metric}, {size}x{size}", groups, names, values, colors, log=log, unit=unit)


def _read_csv(path):
    """Read a results CSV back, turning number columns into numbers again."""
    if not os.path.exists(path):
        return []

    def number(text):
        for kind in (int, float):
            try:
                return kind(text)
            except ValueError:
                pass
        return text         # names, moves and empty cells stay text

    with open(path, encoding="utf-8") as f:
        return [{k: number(v) for k, v in row.items()} for row in csv.DictReader(f)]
