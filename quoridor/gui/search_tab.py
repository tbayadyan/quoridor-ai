"""Search view tab: replay a search tree step by step, two agents side by side."""

import tkinter as tk
from tkinter import ttk

from ..agents import TreeRecorder, TreeTooBig, fmt, make_agent
from . import help_texts, theme
from .common import (AGENT_NAMES, NAME_TO_KEY, PLAYER_COLORS, AutoWrapLabel, BoardView, Card,
                     HelpPanel, PositionChooser, ScrollableFrame, Worker, fmt_int, fmt_value,
                     make_tree)

MAX_TREE_NODES = 15000
SKIPPED_SHOWN = 12


class TreePane(ttk.Frame):
    """One search tree (a ttk.Treeview) that is filled event by event."""

    def __init__(self, parent, on_select):
        super().__init__(parent)
        self.on_select = on_select
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.title = AutoWrapLabel(self, text="", font=theme.FONT_BOLD)
        self.title.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        frame, self.tree = make_tree(self, ("Turn", "Value", "alpha", "beta", "Note"),
                                     (50, 70, 56, 56, 170), height=14, show_tree=True)
        self.tree.heading("#0", text="Move")
        self.tree.column("#0", width=140, stretch=False)
        for col in ("Turn", "Value", "alpha", "beta"):
            self.tree.column(col, stretch=False)
        self.tree.column("Note", anchor="w", stretch=True)
        self.tree.tag_configure("pruned", foreground="#9a9a9a")
        self.tree.tag_configure("cut", foreground="#c05621")
        self.tree.tag_configure("best", background="#d8f0d8")
        self.tree.tag_configure("iter", foreground="#2b6cb0")
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        frame.grid(row=1, column=0, sticky="nsew")
        xs = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=xs.set)
        xs.grid(row=2, column=0, sticky="ew")
        # fixed height, so the tree above does not jump while the text changes
        self.explain = AutoWrapLabel(self, text="")
        self.explain.grid(row=3, column=0, sticky="new", pady=(6, 0))
        self.rowconfigure(3, minsize=72)
        ttk.Label(self, text="Root moves by value", font=theme.FONT_BOLD).grid(
            row=4, column=0, sticky="w", pady=(6, 2))
        rframe, self.ranked = make_tree(self, ("Move", "Value"), (90, 120), height=4)
        rframe.grid(row=5, column=0, sticky="ew")
        self.events = []
        self.reset()

    # ------------------------------------------------------------------
    def load(self, title, events, result):
        self.title_text = title
        self.events = events
        self.result = result
        self.reset()

    def reset(self):
        self.tree.delete(*self.tree.get_children())
        self.ranked.delete(*self.ranked.get_children())
        self.idx = 0
        self.iid = {}         # recorder node id -> Treeview item id
        self.info = {}        # recorder node id -> details
        self.seq = {}         # Treeview item id -> list of move names from the root
        self.notes = {}       # Treeview item id -> long explanation
        self.root_nid = None
        self.root_values = {}
        self.visited = 0
        self.last_iter = None
        self.explain.configure(text="")
        self._update_title()

    @property
    def done(self):
        return self.idx >= len(self.events)

    def _update_title(self):
        if not self.events:
            self.title.configure(text="")
            return
        total = self.result.nodes if self.result else 0
        self.title.configure(text=f"{getattr(self, 'title_text', '')}: visited "
                                  f"{fmt_int(self.visited)} of {fmt_int(total)} positions")

    def step(self, fast=False):
        """Process one event (a leaf and its exit count as one step)."""
        if self.done:
            return False
        ev = self.events[self.idx]
        self.idx += 1
        text = self._handle(ev, fast)
        if ev[0] == "leaf" and not self.done and self.events[self.idx][0] == "exit":
            self._handle(self.events[self.idx], fast)
            self.idx += 1
        if not fast:
            self.explain.configure(text=text)
            self._update_title()
        if self.done:
            self._finish()
        return True

    def run_all(self):
        while not self.done:
            self.step(fast=True)
        self._update_title()
        self.explain.configure(text="Search finished. The green rows are the line the "
                                    "agent expects: its move, the best reply, and so on.")

    # ------------------------------------------------------------------
    def _handle(self, ev, fast):
        kind = ev[0]
        tree = self.tree
        if kind == "iter":
            _, nid, depth = ev
            if self.last_iter is not None:
                tree.item(self.last_iter, open=False)
            item = tree.insert("", "end", text=f"Depth {depth} search", open=True,
                               values=("", "", "", "", "iterative deepening"), tags=("iter",))
            self.iid[nid] = item
            self.seq[item] = []
            self.last_iter = item
            self.root_values = {}
            self.ranked.delete(*self.ranked.get_children())
            self._focus(item, fast)
            return (f"Iterative deepening: a new search to depth {depth} starts. It tries the "
                    f"best line of the previous search first.")

        if kind == "enter":
            _, nid, parent, name, ply, turn, alpha, beta, seq = ev
            parent_item = self.iid.get(parent, "")
            is_root = name == "root"
            text = "Current position" if is_root else name
            item = tree.insert(parent_item, "end", text=text, open=True,
                               values=(turn, "", fmt(alpha), fmt(beta), ""))
            self.iid[nid] = item
            self.seq[item] = list(seq or [])
            self.info[nid] = {"name": text, "ply": ply, "turn": turn, "alpha": alpha,
                              "beta": beta, "parent": parent, "item": item, "best": None,
                              "leaf": False}
            if is_root:
                self.root_nid = nid
            self.visited += 1
            self._focus(item, fast)
            who = "the AI (MAX)" if turn == "MAX" else "the opponent (MIN)"
            if is_root:
                return "The search starts from the current position. The AI (MAX) is to move."
            bounds = "" if alpha is None else f" Bounds here: alpha = {fmt(alpha)}, beta = {fmt(beta)}."
            return f"Trying {name} ({ply} move(s) deep). Now {who} is to move.{bounds}"

        if kind == "leaf":
            _, nid, value, explanation = ev
            info = self.info[nid]
            info["leaf"] = True
            item = info["item"]
            tree.set(item, "Value", fmt_value(value))
            tree.set(item, "Note", explanation)
            self.notes[item] = explanation
            return f"{info['name']}: the depth limit (or the end of the game) is reached. Score {fmt_value(value)}, because {explanation}."

        if kind == "exit":
            _, nid, value, best_child = ev
            info = self.info[nid]
            info["best"] = best_child
            info["value"] = value
            item = info["item"]
            tree.set(item, "Value", fmt_value(value))
            if info["parent"] == self.root_nid and self.root_nid is not None:
                alpha = info["alpha"]
                exact = alpha is None or value > alpha or alpha == float("-inf")
                self.root_values[info["name"]] = (value, exact)
                self._update_ranked()
            if not info["leaf"] and info["ply"] >= 1:
                tree.item(item, open=False)
            self._focus(item, fast)
            if info["leaf"]:
                return ""
            if nid == self.root_nid:
                best = self.info.get(best_child, {}).get("name", "-")
                return f"Search done: the best move is {best} with score {fmt_value(value)}."
            how = "highest" if info["turn"] == "MAX" else "lowest"
            chooser = "the AI" if info["turn"] == "MAX" else "the opponent"
            return (f"All moves below {info['name']} are done. Its value is {fmt_value(value)}: "
                    f"the {how} value, because {chooser} chooses there.")

        if kind == "prune":
            _, nid, skipped, reason = ev
            info = self.info[nid]
            item = info["item"]
            tree.item(item, tags=("cut",))
            tree.set(item, "Note", "cut-off: rest skipped")
            self.notes[item] = reason
            for name in skipped[:SKIPPED_SHOWN]:
                child = tree.insert(item, "end", text=f"(skipped) {name}", tags=("pruned",),
                                    values=("", "", "", "", "pruned"))
                self.seq[child] = self.seq.get(item, []) + [name]
                self.notes[child] = reason
            if len(skipped) > SKIPPED_SHOWN:
                more = tree.insert(item, "end", text=f"... {len(skipped) - SKIPPED_SHOWN} more",
                                   tags=("pruned",), values=("", "", "", "", "pruned"))
                self.seq[more] = self.seq.get(item, [])
                self.notes[more] = reason
            if not fast:
                tree.item(item, open=True)
            return reason
        return ""

    def _focus(self, item, fast):
        if not fast:
            self.tree.see(item)
            self.tree.selection_set(item)

    def _update_ranked(self):
        self.ranked.delete(*self.ranked.get_children())
        items = sorted(self.root_values.items(),
                       key=lambda kv: (not kv[1][1], -kv[1][0]))
        for name, (value, exact) in items[:20]:
            self.ranked.insert("", "end", values=(name, fmt_value(value, exact)))

    def _finish(self):
        # Highlight the expected line of play (best move, best reply, ...).
        nid = self.root_nid
        while nid is not None and nid in self.info:
            item = self.info[nid]["item"]
            tags = tuple(t for t in self.tree.item(item, "tags") if t != "cut") + ("best",)
            self.tree.item(item, tags=tags, open=True)
            nid = self.info[nid]["best"]

    def _selected(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        item = sel[0]
        if item in self.notes and self.notes[item]:
            self.explain.configure(text=self.notes[item])
        self.on_select(self.seq.get(item, []))


class SearchTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.worker = Worker(app.root)
        self.playing = False
        self.base = None

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=0, minsize=320)
        self.rowconfigure(2, weight=1)

        # ---- setup, in two short rows so it fits narrow windows
        top = Card(self, text="Search setup")
        top.grid(row=0, column=0, columnspan=3, sticky="ew")
        row1 = ttk.Frame(top)
        row1.grid(row=0, column=0, sticky="w")
        ttk.Label(row1, text="Position").pack(side="left")
        self.chooser = PositionChooser(row1, app, default="Start position 5x5", width=30)
        self.chooser.pack(side="left", padx=(6, 0))
        self.chooser.bind_change(self._position_changed)
        ttk.Label(row1, text="Depth").pack(side="left", padx=(16, 0))
        self.depth = tk.IntVar(value=2)
        ttk.Spinbox(row1, from_=1, to=4, width=4, textvariable=self.depth).pack(side="left", padx=(6, 0))
        row2 = ttk.Frame(top)
        row2.grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Label(row2, text="Left").pack(side="left")
        self.left_var = tk.StringVar(value=AGENT_NAMES[0])
        ttk.Combobox(row2, textvariable=self.left_var, values=AGENT_NAMES, width=22,
                     state="readonly").pack(side="left", padx=(6, 0))
        ttk.Label(row2, text="Right").pack(side="left", padx=(16, 0))
        self.right_var = tk.StringVar(value=AGENT_NAMES[1])
        ttk.Combobox(row2, textvariable=self.right_var, values=AGENT_NAMES, width=22,
                     state="readonly").pack(side="left", padx=(6, 0))
        self.build_btn = ttk.Button(top, text="Build search trees", style="Accent.TButton",
                                    command=self.build)
        self.build_btn.grid(row=0, column=1, rowspan=2, sticky="nse", padx=(16, 0))
        top.columnconfigure(1, weight=1)

        # ---- playback
        controls = ttk.Frame(self)
        controls.grid(row=1, column=0, columnspan=3, sticky="ew", pady=8)
        controls.columnconfigure(8, weight=1)
        ttk.Button(controls, text="Restart", command=self.restart).grid(row=0, column=0)
        ttk.Button(controls, text="Step", command=lambda: self.step(1)).grid(row=0, column=1, padx=(6, 0))
        ttk.Button(controls, text="Step x10", command=lambda: self.step(10)).grid(row=0, column=2, padx=(6, 0))
        self.play_btn = ttk.Button(controls, text="Play", command=self.toggle_play)
        self.play_btn.grid(row=0, column=3, padx=(6, 0))
        ttk.Button(controls, text="Show all", command=self.show_all).grid(row=0, column=4, padx=(6, 0))
        ttk.Label(controls, text="Speed").grid(row=0, column=5, padx=(16, 6))
        self.speed = tk.IntVar(value=300)
        ttk.Scale(controls, from_=1000, to=20, variable=self.speed, orient="horizontal",
                  length=140).grid(row=0, column=6)
        self.status = AutoWrapLabel(controls, text="", style="Muted.TLabel")
        self.status.grid(row=0, column=8, sticky="ew", padx=(16, 0))

        # ---- the two trees, each in its own card
        left_card = Card(self, padding=8)
        left_card.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        right_card = Card(self, padding=8)
        right_card.grid(row=2, column=1, sticky="nsew", padx=(0, 8))
        for card in (left_card, right_card):
            card.rowconfigure(0, weight=1)
            card.columnconfigure(0, weight=1)
        self.left = TreePane(left_card, self._show_line)
        self.left.grid(row=0, column=0, sticky="nsew")
        self.right = TreePane(right_card, self._show_line)
        self.right.grid(row=0, column=0, sticky="nsew")

        scroller = ScrollableFrame(self)
        scroller.grid(row=2, column=2, sticky="nsew")
        side = scroller.inner
        side.columnconfigure(0, weight=1)
        side.rowconfigure(0, weight=1, minsize=260)
        self.board = BoardView(side, size=300)
        self.board.show_paths = False
        self.board.grid(row=0, column=0, sticky="nsew")
        self.caption = AutoWrapLabel(side, text="Click a row to see that position.")
        self.caption.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        HelpPanel(side, help_texts.SEARCH, height=10).grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self._position_changed()

    # ------------------------------------------------------------------
    def _position_changed(self):
        self.base = self.chooser.game()
        self.board.markers = []
        self.board.set_game(self.base)
        self.left.load("", [], None)
        self.right.load("", [], None)
        self.status.configure(text="Press 'Build search trees'.")

    def build(self):
        if self.worker.busy:
            return
        self.playing = False
        self.play_btn.configure(text="Play")
        self.base = self.chooser.game()
        if self.base.is_over():
            self.status.configure(text="This game is already over.")
            return
        try:
            depth = max(1, min(4, int(self.depth.get())))
        except (tk.TclError, ValueError):
            depth = 2
            self.depth.set(2)
        keys = (NAME_TO_KEY[self.left_var.get()], NAME_TO_KEY[self.right_var.get()])
        game = self.base.clone()
        self.status.configure(text="Searching...")
        self.build_btn.configure(state="disabled")

        def work():
            out = []
            for key in keys:
                agent = make_agent(key)
                rec = TreeRecorder(max_nodes=MAX_TREE_NODES)
                try:
                    result = agent.choose_move(game, depth=depth, recorder=rec)
                except TreeTooBig:
                    return None
                out.append((agent.name, rec.events, result))
            return out

        self.worker.run(work, self._built)

    def _built(self, out):
        self.build_btn.configure(state="normal")
        if out is None:
            self.status.configure(text=f"The tree has more than {fmt_int(MAX_TREE_NODES)} positions, "
                                       f"too many to show. Use a smaller board or depth.")
            return
        (n1, e1, r1), (n2, e2, r2) = out
        self.left.load(n1, e1, r1)
        self.right.load(n2, e2, r2)
        self.board.markers = []
        self.board.set_game(self.base)
        self.status.configure(text=f"{n1}: {fmt_int(r1.nodes)} positions.  {n2}: "
                                   f"{fmt_int(r2.nodes)} positions.  Press Step.")
        self.step(1)

    def restart(self):
        self.playing = False
        self.play_btn.configure(text="Play")
        self.left.reset()
        self.right.reset()

    def step(self, count=1):
        for _ in range(count):
            moved = self.left.step()
            moved = self.right.step() or moved
            if not moved:
                self.playing = False
                self.play_btn.configure(text="Play")
                break

    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.configure(text="Pause" if self.playing else "Play")
        if self.playing:
            self._tick()

    def _tick(self):
        if not self.playing:
            return
        self.step(1)
        if self.left.done and self.right.done:
            self.playing = False
            self.play_btn.configure(text="Play")
            return
        self.after(max(20, int(self.speed.get())), self._tick)

    def show_all(self):
        self.playing = False
        self.play_btn.configure(text="Play")
        self.left.run_all()
        self.right.run_all()

    def _show_line(self, names):
        """Show the position reached by a list of moves, numbered on the board."""
        if self.base is None:
            return
        g = self.base.clone()
        markers = []
        for i, name in enumerate(names):
            try:
                move = g.parse_move(name)
            except (ValueError, IndexError):
                break
            mover = g.turn
            markers.append((move, PLAYER_COLORS[mover], str(i + 1)))
            if not g.is_legal(move):
                break
            g.apply(move)
        self.board.markers = markers
        self.board.set_game(g)
        if names:
            self.caption.configure(text="Position after: " + ", ".join(
                f"{i + 1}. {n}" for i, n in enumerate(names)))
        else:
            self.caption.configure(text="The starting position of the search.")
