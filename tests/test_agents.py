"""Agent tests: alpha-beta must agree with minimax, time limits must work!"""

import random
import unittest

from quoridor.agents import (AlphaBetaAgent, MinimaxAgent, OrderedAlphaBetaAgent,
                             TreeRecorder)
from quoridor.evaluation import WIN
from quoridor.game import Quoridor


def random_position(n, seed, plies):
    rng = random.Random(seed)
    g = Quoridor(n)
    for _ in range(plies):
        moves = g.legal_moves()
        if not moves:
            break
        pawn = [m for m in moves if m[0] == 'P']
        g.apply(rng.choice(pawn) if rng.random() < 0.6 else rng.choice(moves))
        if g.is_over():
            g.undo()
            break
    return g


class TestAgreement(unittest.TestCase):
    def test_alphabeta_equals_minimax(self):
        """Same depth and move order -> same move and value, fewer nodes."""
        mm, ab, ord_ = MinimaxAgent(), AlphaBetaAgent(), OrderedAlphaBetaAgent()
        cases = [(5, d) for d in (1, 2, 3)] + [(7, 2), (9, 2)]
        for n, depth in cases:
            for seed in range(6 if n == 5 else 3):
                g = random_position(n, seed, plies=random.Random(seed).randint(0, 10))
                if g.is_over():
                    continue
                r1 = mm.choose_move(g, depth=depth)
                r2 = ab.choose_move(g, depth=depth)
                r3 = ord_.choose_move(g, depth=depth)
                self.assertEqual(r1.value, r2.value, (n, depth, seed))
                self.assertEqual(r1.move, r2.move, (n, depth, seed))
                self.assertEqual(r1.value, r3.value, (n, depth, seed))
                self.assertLessEqual(r2.nodes, r1.nodes)
                # The ordered agent's move must be one of the equally best moves.
                best_moves = {rm.move for rm in r1.root_moves if rm.value == r1.value}
                self.assertIn(r3.move, best_moves)

    def test_game_not_changed(self):
        g = random_position(7, 1, 8)
        before = (g.to_dict(), list(g.open))
        for agent in (MinimaxAgent(), AlphaBetaAgent(), OrderedAlphaBetaAgent()):
            agent.choose_move(g, depth=2)
            agent.choose_move(g, time_limit=0.2)
            self.assertEqual((g.to_dict(), list(g.open)), before)


class TestTactics(unittest.TestCase):
    def test_takes_the_win(self):
        g = Quoridor(5)
        g.pos = [g.parse_move("a4")[1], g.parse_move("e5")[1]]   # player 1 one step from goal
        for agent in (MinimaxAgent(), AlphaBetaAgent(), OrderedAlphaBetaAgent()):
            r = agent.choose_move(g, depth=2)
            self.assertEqual(g.move_name(r.move), "a5")
            self.assertGreaterEqual(r.value, WIN - 5)

    def test_blocks_opponent_about_to_win(self):
        g = Quoridor(5)
        g.pos = [g.parse_move("c1")[1], g.parse_move("a2")[1]]   # player 2 one step from goal
        for agent in (MinimaxAgent(), AlphaBetaAgent(), OrderedAlphaBetaAgent()):
            r = agent.choose_move(g, depth=2)
            self.assertEqual(r.move[0], 'H', f"{agent.name} should block with a wall")
            g.apply(r.move)
            self.assertGreater(g.distance_to_goal(1), 1)
            g.undo()


class TestTimeLimit(unittest.TestCase):
    def test_time_limit_is_respected(self):
        g = Quoridor(9)
        for agent in (MinimaxAgent(), AlphaBetaAgent(), OrderedAlphaBetaAgent()):
            r = agent.choose_move(g, time_limit=0.5)
            self.assertIsNotNone(r.move)
            self.assertGreaterEqual(r.depth, 1)
            self.assertLess(r.time_ms, 2500)

    def test_time_cap_stops_fixed_depth(self):
        g = Quoridor(9)
        r = MinimaxAgent().choose_move(g, depth=4, time_cap=0.3)
        self.assertTrue(r.stopped)


class TestRecorder(unittest.TestCase):
    def test_events_are_consistent(self):
        g = random_position(5, 2, 4)
        for agent in (MinimaxAgent(), AlphaBetaAgent(), OrderedAlphaBetaAgent()):
            rec = TreeRecorder()
            r = agent.choose_move(g, depth=2, recorder=rec)
            enters = sum(1 for e in rec.events if e[0] == "enter")
            exits = sum(1 for e in rec.events if e[0] == "exit")
            self.assertEqual(enters, exits)
            self.assertEqual(enters, r.nodes)
            if agent.key != "minimax":
                prunes = sum(1 for e in rec.events if e[0] == "prune")
                self.assertEqual(prunes, r.cutoffs)


if __name__ == "__main__":
    unittest.main()
