"""Checks that the game rules work correctly.
To run: python3 -m unittest discover tests"""

import random
import unittest

from quoridor.game import Quoridor


def place(game, name):
    """Apply a move given in notation, checking it is legal first."""
    move = game.parse_move(name)
    assert game.is_legal(move), f"{name} should be legal\n{game.to_text()}"
    game.apply(move)


class TestSetup(unittest.TestCase):
    def test_start_positions(self):
        for n in (5, 7, 9):
            g = Quoridor(n)
            self.assertEqual(g.cell_name(g.pos[0]), f"{chr(ord('a') + n // 2)}1")
            self.assertEqual(g.cell_name(g.pos[1]), f"{chr(ord('a') + n // 2)}{n}")
            self.assertEqual(g.distance_to_goal(0), n - 1)
            self.assertEqual(g.distance_to_goal(1), n - 1)

    def test_wall_slot_counts(self):
        # 2 * (N-1)^2 slots on an empty board: 32, 72, 128
        for n, slots in ((5, 32), (7, 72), (9, 128)):
            g = Quoridor(n)
            self.assertEqual(len(g.legal_walls()), slots)

    def test_start_move_count_9x9(self):
        g = Quoridor(9)
        # 3 pawn moves at the start (pawn is on the edge row) + 128 walls
        self.assertEqual(len(g.legal_moves()), 3 + 128)

    def test_notation_round_trip(self):
        g = Quoridor(9)
        for move in g.legal_moves():
            self.assertEqual(g.parse_move(g.move_name(move)), move)


class TestPawnMoves(unittest.TestCase):
    def test_no_diagonal_steps(self):
        g = Quoridor(9)
        names = sorted(g.cell_name(c) for c in g.pawn_moves())
        self.assertEqual(names, ["d1", "e2", "f1"])

    def test_straight_jump(self):
        g = Quoridor(5)
        g.pos = [g.parse_move("c2")[1], g.parse_move("c3")[1]]
        names = sorted(g.cell_name(c) for c in g.pawn_moves(0))
        self.assertIn("c4", names)          # jump over the pawn on c3
        self.assertNotIn("c3", names)       # cannot land on the other pawn
        self.assertEqual(names, ["b2", "c1", "c4", "d2"])

    def test_side_jump_when_wall_behind(self):
        g = Quoridor(5)
        g.pos = [g.parse_move("c2")[1], g.parse_move("c3")[1]]
        g.turn = 1
        place(g, "c3h")      # horizontal wall above c3 (between rows 3 and 4)
        g.turn = 0
        names = sorted(g.cell_name(c) for c in g.pawn_moves(0))
        self.assertNotIn("c4", names)
        self.assertIn("b3", names)
        self.assertIn("d3", names)

    def test_side_jump_at_board_edge(self):
        g = Quoridor(5)
        # Player 2 on the top edge, player 1 right below it.
        g.pos = [g.parse_move("c4")[1], g.parse_move("c5")[1]]
        names = sorted(g.cell_name(c) for c in g.pawn_moves(0))
        self.assertIn("b5", names)
        self.assertIn("d5", names)

    def test_wall_blocks_step(self):
        g = Quoridor(9)
        g.turn = 1
        place(g, "e1h")     # wall right above e1/f1
        g.turn = 0
        names = sorted(g.cell_name(c) for c in g.pawn_moves(0))
        self.assertNotIn("e2", names)


class TestWalls(unittest.TestCase):
    def test_overlap_and_cross(self):
        g = Quoridor(9)
        place(g, "d4h")
        self.assertIsNotNone(g.wall_problem('H', g.parse_move("d4h")[1]))   # same spot
        self.assertIsNotNone(g.wall_problem('H', g.parse_move("c4h")[1]))   # overlap left
        self.assertIsNotNone(g.wall_problem('H', g.parse_move("e4h")[1]))   # overlap right
        self.assertIsNotNone(g.wall_problem('V', g.parse_move("d4v")[1]))   # cross
        self.assertIsNone(g.wall_problem('H', g.parse_move("f4h")[1]))      # gap of one is fine
        self.assertIsNone(g.wall_problem('V', g.parse_move("d5v")[1]))      # touching is fine

    def test_wall_cannot_trap(self):
        g = Quoridor(5)
        # Player 2 is on c5. Close the squares a5-d5 from below...
        place(g, "a4h")     # under a5, b5
        g.turn = 0
        place(g, "c4h")     # under c5, d5
        g.turn = 0
        # ...so the only way out is to the right, past d5. A vertical wall
        # there would trap Player 2, so it must be refused.
        trap = g.parse_move("d4v")
        problem = g.wall_problem(*trap)
        self.assertIsNotNone(problem)
        self.assertIn("no path", problem)
        self.assertNotIn(trap, g.legal_walls())
        self.assertNotIn(trap, g.legal_moves())

    def test_legal_walls_match_bruteforce(self):
        """The BFS shortcut must give exactly the same walls as checking every wall."""
        rng = random.Random(7)
        for n in (5, 7, 9):
            for _ in range(25):
                g = Quoridor(n, walls_per_player=50)
                for _ in range(rng.randint(0, 25)):
                    moves = g.legal_moves()
                    if not moves:
                        break
                    g.apply(rng.choice(moves))
                if g.is_over():
                    continue
                fast = set(g.legal_walls())
                slow = set()
                m = n - 1
                for kind in "HV":
                    for a in range(m * m):
                        if g.wall_problem(kind, a) is None:
                            slow.add((kind, a))
                self.assertEqual(fast, slow, g.to_text())

    def test_undo_restores_everything(self):
        rng = random.Random(3)
        g = Quoridor(9)
        snapshots = []
        for _ in range(40):
            moves = g.legal_moves()
            if not moves:
                break
            snapshots.append((g.to_dict(), list(g.open)))
            g.apply(rng.choice(moves))
        while snapshots:
            g.undo()
            d, open_ = snapshots.pop()
            self.assertEqual(g.to_dict(), d)
            self.assertEqual(g.open, open_)

    def test_save_load(self):
        rng = random.Random(11)
        g = Quoridor(7)
        for _ in range(15):
            g.apply(rng.choice(g.legal_moves()))
            if g.is_over():
                break
        h = Quoridor.from_dict(g.to_dict())
        self.assertEqual(h.open, g.open)
        self.assertEqual(set(h.legal_moves()), set(g.legal_moves()))


class TestRandomGames(unittest.TestCase):
    def test_random_games_finish_and_stay_legal(self):
        rng = random.Random(5)
        for n in (5, 7, 9):
            for _ in range(10):
                g = Quoridor(n)
                for _ in range(2000):
                    if g.is_over():
                        break
                    # Mostly walk towards the goal so games end.
                    pawn = [m for m in g.legal_moves() if m[0] == 'P']
                    walls = [m for m in g.legal_moves() if m[0] != 'P']
                    if walls and rng.random() < 0.3:
                        move = rng.choice(walls)
                    else:
                        dist = g.distance_map(g.turn)
                        move = min(pawn, key=lambda m: (dist[m[1]], rng.random()))
                    g.apply(move)
                    self.assertGreaterEqual(g.distance_to_goal(0), 0)
                    self.assertGreaterEqual(g.distance_to_goal(1), 0)
                self.assertTrue(g.is_over())


if __name__ == "__main__":
    unittest.main()
