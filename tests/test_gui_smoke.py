"""Drives every tab of the GUI with a fake tkinter (no window is opened).

This checks the app's own logic and event handlers. It cannot check how the
window looks; run `python main.py` for that.
"""

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import tkinter  # noqa: F401
    REAL_TK = True
except ImportError:
    REAL_TK = False


def drain(worker, timeout=60):
    """Wait for the worker thread and run the callbacks it queued."""
    end = time.time() + timeout
    while time.time() < end:
        worker._poll()
        if not worker.busy and worker.q.empty():
            return
        time.sleep(0.02)
    raise AssertionError("worker did not finish in time")


def run_after_callbacks(widget, rounds=50):
    """Run callbacks that the code scheduled with widget.after()."""
    for _ in range(rounds):
        pending, widget._after = widget._after, []
        if not pending:
            return
        for func, args in pending:
            func(*args)


@unittest.skipIf(REAL_TK, "uses the fake tkinter only when the real one is missing")
class TestGuiSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import fake_tk
        fake_tk.install()
        for name in list(sys.modules):
            if name.startswith("quoridor.gui"):
                del sys.modules[name]
        from quoridor.gui.app import App
        import tkinter as tk
        cls.root = tk.Tk()
        cls.app = App(cls.root)

    def test_play_tab(self):
        tab = self.app.play_tab
        tab.size_var.set("5")
        tab.agent_var.set("Alpha-beta")
        tab.settings.mode.set("depth")
        tab.settings.depth.set(2)
        tab.side_var.set(0)
        tab.new_game()
        g = tab.game
        self.assertEqual(g.N, 5)
        # hover over a wall and a cell, then click a legal pawn move
        tab._hover(('wall', 'H', 0))
        self.assertIsNotNone(tab.board.preview)
        tab._hover(('cell', g.pawn_moves()[0]))
        tab._click(('cell', 0))                      # illegal: far away
        self.assertEqual(g.ply, 0)
        tab._click(('cell', g.pawn_moves()[0]))
        self.assertEqual(g.ply, 1)
        self.assertTrue(tab.thinking)
        drain(tab.worker)
        self.assertEqual(g.ply, 2)
        self.assertFalse(tab.thinking)
        self.assertEqual(len(tab.top_tree.get_children()), 5)
        # place a wall, AI answers, then undo both
        wall = g.legal_walls()[0]
        tab._click(('wall', wall[0], wall[1]))
        drain(tab.worker)
        self.assertEqual(g.ply, 4)
        tab.undo()
        self.assertEqual(g.ply, 2)
        # human as player 2: AI moves first
        tab.side_var.set(1)
        tab.settings.mode.set("time")
        tab.settings.seconds.set(0.2)
        tab.new_game()
        drain(tab.worker)
        self.assertEqual(tab.game.ply, 1)
        tab.undo()      # undoing everything lets the AI move again
        drain(tab.worker)
        self.assertEqual(tab.game.ply, 1)

    def test_watch_tab(self):
        tab = self.app.watch_tab
        tab.chooser.var.set("Start position 5x5")
        tab.settings.mode.set("time")
        tab.settings.seconds.set(0.1)
        tab.reset()
        tab.step()
        drain(tab.worker)
        self.assertEqual(tab.game.ply, 1)
        self.assertEqual(len(tab.log.get_children()), 1)
        tab.delay.set(0)
        tab.toggle()
        for _ in range(300):
            drain(tab.worker)
            run_after_callbacks(tab, 1)
            if tab.game_finished():
                break
        self.assertTrue(tab.game_finished())
        self.assertFalse(tab.running)

    def test_compare_tab(self):
        tab = self.app.compare_tab
        tab.chooser.var.set("Start position 5x5")
        tab.settings.mode.set("depth")
        tab.settings.depth.set(3)
        tab.load_position()
        tab.run()
        drain(tab.worker)
        self.assertEqual(set(tab.results), {"minimax", "alphabeta", "ordered"})
        self.assertEqual(len(tab.table.get_children()), 3)
        text = tab.verdict.cget("text")
        self.assertIn("same move", text)
        for metric in ("Positions visited", "Time (ms)", "Depth reached"):
            tab.metric.set(metric)
            tab.draw_chart()
        # a test position and the Play tab's position also load
        label = next(iter(tab.chooser.tests))
        tab.chooser.var.set(label)
        tab.load_position()
        tab.chooser.var.set("Current position from the Play tab")
        tab.load_position()
        # time mode
        tab.chooser.var.set("Start position 7x7")
        tab.settings.mode.set("time")
        tab.settings.seconds.set(0.2)
        tab.run()
        drain(tab.worker)
        self.assertIn("reached depth", tab.verdict.cget("text"))

    def test_search_tab(self):
        tab = self.app.search_tab
        for left, right, depth in (("Minimax", "Alpha-beta", 2),
                                   ("Alpha-beta", "Alpha-beta + ordering", 3)):
            tab.chooser.var.set("Start position 5x5")
            tab._position_changed()
            tab.depth.set(depth)
            tab.left_var.set(left)
            tab.right_var.set(right)
            tab.build()
            drain(tab.worker)
            self.assertTrue(tab.left.events)
            tab.step(10)
            # click a row: the board shows that line
            item = tab.left.tree.selection()[0]
            tab.left._selected(None)
            tab.toggle_play()
            run_after_callbacks(tab, 5)
            tab.toggle_play()
            tab.show_all()
            self.assertTrue(tab.left.done and tab.right.done)
            # every tree item can be selected and shown
            for pane in (tab.left, tab.right):
                for iid in list(pane.tree.data)[:200]:
                    pane.tree.selection_set(iid)
                    pane._selected(None)
                self.assertTrue(pane.ranked.get_children())
            tab.restart()
            tab.step(1)
            self.assertIsNotNone(item)

    def test_search_tab_too_big(self):
        tab = self.app.search_tab
        tab.chooser.var.set("Start position 9x9")
        tab._position_changed()
        tab.depth.set(3)
        tab.left_var.set("Minimax")
        tab.build()
        drain(tab.worker, timeout=120)
        self.assertIn("too many", tab.status.cget("text"))

    def test_experiments_tab(self):
        tab = self.app.experiments_tab
        tab.preset.set("quick")
        tab._apply_preset()
        tab.size_vars[7].set(False)
        tab.game_time.set(0.05)
        import quoridor.experiments as ex
        old = dict(ex.PRESETS["quick"])
        ex.PRESETS["quick"].update({"depths": (1, 2), "time_limits": (0.05,), "game_starts": 1})
        try:
            tab.run()
            drain(tab.worker, timeout=300)
        finally:
            ex.PRESETS["quick"].clear()
            ex.PRESETS["quick"].update(old)
        self.assertTrue(tab.raw_positions)
        self.assertTrue(tab.raw_games)
        self.assertTrue(tab.ptable.get_children())
        self.assertTrue(tab.gtable.get_children())
        for metric in __import__("quoridor.gui.experiments_tab", fromlist=["x"]).CHART_METRICS:
            tab.chart_metric.set(metric)
            tab.draw_chart()
        tab.stop()


if __name__ == "__main__":
    unittest.main()
