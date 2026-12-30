"""Main window: five tabs (Play, Watch, Compare, Search view, Experiments)."""

import sys
import tkinter as tk
from tkinter import ttk

from . import theme
from .compare_tab import CompareTab
from .experiments_tab import ExperimentsTab
from .play_tab import PlayTab
from .search_tab import SearchTab
from .watch_tab import WatchTab


class App:
    def __init__(self, root):
        self.root = root
        root.title("Quoridor AI: minimax vs alpha-beta")
        self._fit_window()
        theme.setup(root)

        header = ttk.Frame(root, padding=(16, 10, 16, 4))
        header.pack(fill="x")
        ttk.Label(header, text="Quoridor AI", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="Three adversarial search agents: minimax, alpha-beta, "
                               "alpha-beta with move ordering",
                  style="Muted.TLabel").pack(side="left", padx=(12, 0), pady=(4, 0))

        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        self.play_tab = PlayTab(self.notebook, self)
        self.watch_tab = WatchTab(self.notebook, self)
        self.compare_tab = CompareTab(self.notebook, self)
        self.search_tab = SearchTab(self.notebook, self)
        self.experiments_tab = ExperimentsTab(self.notebook, self)
        self.notebook.add(self.play_tab, text="Play")
        self.notebook.add(self.watch_tab, text="Watch")
        self.notebook.add(self.compare_tab, text="Compare")
        self.notebook.add(self.search_tab, text="Search view")
        self.notebook.add(self.experiments_tab, text="Experiments")
        theme.paint_cards(self.notebook)     # white backgrounds inside every card

    def _fit_window(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h = min(1400, sw - 40), min(900, sh - 80)
        self.root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.root.minsize(min(980, w), min(620, h))


def main():
    if sys.platform.startswith("win"):
        try:    # sharp text on high-resolution Windows screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
