"""Shared interface pieces: board drawing, background worker, chart, help panel."""

import math
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk

from ..agents import AGENTS
from .geometry import BoardGeometry
from . import help_texts, theme

# ---------------------------------------------------------------- colors
PLAYER_COLORS = ("#2b6cb0", "#c53030")          # Player 1 blue, Player 2 red
PLAYER_LIGHT = ("#90b4e0", "#e8a0a0")
WALL_COLORS = ("#1f4e85", "#8f2424")
AGENT_COLORS = {"minimax": "#6b46c1", "alphabeta": "#2f855a", "ordered": "#c05621"}
AGENT_KEYS = ("minimax", "alphabeta", "ordered")
AGENT_NAMES = [AGENTS[k].name for k in AGENT_KEYS]
NAME_TO_KEY = {AGENTS[k].name: k for k in AGENT_KEYS}

BOARD_BG = "#5c4632"
SQUARE = "#ead9bd"
SQUARE_GOAL = ("#d5e3f3", "#f3d9d9")        # tint of the row each player is heading to
GROOVE = "#7a5f45"
LEGAL_DOT = "#3c7d3c"
OK_PREVIEW = "#38a169"
BAD_PREVIEW = "#e53e3e"


def fmt_value(v, exact=True):
    from ..evaluation import format_value
    if v is None or v == "":
        return ""
    text = format_value(v)
    return text if exact else f"<= {text}"


def fmt_int(n):
    return f"{n:,}"


# ---------------------------------------------------------------- board
class BoardView:
    """Draws a Quoridor position on a canvas that resizes with the window.

    Optional callbacks: on_click(hit), on_hover(hit) where hit is the result
    of BoardGeometry.hit_test, i.e. ('cell', c) / ('wall', kind, anchor) / None.
    """

    def __init__(self, parent, size=520, on_click=None, on_hover=None):
        self.canvas = tk.Canvas(parent, width=size, height=size, bg=theme.BG,
                                highlightthickness=0)
        self.game = None
        self.geo = None
        self.on_click = on_click
        self.on_hover = on_hover
        self.show_paths = True
        self.highlights = []        # cells with a "legal move" dot
        self.preview = None         # (kind, anchor, ok)
        self.markers = []           # [(move, color, label)]
        self.prefer = 'H'           # orientation used at a groove crossing
        # message drawn over the board (e.g. at the end of a game):
        # {"symbol", "title", "subtitle", "color", "button", "command"} or None
        self.banner = None
        self._banner_btn = None
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", self._leave)

    # layout helpers so callers can pack/grid the board
    def grid(self, **kw):
        self.canvas.grid(**kw)

    def pack(self, **kw):
        self.canvas.pack(**kw)

    def set_game(self, game):
        self.game = game
        self.redraw()

    def _hit(self, event):
        if self.geo is None or self.game is None:
            return None
        return self.geo.hit_test(event.x, event.y, self.prefer)

    def _click(self, event):
        if self.on_click:
            self.on_click(self._hit(event))

    def _motion(self, event):
        if self.on_hover:
            self.on_hover(self._hit(event))

    def _leave(self, _event):
        if self.on_hover:
            self.on_hover(None)

    # drawing ----------------------------------------------------------
    def redraw(self):
        c = self.canvas
        c.delete("all")
        if self.game is None:
            if self._banner_btn is not None:
                self._banner_btn.place_forget()
            return
        g = self.game
        w = max(c.winfo_width(), 50)
        h = max(c.winfo_height(), 50)
        geo = self.geo = BoardGeometry(g.N, w, h)
        font_size = max(8, int(geo.s * 0.22))

        # wooden panel behind the board and its coordinate labels
        m = geo.margin - 2
        c.create_rectangle(geo.x0 - m, geo.y0 - m, geo.x0 + geo.board + m,
                           geo.y0 + geo.board + m, fill=BOARD_BG, outline="")

        # frame and grooves
        pad = geo.g
        c.create_rectangle(geo.x0 - pad, geo.y0 - pad, geo.x0 + geo.board + pad,
                           geo.y0 + geo.board + pad, fill=GROOVE, outline="")
        for cell in range(g.N * g.N):
            r = cell // g.N
            fill = SQUARE
            if r == 0:
                fill = SQUARE_GOAL[0]
            elif r == g.N - 1:
                fill = SQUARE_GOAL[1]
            c.create_rectangle(*geo.cell_rect(cell), fill=fill, outline="")
        cols, rows = geo.label_positions()
        for x, y, text in cols + rows:
            c.create_text(x, y, text=text, fill="#f5ead8", font=("TkDefaultFont", font_size))

        # shortest paths
        if self.show_paths:
            for p in (1, 0):
                path = g.shortest_path(p)
                if path and len(path) > 1:
                    off = (-1 if p == 0 else 1) * geo.s * 0.08
                    pts = []
                    for cell in path:
                        x, y = geo.cell_center(cell)
                        pts.extend((x + off, y + off))
                    c.create_line(*pts, fill=PLAYER_COLORS[p], width=max(2, geo.s * 0.06),
                                  dash=(6, 4), capstyle=tk.ROUND)

        # legal pawn moves
        for cell in self.highlights:
            x, y = geo.cell_center(cell)
            rad = geo.s * 0.12
            c.create_oval(x - rad, y - rad, x + rad, y + rad, fill=LEGAL_DOT, outline="")

        # walls
        for kind, anchors in (('H', g.hwalls), ('V', g.vwalls)):
            for a in anchors:
                owner = g.wall_owner.get((kind, a), 0)
                c.create_rectangle(*geo.wall_rect(kind, a), fill=WALL_COLORS[owner],
                                   outline="#111111")

        # last move: small ring
        last = g.last_move
        if last is not None:
            if last[0] == 'P':
                x1, y1, x2, y2 = geo.cell_rect(last[1])
                c.create_rectangle(x1 + 2, y1 + 2, x2 - 2, y2 - 2, outline="#d69e2e", width=2)
            else:
                c.create_rectangle(*geo.wall_rect(last[0], last[1]), outline="#f6e05e", width=2)

        # markers (agent choices / numbered search line)
        self._draw_markers(geo, font_size)

        # pawns
        for p in (0, 1):
            x, y = geo.cell_center(g.pos[p])
            rad = geo.s * 0.36
            c.create_oval(x - rad, y - rad, x + rad, y + rad, fill=PLAYER_COLORS[p],
                          outline="white", width=2)
            c.create_text(x, y, text=str(p + 1), fill="white",
                          font=("TkDefaultFont", max(9, int(geo.s * 0.3)), "bold"))

        # wall preview
        if self.preview:
            kind, anchor, ok = self.preview
            color = OK_PREVIEW if ok else BAD_PREVIEW
            c.create_rectangle(*geo.wall_rect(kind, anchor), fill=color, outline=color)

        self._draw_banner(geo)

    def _draw_banner(self, geo):
        c = self.canvas
        b = self.banner
        if not b:
            if self._banner_btn is not None:
                self._banner_btn.place_forget()
            return
        # shade the board, then a white message card in the middle
        cx, cy = geo.x0 + geo.board / 2, geo.y0 + geo.board / 2
        m = geo.margin - 2
        if sys.platform != "darwin":     # macOS Tk ignores stipple and would paint it solid
            c.create_rectangle(geo.x0 - m, geo.y0 - m, geo.x0 + geo.board + m,
                               geo.y0 + geo.board + m, fill="#1f2933", outline="",
                               stipple="gray50")
        w = min(geo.board * 0.86, 440)
        h = 190
        x1, y1 = cx - w / 2, cy - h / 2
        c.create_rectangle(x1 + 3, y1 + 4, x1 + w + 3, y1 + h + 4, fill="#2a2018", outline="")
        c.create_rectangle(x1, y1, x1 + w, y1 + h, fill="white", outline=theme.BORDER)
        c.create_text(cx, y1 + 30, text=b["symbol"], fill=b["color"], font=theme.FONT_TITLE)
        c.create_text(cx, y1 + 70, text=b["title"], fill=b["color"], font=theme.FONT_BIG,
                      width=w - 30, justify="center")
        c.create_text(cx, y1 + 106, text=b["subtitle"], fill=theme.MUTED, font=theme.FONT_BODY,
                      width=w - 30, justify="center")
        if b.get("button"):
            if self._banner_btn is None:
                self._banner_btn = ttk.Button(c, style="Accent.TButton")
            self._banner_btn.configure(text=b["button"], command=b["command"])
            self._banner_btn.place(x=cx, y=y1 + h - 34, anchor="center", width=min(220, w - 40))

    def _draw_markers(self, geo, font_size):
        """Outline each agent's chosen move and put a small colored tag on it.

        The tags are filled "chips" (white text on the agent's color), so they
        stay readable on top of path lines and outlines. When several agents
        chose the same move, their chips are stacked neatly.
        """
        c = self.canvas
        size = max(8, int(font_size * 0.75))
        font = ("TkDefaultFont", size, "bold")
        try:    # real height of one line of text (font sizes are in points)
            from tkinter import font as tkfont
            line = tkfont.Font(root=c, font=font).metrics("linespace")
        except Exception:
            line = int(size * 1.6)
        chip_h, gap = line + 2, 3
        total = {}                      # how many agents chose each move
        for move, _, _ in self.markers:
            total[move] = total.get(move, 0) + 1
        count = {}
        for move, color, label in self.markers:
            if move is None:
                continue
            k = count.get(move, 0)
            count[move] = k + 1
            n = total[move]
            if move[0] == 'P':
                x1, y1, x2, y2 = geo.cell_rect(move[1])
                c.create_rectangle(x1 + 2 + 3 * k, y1 + 2 + 3 * k, x2 - 2 - 3 * k, y2 - 2 - 3 * k,
                                   outline=color, width=3)
                # chips stacked in the middle of the square
                step = min(chip_h + gap, ((y2 - y1) - 6) / n)
                top = (y1 + y2) / 2 - step * (n - 1) / 2
                self._chip((x1 + x2) / 2, top + step * k, label, color, font, "center")
            else:
                x1, y1, x2, y2 = geo.wall_rect(move[0], move[1])
                grow = 3 + 4 * k
                c.create_rectangle(x1 - grow, y1 - grow, x2 + grow, y2 + grow,
                                   outline=color, width=3)
                cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
                step = chip_h + gap
                if move[0] == 'H':      # chips above the wall, stacked upwards
                    self._chip(cx, y1 - grow - 4 - chip_h / 2 - step * (n - 1 - k), label,
                               color, font, "center")
                else:                   # chips right of the wall, stacked downwards
                    self._chip(x2 + 3 + 4 * (n - 1) + 4, cy - step * (n - 1) / 2 + step * k,
                               label, color, font, "w")

    def _chip(self, x, y, text, color, font, anchor):
        """Draw text in a filled rounded box; (x, y) is its center or its left middle."""
        c = self.canvas
        item = c.create_text(x + (6 if anchor == "w" else 0), y, text=text, fill="white",
                             font=font, anchor="w" if anchor == "w" else "center")
        box = c.bbox(item)
        if not box:
            return
        bx1, by1, bx2, by2 = box[0] - 5, box[1], box[2] + 5, box[3]
        r = min(6, (by2 - by1) / 2)
        pts = [bx1 + r, by1, bx2 - r, by1, bx2, by1, bx2, by1 + r, bx2, by2 - r, bx2, by2,
               bx2 - r, by2, bx1 + r, by2, bx1, by2, bx1, by2 - r, bx1, by1 + r, bx1, by1]
        back = c.create_polygon(pts, smooth=True, fill=color, outline="white", width=1)
        c.tag_lower(back, item)


# ---------------------------------------------------------------- worker
class Worker:
    """Runs slow work (searches) in a background thread.

    Tkinter must only be touched from the main thread, so results and progress
    messages are passed back through a queue that the main thread checks.
    """

    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        self.root.after(40, self._poll)

    def run(self, func, on_done, on_error=None):
        self.busy = True

        def target():
            try:
                result = func()
            except Exception as exc:        # shown in the GUI, not lost in the thread
                import traceback
                traceback.print_exc()
                self.q.put((self._finish_error, (on_error, exc)))
            else:
                self.q.put((self._finish_ok, (on_done, result)))

        threading.Thread(target=target, daemon=True).start()

    def post(self, fn, *args):
        """Call fn(*args) on the main thread (safe to use from the worker)."""
        self.q.put((fn, args))

    def _finish_ok(self, on_done, result):
        self.busy = False
        on_done(result)

    def _finish_error(self, on_error, exc):
        self.busy = False
        if on_error:
            on_error(exc)
        else:
            from tkinter import messagebox
            messagebox.showerror("Error", str(exc))

    def _poll(self):
        try:
            while True:
                fn, args = self.q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.root.after(40, self._poll)


# ---------------------------------------------------------------- chart
class BarChart:
    """Grouped bar chart drawn on a canvas (log or linear scale)."""

    def __init__(self, parent, height=200):
        self.canvas = tk.Canvas(parent, height=height, bg="white", highlightthickness=1,
                                highlightbackground=theme.BORDER)
        self.data = None
        self.canvas.bind("<Configure>", lambda e: self._draw())

    def grid(self, **kw):
        self.canvas.grid(**kw)

    def pack(self, **kw):
        self.canvas.pack(**kw)

    def show(self, title, groups, series, values, colors, log=True, unit=""):
        """groups: x labels; series: bar names; values[g][s] (None = no bar)."""
        self.data = (title, groups, series, values, colors, log, unit)
        self._draw()

    def clear(self, message=""):
        self.data = None
        self.canvas.delete("all")
        if message:
            self.canvas.create_text(12, 12, text=message, anchor="nw", fill=theme.MUTED,
                                    font=theme.FONT_BODY)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        if not self.data:
            return
        title, groups, series, values, colors, log, unit = self.data
        w = max(c.winfo_width(), 200)
        h = max(c.winfo_height(), 120)
        # no title: the caller puts a menu in that corner, so leave room below it
        # bottom: group names (if any) and the legend
        left, right, top, bottom = 64, 12, (34 if title else 42), (50 if any(groups) else 30)
        if title:
            c.create_text(12, 8, text=title, anchor="nw", font=theme.FONT_BOLD, fill=theme.TEXT)
        flat = [v for row in values for v in row if v is not None and v > 0]
        if not flat:
            c.create_text(w / 2, h / 2, text="no data", fill=theme.MUTED, font=theme.FONT_BODY)
            return
        vmax = max(flat)
        if log:
            lo, hi = 0, max(1, math.ceil(math.log10(vmax)))

            def ypos(v):
                return h - bottom - (math.log10(max(v, 1)) - lo) / (hi - lo) * (h - top - bottom)
            ticks = [10 ** k for k in range(lo, hi + 1)]
        else:
            hi = vmax * 1.1

            def ypos(v):
                return h - bottom - v / hi * (h - top - bottom)
            step = 10 ** math.floor(math.log10(hi)) if hi > 0 else 1
            ticks = [k * step for k in range(int(hi / step) + 1)]
        labels = [f"{t:,.0f}" if t >= 1 else f"{t:g}" for t in ticks]
        try:        # make room for the widest axis label (e.g. "10,000,000")
            from tkinter import font as tkfont
            widest = max(tkfont.nametofont(theme.FONT_SMALL).measure(s) for s in labels)
            left = max(left, int(widest) + 14)
        except Exception:
            pass
        for t, label in zip(ticks, labels):
            y = ypos(t)
            c.create_line(left, y, w - right, y, fill="#edf0f3")
            c.create_text(left - 6, y, text=label, anchor="e", font=theme.FONT_SMALL,
                          fill=theme.MUTED)
        c.create_line(left, h - bottom, w - right, h - bottom, fill="#9aa5b1")
        gw = (w - left - right) / max(1, len(groups))
        bw = min(40, gw * 0.8 / max(1, len(series)))
        for gi, gname in enumerate(groups):
            gx = left + gi * gw + (gw - bw * len(series)) / 2
            for si, sname in enumerate(series):
                v = values[gi][si]
                if v is None:
                    continue
                x1 = gx + si * bw
                y = ypos(v) if v > 0 else h - bottom
                c.create_rectangle(x1, y, x1 + bw - 2, h - bottom, fill=colors[si], outline="")
                c.create_text(x1 + bw / 2, y - 2, text=_short(v), anchor="s",
                              font=theme.FONT_SMALL, fill=theme.TEXT)
            c.create_text(left + gi * gw + gw / 2, h - bottom + 4, text=gname, anchor="n",
                          font=theme.FONT_BODY, fill=theme.TEXT)
        # legend (spacing measured from the drawn text, so long names never overlap)
        lx = left
        for si, sname in enumerate(series):
            c.create_rectangle(lx, h - 17, lx + 11, h - 6, fill=colors[si], outline="")
            item = c.create_text(lx + 16, h - 11, text=sname, anchor="w", font=theme.FONT_SMALL,
                                 fill=theme.TEXT)
            box = c.bbox(item)
            lx = (box[2] if box else lx + 16 + 7 * len(sname)) + 18
        if unit:
            c.create_text(w - right, 8, text=unit + (" (log scale)" if log else ""),
                          anchor="ne", font=theme.FONT_SMALL, fill=theme.MUTED)


def _short(v):
    if v >= 1_000_000:
        return f"{v / 1e6:.1f}M"
    if v >= 10_000:
        return f"{v / 1e3:.0f}k"
    if v >= 1000:
        return f"{v / 1e3:.1f}k"
    if v == int(v):
        return f"{int(v)}"
    return f"{v:.1f}"


# ---------------------------------------------------------------- help
class Card(ttk.LabelFrame):
    """A white box with a thin border and a bold title, used to group controls."""

    def __init__(self, parent, text="", padding=10, **kw):
        super().__init__(parent, text=text, padding=padding, style="Card.TLabelframe", **kw)


class HelpPanel(Card):
    """Short help for one tab plus buttons for the full rules and algorithms.

    It folds open and shut with the Show/Hide button, so it does not take
    space from the rest of the tab unless the user wants to read it.
    """

    def __init__(self, parent, text, height=7, open=False):
        super().__init__(parent, text="Help and rules", padding=(10, 4, 10, 8))
        self.columnconfigure(0, weight=1)
        self.toggle_btn = ttk.Button(self, text="", style="Link.TButton", command=self.toggle)
        self.toggle_btn.grid(row=0, column=0)            # centred
        self.body = ttk.Frame(self, style="Card.TFrame")
        self.body.columnconfigure(0, weight=1)
        # The box grows to fit the whole text (see _fit_text), so nothing is
        # hidden below the edge and there is never anything to scroll inside it.
        self.text_box = tk.Text(self.body, height=height, wrap="word", relief="flat",
                                background=theme.HELP_BG, foreground=theme.TEXT,
                                highlightthickness=1, highlightbackground=theme.BORDER,
                                font=theme.FONT_SMALL, padx=8, pady=6, cursor="arrow")
        self.text_box.insert("1.0", text)
        self.text_box.configure(state="disabled")
        self.text_box.grid(row=0, column=0, sticky="nsew", pady=(2, 8))
        self.text_box.bind("<Configure>", lambda e: self.after_idle(self._fit_text))
        self.buttons = ttk.Frame(self.body, style="Card.TFrame")
        self.buttons.grid(row=1, column=0)                # centred under the text
        self._links = [
            ttk.Button(self.buttons, text="Game rules", command=lambda: show_text_window(
                self, "Quoridor rules", help_texts.RULES)),
            ttk.Button(self.buttons, text="How the algorithms work", command=lambda: show_text_window(
                self, "The three agents", help_texts.ALGORITHMS)),
            ttk.Button(self.buttons, text="Evaluation function", command=lambda: show_text_window(
                self, "Evaluation function", help_texts.EVALUATION)),
        ]
        self._stacked = None
        self.body.bind("<Configure>", lambda e: self._place_links(e.width))
        self._place_links(10000)
        self.is_open = not open
        self.toggle()

    def _fit_text(self):
        """Set the box height to the number of lines the text needs at this width."""
        try:
            lines = self.text_box.count("1.0", "end", "displaylines")
        except Exception:
            return
        if isinstance(lines, (tuple, list)):
            lines = lines[0] if lines else None
        if lines and int(lines) != int(self.text_box.cget("height")):
            self.text_box.configure(height=int(lines))

    def _place_links(self, width):
        """Buttons side by side when they fit, otherwise one under the other."""
        try:
            need = sum(b.winfo_reqwidth() for b in self._links) + 12
        except Exception:
            need = 0
        stacked = bool(need) and width < need
        if stacked == self._stacked:
            return
        self._stacked = stacked
        for i, b in enumerate(self._links):
            if stacked:
                b.grid(row=i, column=0, sticky="ew", pady=(0 if i == 0 else 4, 0))
            else:
                b.grid(row=0, column=i, padx=(0 if i == 0 else 6, 0))

    def toggle(self):
        self.is_open = not self.is_open
        if self.is_open:
            self.body.grid(row=1, column=0, sticky="nsew")
            self.rowconfigure(1, weight=1)
            self.toggle_btn.configure(text="Hide \u25be")
        else:
            self.body.grid_remove()
            self.rowconfigure(1, weight=0)
            self.toggle_btn.configure(text="Show \u25b8")


def show_text_window(parent, title, text):
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(background=theme.BG)
    body = tk.Text(win, width=80, height=min(34, text.count("\n") + 3), wrap="word",
                   font=theme.FONT_MONO, padx=14, pady=12, relief="flat",
                   background="white", foreground=theme.TEXT, highlightthickness=0)
    body.insert("1.0", text)
    body.configure(state="disabled")
    body.pack(fill="both", expand=True)
    ttk.Button(win, text="Close", command=win.destroy).pack(pady=8)


# ---------------------------------------------------------------- layout helpers
def auto_wrap(label):
    """Make any label (tk or ttk) wrap its text to its current width."""
    def rewrap(event):
        if event.width > 40:
            label.configure(wraplength=event.width - 4)
    label.bind("<Configure>", rewrap)
    return label


class AutoWrapLabel(ttk.Label):
    """A label whose text wraps to its current width (grid it with sticky="ew")."""

    def __init__(self, parent, **kw):
        kw.setdefault("justify", "left")
        super().__init__(parent, **kw)
        self.bind("<Configure>", self._rewrap)

    def _rewrap(self, event):
        if event.width > 40:
            self.configure(wraplength=event.width - 4)


SCROLL_STEP = 8     # pixels per scroll unit


class ScrollableFrame(ttk.Frame):
    """A column that scrolls when its content is taller than the window.

    Put widgets in .inner. When everything fits, .inner simply fills the
    space (so rows with weight still stretch) and the scrollbar hides.
    """

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        # scroll in small pixel steps (the default step is a tenth of the
        # panel, which made trackpad scrolling jump)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=theme.BG,
                                yscrollincrement=SCROLL_STEP)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._set_scroll)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scroll.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self._sync())
        self.canvas.bind("<Configure>", lambda e: self._sync())
        # One app-wide wheel binding per column; each only reacts to the
        # pointer being over itself.
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._on_wheel, add="+")
        # When text inside grows (e.g. a longer explanation) Tk does not tell
        # this frame, so the content would be squeezed (a chart shrank to a
        # thin strip). Check the needed height a few times a second instead.
        self._need = None
        self.after(200, self._watch)

    def _watch(self):
        try:
            need = self.inner.winfo_reqheight()
            if need != self._need:
                self._need = need
                self._sync()
            self.after(200, self._watch)
        except tk.TclError:         # the window was closed
            pass

    def _set_scroll(self, first, last):
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.scroll.grid_remove()
        else:
            self.scroll.grid()
        self.scroll.set(first, last)

    def _sync(self):
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        need = self.inner.winfo_reqheight()
        if cw > 1:
            self.canvas.itemconfigure(self.window, width=cw, height=max(need, ch))
        self.canvas.configure(scrollregion=(0, 0, cw, max(need, ch)))

    def _on_wheel(self, event):
        widget = event.widget
        if not str(widget).startswith(str(self)):
            return
        try:   # tables and lists scroll themselves (help text boxes show all their text)
            if widget.winfo_class() in ("Treeview", "Listbox", "TCombobox"):
                return
        except Exception:
            return
        if self.inner.winfo_reqheight() <= self.canvas.winfo_height():
            return
        if getattr(event, "num", None) == 4:            # Linux
            units = -6
        elif getattr(event, "num", None) == 5:
            units = 6
        elif sys.platform == "darwin":                  # small deltas, many events
            units = -event.delta
        else:                                           # Windows: 120 per notch
            units = -round(event.delta / 120 * 6) or (-1 if event.delta > 0 else 1)
        if units:
            self.canvas.yview_scroll(int(units), "units")
        return "break"


# ---------------------------------------------------------------- inputs
class SearchSettings(ttk.Frame):
    """'Fixed depth' or 'time per move' choice used by several tabs."""

    def __init__(self, parent, depth=2, seconds=1.0, max_depth=6):
        super().__init__(parent)
        self.mode = tk.StringVar(value="depth")
        self.depth = tk.IntVar(value=depth)
        self.seconds = tk.DoubleVar(value=seconds)
        # a "Depth | Time" switch and one number box that changes with it
        seg = ttk.Frame(self)
        seg.grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(seg, text="Depth", variable=self.mode, value="depth",
                        style="Seg.Toolbutton", command=self._mode_changed).pack(side="left")
        ttk.Radiobutton(seg, text="Time", variable=self.mode, value="time",
                        style="Seg.Toolbutton", command=self._mode_changed).pack(side="left")
        self.depth_box = ttk.Spinbox(self, from_=1, to=max_depth, width=5, textvariable=self.depth)
        self.time_box = ttk.Spinbox(self, from_=0.1, to=30, increment=0.5, width=5,
                                    textvariable=self.seconds)
        self.unit = ttk.Label(self, text="")
        self.unit.grid(row=0, column=2, sticky="w")
        trace = getattr(self.mode, "trace_add", None)
        if trace:        # tabs also set the mode from code, so follow the variable
            trace("write", lambda *a: self._mode_changed())
        self._mode_changed()

    def _mode_changed(self):
        depth = self.mode.get() == "depth"
        shown, hidden = (self.depth_box, self.time_box) if depth else (self.time_box, self.depth_box)
        hidden.grid_remove()
        shown.grid(row=0, column=1, sticky="w", padx=8)
        self.unit.configure(text="moves ahead" if depth else "seconds per move")

    def kwargs(self):
        """Arguments for Agent.choose_move."""
        try:
            if self.mode.get() == "depth":
                return {"depth": max(1, int(self.depth.get()))}
            return {"time_limit": max(0.05, float(self.seconds.get()))}
        except (tk.TclError, ValueError):
            return {"depth": 2}

    def describe(self):
        kw = self.kwargs()
        return f"depth {kw['depth']}" if "depth" in kw else f"{kw['time_limit']:g} s per move"


class PositionChooser(ttk.Frame):
    """Combobox to pick a start position: empty boards, the Play tab's
    current position, or one of the 36 saved test positions."""

    def __init__(self, parent, app, default="Start position 9x9", sizes=(5, 7, 9),
                 include_play=True, width=34):
        super().__init__(parent)
        from ..positions import load
        self.app = app
        self.tests = {}
        options = [f"Start position {n}x{n}" for n in sizes]
        if include_play:
            options.append("Current position from the Play tab")
        for p in load():
            if p["size"] in sizes:
                label = f"Test {p['id']}  ({p['legal_moves']} legal moves)"
                self.tests[label] = p
                options.append(label)
        self.var = tk.StringVar(value=default if default in options else options[0])
        self.combo = ttk.Combobox(self, textvariable=self.var, values=options, width=width,
                                  state="readonly")
        self.combo.grid(row=0, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)

    def bind_change(self, callback):
        self.combo.bind("<<ComboboxSelected>>", lambda e: callback())

    def game(self):
        from ..game import Quoridor
        from ..positions import to_game
        label = self.var.get()
        if label.startswith("Start position"):
            return Quoridor(int(label.split()[-1].split("x")[0]))
        if label.startswith("Current position"):
            return self.app.play_tab.game.clone()
        return to_game(self.tests[label])

    def describe(self):
        return self.var.get()


def col_id(name):
    return "".join(ch if ch.isalnum() else "_" for ch in name)


def make_tree(parent, columns, widths, height=8, show_tree=False):
    """A ttk.Treeview with a vertical scrollbar, returned as (frame, tree)."""
    frame = ttk.Frame(parent)
    # Column ids without spaces or symbols (safest for Tk); the heading keeps the nice text.
    ids = [col_id(c) for c in columns]
    tree = ttk.Treeview(frame, columns=ids, height=height,
                        show=("tree headings" if show_tree else "headings"))
    for cid, col, width in zip(ids, columns, widths):
        tree.heading(cid, text=col)
        tree.column(cid, width=width, anchor="center", stretch=True)
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    return frame, tree
