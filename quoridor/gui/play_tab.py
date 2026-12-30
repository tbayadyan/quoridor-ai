"""Play tab: a human plays against one of the three agents."""

import tkinter as tk
from tkinter import ttk

from ..agents import OrderedAlphaBetaAgent, make_agent
from ..game import PLAYER_NAMES, Quoridor
from . import help_texts, theme
from .common import (AGENT_NAMES, NAME_TO_KEY, PLAYER_COLORS, AutoWrapLabel, BoardView, Card,
                     HelpPanel, auto_wrap,
                     ScrollableFrame, SearchSettings, Worker, fmt_int, fmt_value, make_tree)


class _HintLabel(tk.Label):
    """Feedback line ("You played e2.") that takes no space while it is empty."""

    def configure(self, cnf=None, **kw):
        result = super().configure(cnf, **kw)
        if "text" in kw:
            if kw["text"]:
                self.grid()
            else:
                self.grid_remove()
        return result

    config = configure


class PlayTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.worker = Worker(app.root)
        self.game = Quoridor(9)
        self.human = 0
        self.thinking = False
        self.agent = None
        self.generation = 0          # bumps on new game / undo, so stale AI answers are ignored
        self._hover_key = None

        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2, minsize=360)
        self.rowconfigure(0, weight=1)

        self.board = BoardView(self, on_click=self._click, on_hover=self._hover)
        self.board.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        scroller = ScrollableFrame(self)
        scroller.grid(row=0, column=1, rowspan=2, sticky="nsew")
        side = scroller.inner
        side.columnconfigure(0, weight=1)

        # ---- status card at the top: its colour shows the state of the game
        # (blue = your turn, grey = AI thinking, green = you win, red = you lost)
        st = tk.Frame(side, padx=14, pady=12, highlightthickness=1)
        st.grid(row=0, column=0, sticky="ew")
        st.columnconfigure(1, weight=1)
        self.status_card = st
        self.status_icon = tk.Label(st, text="", font=theme.FONT_TITLE, width=2)
        self.status_icon.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 8))
        self.status = tk.Label(st, text="", font=theme.FONT_TITLE, anchor="w", justify="left")
        self.status.grid(row=0, column=1, sticky="ew")
        self.status_desc = tk.Label(st, text="", anchor="w", justify="left")
        self.status_desc.grid(row=1, column=1, sticky="ew")
        self.p_labels = []
        for p in (0, 1):
            lab = tk.Label(st, text="", anchor="w", justify="left", font=theme.FONT_SMALL)
            lab.grid(row=2 + p, column=0, columnspan=2, sticky="ew", pady=(6 if p == 0 else 0, 0))
            self.p_labels.append(lab)
        self.hint = _HintLabel(st, text="", anchor="w", justify="left", font=theme.FONT_SMALL)
        self.hint.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.hint.grid_remove()
        for lab in (self.status, self.status_desc, self.hint):
            auto_wrap(lab)
        self.progress = ttk.Progressbar(st, mode="indeterminate")
        self.progress.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.progress.grid_remove()         # only shown while the AI is thinking

        # ---- under the board: show paths on the left, undo on the right
        opt = ttk.Frame(self)
        opt.grid(row=1, column=0, sticky="ew", padx=(0, 12), pady=(8, 0))
        opt.columnconfigure(1, weight=1)
        self.paths_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Show shortest paths", variable=self.paths_var,
                        command=self._toggle_paths).grid(row=0, column=0, sticky="w")
        ttk.Button(opt, text="\u21b6  Undo my last move", command=self.undo).grid(
            row=0, column=2, sticky="e")
        self._under_board = opt
        # keep these two lined up with the left and right edges of the drawn board
        self.board.canvas.bind("<Configure>", lambda e: self.after_idle(self._align_under_board),
                               add="+")

        # ---- new game
        box = Card(side, text="New game")
        box.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="Board").grid(row=0, column=0, sticky="w", pady=4)
        self.size_var = tk.StringVar(value="9")
        sizes = ttk.Frame(box)
        sizes.grid(row=0, column=1, sticky="w", padx=10, pady=4)
        for n in ("5", "7", "9"):
            ttk.Radiobutton(sizes, text=f"{n}\u00d7{n}", variable=self.size_var, value=n,
                            style="Seg.Toolbutton").pack(side="left")
        ttk.Label(box, text="Opponent").grid(row=1, column=0, sticky="w", pady=4)
        self.agent_var = tk.StringVar(value=AGENT_NAMES[2])
        ttk.Combobox(box, textvariable=self.agent_var, values=AGENT_NAMES, width=24,
                     state="readonly").grid(row=1, column=1, sticky="w", padx=10, pady=4)
        ttk.Label(box, text="Strength").grid(row=2, column=0, sticky="w", pady=4)
        self.settings = SearchSettings(box, depth=2, seconds=1.0, max_depth=5)
        self.settings.grid(row=2, column=1, sticky="w", padx=10, pady=4)
        ttk.Label(box, text="You play").grid(row=3, column=0, sticky="w", pady=4)
        self.side_var = tk.IntVar(value=0)
        chips = ttk.Frame(box)
        chips.grid(row=3, column=1, sticky="w", padx=10, pady=4)
        for value, text, color in ((0, "Blue, moves first", PLAYER_COLORS[0]),
                                   (1, "Red", PLAYER_COLORS[1])):
            dot = theme.dot_image(app.root, color)
            kw = {"image": dot, "compound": "left"} if dot is not None else {}
            ttk.Radiobutton(chips, text=text, variable=self.side_var, value=value,
                            style="Chip.Toolbutton", **kw).pack(side="left", padx=(0, 8))
        ttk.Button(box, text="New game", style="Accent.TButton", command=self.new_game).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        # ---- AI decision
        dec = Card(side, text="AI's last decision")
        dec.grid(row=3, column=0, sticky="nsew", pady=(10, 0))
        dec.columnconfigure(0, weight=1)
        dec.rowconfigure(1, weight=1)
        self.decision = AutoWrapLabel(dec, text="The AI has not moved yet.")
        self.decision.grid(row=0, column=0, sticky="ew")
        frame, self.top_tree = make_tree(dec, ("Move", "Score", "AI path", "Your path"),
                                         (70, 90, 70, 70), height=5)
        frame.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        AutoWrapLabel(dec, text=help_texts.EVAL_SHORT, style="Muted.TLabel",
                      font=theme.FONT_SMALL).grid(row=2, column=0, sticky="ew", pady=(6, 0))
        side.rowconfigure(3, weight=1)

        HelpPanel(side, help_texts.PLAY, height=8).grid(row=4, column=0, sticky="ew", pady=(10, 0))

        self.new_game()

    # ------------------------------------------------------------ game flow
    def new_game(self):
        if self.agent is not None:
            self.agent.cancel()
        self.generation += 1
        self.thinking = False
        self._show_progress(False)
        self.game = Quoridor(int(self.size_var.get()))
        self.human = self.side_var.get()
        self.agent = make_agent(NAME_TO_KEY[self.agent_var.get()])
        self.decision.configure(text=f"Opponent: {self.agent.name} ({self.settings.describe()}).")
        self.top_tree.delete(*self.top_tree.get_children())
        self.refresh()
        if self.game.turn != self.human:
            self.ai_move()

    def refresh(self):
        g = self.game
        self.board.show_paths = self.paths_var.get()
        your_turn = (not g.is_over() and g.turn == self.human and not self.thinking)
        self.board.highlights = g.pawn_moves() if your_turn else []
        self.board.preview = None
        self.board.set_game(g)
        for p in (0, 1):
            who = "you" if p == self.human else "AI"
            self.p_labels[p].configure(
                text=f"\u25cf  {PLAYER_NAMES[p]} ({who}): path {g.distance_to_goal(p)} steps, "
                     f"{g.walls_left[p]} walls left",
                foreground=PLAYER_COLORS[p])
        winner = g.winner()
        self.board.banner = None
        if winner is not None:
            moves = sum(1 for i in range(g.ply) if (i % 2) == winner)
            if winner == self.human:
                state, title = "win", "You win!"
                desc = f"You reached the goal in {moves} moves."
                banner_title = "You win!"
            else:
                state, title = "lose", "You lost"
                desc = f"{self.agent.name} reached its goal in {moves} moves."
                banner_title = f"{self.agent.name} wins"
            self.board.banner = {"symbol": theme.STATUS[state][2], "title": banner_title,
                                 "subtitle": desc, "color": theme.STATUS[state][1],
                                 "button": "Play again", "command": self.new_game}
            self.board.redraw()
        elif self.thinking:
            state, title = "think", f"{self.agent.name} is thinking\u2026"
            desc = f"Searching with {self.settings.describe()}."
        elif your_turn:
            state, title = "turn", "Your turn"
            desc = "Move your pawn or place a wall. Hover a groove to preview a wall."
        else:
            state, title, desc = "idle", "", ""
        self._paint_status(state, title, desc)

    def _paint_status(self, state, title, desc):
        bg, fg, symbol = theme.STATUS[state]
        self.status_card.configure(background=bg, highlightbackground=bg)
        self.status_icon.configure(text=symbol, background=bg, foreground=fg)
        self.status.configure(text=title, background=bg, foreground=fg)
        self.status_desc.configure(text=desc, background=bg, foreground=fg)
        self.hint.configure(background=bg, foreground=theme.MUTED)
        for lab in self.p_labels:
            lab.configure(background=bg)

    def _show_progress(self, on):
        if on:
            self.progress.grid()
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.grid_remove()

    def _click(self, hit):
        g = self.game
        if hit is None or self.thinking or g.is_over() or g.turn != self.human:
            return
        if hit[0] == 'cell':
            move = ('P', hit[1])
            if hit[1] not in g.pawn_moves():
                self.hint.configure(text="You can't move there.")
                return
        else:
            _, kind, anchor = hit
            problem = g.wall_problem(kind, anchor)
            if problem:
                self.hint.configure(text=f"Wall {g.move_name((kind, anchor))} not allowed: {problem}.")
                return
            move = (kind, anchor)
        g.apply(move)
        self.hint.configure(text=f"You played {g.move_name(move)}.")
        self.refresh()
        if not g.is_over():
            self.ai_move()

    def _hover(self, hit):
        g = self.game
        key = None
        preview = None
        text = ""
        if hit and not self.thinking and not g.is_over() and g.turn == self.human:
            if hit[0] == 'wall':
                _, kind, anchor = hit
                problem = g.wall_problem(kind, anchor)
                preview = (kind, anchor, problem is None)
                name = g.move_name((kind, anchor))
                text = f"Wall {name}: click to place." if not problem else f"Wall {name}: not allowed, {problem}."
                key = ('wall', kind, anchor)
            elif hit[1] in g.pawn_moves():
                text = f"Move to {g.cell_name(hit[1])}."
                key = ('cell', hit[1])
        if key != self._hover_key:
            self._hover_key = key
            self.board.preview = preview
            self.board.redraw()
            self.hint.configure(text=text)

    def _align_under_board(self):
        geo = self.board.geo
        if geo is None:
            return
        width = self.board.canvas.winfo_width()
        edge = geo.margin - 2                       # the wooden panel around the board
        left = max(0, int(geo.x0 - edge))
        right = max(0, int(width - (geo.x0 + geo.board + edge)))
        self._under_board.grid_configure(padx=(left, 12 + right))

    def _toggle_paths(self):
        self.board.show_paths = self.paths_var.get()
        self.board.redraw()

    def undo(self):
        g = self.game
        if self.thinking or g.ply == 0:
            return
        self.generation += 1
        g.undo()
        while g.ply > 0 and g.turn != self.human:
            g.undo()
        if g.turn != self.human:        # e.g. the AI moved first and we undid everything
            self.refresh()
            self.ai_move()
            return
        self.hint.configure(text="Move undone.")
        self.refresh()

    # ------------------------------------------------------------ AI
    def ai_move(self):
        self.thinking = True
        self.refresh()
        self._show_progress(True)
        snapshot = self.game.clone()
        agent = self.agent
        kwargs = dict(self.settings.kwargs())
        if "depth" in kwargs:
            kwargs["time_cap"] = 120
        generation = self.generation

        def work():
            result = agent.choose_move(snapshot, **kwargs)
            fallback = False
            if result.move is None:      # fixed-depth search hit the 2-minute cap
                result = OrderedAlphaBetaAgent().choose_move(snapshot, depth=2)
                fallback = True
            return snapshot, result, fallback

        self.worker.run(work, lambda res: self._ai_done(generation, *res))

    def _ai_done(self, generation, snapshot, result, fallback):
        if generation != self.generation:
            return
        self.thinking = False
        self._show_progress(False)
        g = self.game
        g.apply(result.move)
        mode = self.settings.describe()
        text = (f"{self.agent.name} ({mode}) played {g.move_name(result.move)} "
                f"with score {fmt_value(result.value)}.\n"
                f"Reached depth {result.depth}, visited {fmt_int(result.nodes)} positions "
                f"({fmt_int(result.cutoffs)} cut-offs) in {result.time_ms / 1000:.2f} s.")
        if fallback:
            text += "\nThe search was too slow and was stopped; it played a depth-2 move instead."
        self.decision.configure(text=text)
        self.top_tree.delete(*self.top_tree.get_children())
        ai = snapshot.turn
        for rm in result.top_moves(5):
            snapshot.apply(rm.move)
            ai_path = snapshot.distance_to_goal(ai)
            your_path = snapshot.distance_to_goal(1 - ai)
            snapshot.undo()
            self.top_tree.insert("", "end", values=(snapshot.move_name(rm.move),
                                                    fmt_value(rm.value, rm.exact),
                                                    ai_path, your_path))
        self.refresh()
