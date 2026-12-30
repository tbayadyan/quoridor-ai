"""Watch tab: two agents play each other, move by move."""

import tkinter as tk
from tkinter import ttk

from ..agents import make_agent
from ..game import PLAYER_NAMES
from . import help_texts
from .common import (AGENT_NAMES, NAME_TO_KEY, AutoWrapLabel, BoardView, Card, HelpPanel,
                     PositionChooser, ScrollableFrame, SearchSettings, Worker, fmt_int,
                     fmt_value, make_tree)

MAX_PLIES = 200


class WatchTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.worker = Worker(app.root)
        self.running = False
        self.busy = False
        self.generation = 0
        self.agents = [None, None]
        self.totals = None
        self.seen = {}
        self.game = None

        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2, minsize=380)
        self.rowconfigure(0, weight=1)
        self.board = BoardView(self)
        self.board.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        scroller = ScrollableFrame(self)
        scroller.grid(row=0, column=1, sticky="nsew")
        side = scroller.inner
        side.columnconfigure(0, weight=1)

        st = Card(side, text="Status")
        st.grid(row=0, column=0, sticky="ew")
        st.columnconfigure(0, weight=1)
        self.status = AutoWrapLabel(st, text="", style="Status.TLabel")
        self.status.grid(row=0, column=0, sticky="ew")
        self.summary = AutoWrapLabel(st, text="")
        self.summary.grid(row=1, column=0, sticky="ew", pady=(4, 0))

        box = Card(side, text="Match")
        box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="Start from").grid(row=0, column=0, sticky="w", pady=2)
        self.chooser = PositionChooser(box, app, default="Start position 7x7", width=28)
        self.chooser.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        self.chooser.bind_change(self.reset)
        self.agent_vars = []
        for p in (0, 1):
            ttk.Label(box, text=f"{PLAYER_NAMES[p]} ({'blue' if p == 0 else 'red'})").grid(
                row=1 + p, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=AGENT_NAMES[0] if p == 0 else AGENT_NAMES[2])
            cb = ttk.Combobox(box, textvariable=var, values=AGENT_NAMES, width=24, state="readonly")
            cb.grid(row=1 + p, column=1, sticky="w", padx=6, pady=2)
            cb.bind("<<ComboboxSelected>>", lambda e: self.reset())
            self.agent_vars.append(var)
        ttk.Label(box, text="Both agents use").grid(row=3, column=0, sticky="nw", pady=2)
        self.settings = SearchSettings(box, depth=2, seconds=1.0, max_depth=5)
        self.settings.mode.set("time")
        self.settings.grid(row=3, column=1, sticky="w", padx=6, pady=2)
        ttk.Label(box, text="Pause between moves").grid(row=4, column=0, sticky="w", pady=2)
        self.delay = tk.IntVar(value=600)
        ttk.Scale(box, from_=0, to=2000, variable=self.delay, orient="horizontal").grid(
            row=4, column=1, sticky="ew", padx=6, pady=2)

        buttons = ttk.Frame(box)
        buttons.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.start_btn = ttk.Button(buttons, text="Start", style="Accent.TButton", command=self.toggle)
        self.start_btn.pack(side="left", expand=True, fill="x")
        ttk.Button(buttons, text="Step (one move)", command=self.step).pack(side="left", expand=True, fill="x", padx=6)
        ttk.Button(buttons, text="Reset", command=self.reset).pack(side="left", expand=True, fill="x")

        log = Card(side, text="Moves")
        log.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        log.columnconfigure(0, weight=1)
        log.rowconfigure(0, weight=1)
        frame, self.log = make_tree(log, ("#", "Player", "Move", "Score", "Depth", "Nodes", "Time ms"),
                                    (34, 60, 54, 70, 46, 70, 64), height=8)
        frame.grid(row=0, column=0, sticky="nsew")
        side.rowconfigure(2, weight=1)

        HelpPanel(side, help_texts.WATCH, height=6).grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.reset()

    # ------------------------------------------------------------
    def reset(self):
        for a in self.agents:
            if a is not None:
                a.cancel()
        self.generation += 1
        self.running = False
        self.busy = False
        self.start_btn.configure(text="Start")
        self.game = self.chooser.game()
        self.agents = [make_agent(NAME_TO_KEY[v.get()]) for v in self.agent_vars]
        self.totals = [{"moves": 0, "nodes": 0, "depth": 0, "time": 0.0} for _ in (0, 1)]
        self.seen = {}
        self.log.delete(*self.log.get_children())
        self.status.configure(text="Press Start or Step.")
        self.refresh()

    def refresh(self):
        self.board.set_game(self.game)
        lines = []
        for p in (0, 1):
            t = self.totals[p]
            m = max(1, t["moves"])
            lines.append(f"{PLAYER_NAMES[p]} - {self.agents[p].name}: path "
                         f"{self.game.distance_to_goal(p)}, walls {self.game.walls_left[p]}; "
                         f"avg depth {t['depth'] / m:.1f}, avg {fmt_int(int(t['nodes'] / m))} "
                         f"nodes, avg {t['time'] / m:.0f} ms per move")
        self.summary.configure(text="\n".join(lines))

    def toggle(self):
        if self.game_finished():
            return
        self.running = not self.running
        self.start_btn.configure(text="Pause" if self.running else "Start")
        if self.running:
            self._next()

    def step(self):
        if self.running:
            self.toggle()
        if not self.busy and not self.game_finished():
            self._think()

    def game_finished(self):
        if self.game.is_over():
            return True
        return self._draw_reason() is not None

    def _draw_reason(self):
        if self.game.ply >= MAX_PLIES:
            return f"Draw: {MAX_PLIES} moves without a winner."
        if max(self.seen.values(), default=0) >= 3:
            return "Draw: the same position appeared three times."
        return None

    def _next(self):
        if self.running and not self.busy and not self.game_finished():
            self._think()

    def _think(self):
        self.busy = True
        side = self.game.turn
        agent = self.agents[side]
        snapshot = self.game.clone()
        kwargs = dict(self.settings.kwargs())
        if "depth" in kwargs:
            kwargs["time_cap"] = 120
        kwargs["tie_seed"] = snapshot.ply
        generation = self.generation
        self.status.configure(text=f"{PLAYER_NAMES[side]} ({agent.name}) is thinking...")
        self.worker.run(lambda: agent.choose_move(snapshot, **kwargs),
                        lambda result: self._done(generation, side, result))

    def _done(self, generation, side, result):
        if generation != self.generation:
            return
        self.busy = False
        g = self.game
        if result.move is None:
            self.status.configure(text="The search was stopped (too slow). Use a time limit.")
            self.running = False
            self.start_btn.configure(text="Start")
            return
        name = g.move_name(result.move)
        g.apply(result.move)
        key = g.key()
        self.seen[key] = self.seen.get(key, 0) + 1
        t = self.totals[side]
        t["moves"] += 1
        t["nodes"] += result.nodes
        t["depth"] += result.depth
        t["time"] += result.time_ms
        self.log.insert("", "end", values=(g.ply, PLAYER_NAMES[side][-1], name,
                                           fmt_value(result.value), result.depth,
                                           fmt_int(result.nodes), f"{result.time_ms:.0f}"))
        children = self.log.get_children()
        if children:
            self.log.see(children[-1])
        self.refresh()
        winner = g.winner()
        if winner is not None:
            self.status.configure(text=f"{PLAYER_NAMES[winner]} ({self.agents[winner].name}) wins "
                                       f"after {g.ply} moves.")
        elif self._draw_reason():
            self.status.configure(text=self._draw_reason())
        else:
            self.status.configure(text=f"{PLAYER_NAMES[side]} played {name}.")
        if self.game_finished():
            self.running = False
            self.start_btn.configure(text="Start")
        elif self.running:
            self.after(max(0, int(self.delay.get())), self._next)
