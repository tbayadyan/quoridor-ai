"""Test positions shared by all experiments.

36 positions: 12 per board size (5x5, 7x7, 9x9), 4 from the opening, 4 from
the middle game and 4 from late in the game. Each one comes from a game played
by a simple greedy player with a fixed random seed, so running
`python -m quoridor.positions` always produces exactly the same file.

The greedy player looks one move ahead with the shared evaluation function
and plays a random move 25% of the time, so the games differ from each other.
"""

import json
import os
import random

from .evaluation import evaluate
from .game import Quoridor

PHASES = (("opening", 0.15), ("middle", 0.45), ("late", 0.75))
POSITIONS_PER_PHASE = 4
SIZES = (5, 7, 9)
DEFAULT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "test_positions.json")


def greedy_move(game, rng, randomness=0.25):
    moves = game.legal_moves()
    if rng.random() < randomness:
        return rng.choice(moves)
    me = game.turn
    best, best_moves = None, []
    for m in moves:
        game.apply(m)
        if game.winner() == me:
            value = 10_000
        else:
            value = evaluate(game, me)
        game.undo()
        if best is None or value > best:
            best, best_moves = value, [m]
        elif value == best:
            best_moves.append(m)
    return rng.choice(best_moves)


def play_greedy_game(size, seed, max_plies=300):
    """Play one greedy game; return the list of positions before each move."""
    rng = random.Random(seed)
    game = Quoridor(size)
    states = []
    while not game.is_over() and game.ply < max_plies:
        states.append(game.to_dict())
        game.apply(greedy_move(game, rng))
    return states


def phase_of(state):
    """Which phase a position belongs to, judged by how many walls are used.

    opening: move 2-6, at most a quarter of all walls used
    middle : 35-65% of the walls used, both players still 3+ steps from goal
    late   : at least 80% of the walls used, both players still 2+ steps away
    (positions that fit none of these are not used)
    """
    game = Quoridor.from_dict(state)
    total = 2 * game.walls_per_player
    used = (total - sum(game.walls_left)) / total
    closest = min(game.distance_to_goal(0), game.distance_to_goal(1))
    if 2 <= game.ply <= 6 and used <= 0.25:
        return "opening"
    if 0.35 <= used <= 0.65 and closest >= 3:
        return "middle"
    if used >= 0.8 and closest >= 2:
        return "late"
    return None


def generate(sizes=SIZES, per_phase=POSITIONS_PER_PHASE):
    """Play seeded greedy games and take at most one position per phase from
    each game, until every board size has `per_phase` positions per phase."""
    positions = []
    phase_names = [p for p, _ in PHASES]
    for size in sizes:
        found = {p: [] for p in phase_names}
        seed = size * 1000
        while any(len(v) < per_phase for v in found.values()):
            seed += 1
            states = play_greedy_game(size, seed)
            taken = set()
            for index, state in enumerate(states):
                phase = phase_of(state)
                if phase and phase not in taken and len(found[phase]) < per_phase:
                    taken.add(phase)
                    found[phase].append((seed, index, len(states), state))
        for phase in phase_names:
            for i, (seed, index, length, state) in enumerate(found[phase]):
                game = Quoridor.from_dict(state)
                positions.append({
                    "id": f"{size}x{size}-{phase}-{i + 1}",
                    "size": size,
                    "phase": phase,
                    "seed": seed,
                    "ply_in_game": index,
                    "game_length": length,
                    "legal_moves": len(game.legal_moves()),
                    "walls_left": sum(game.walls_left),
                    "state": state,
                })
    return positions


def save(positions, path=DEFAULT_FILE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(positions, f, indent=1)


def load(path=DEFAULT_FILE):
    """Load the saved positions, creating the file first if it is missing."""
    if not os.path.exists(path):
        save(generate(), path)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def to_game(position):
    return Quoridor.from_dict(position["state"])


if __name__ == "__main__":
    data = generate()
    save(data)
    print(f"Saved {len(data)} positions to {DEFAULT_FILE}")
    for p in data:
        print(f"  {p['id']:<20} ply {p['ply_in_game']:>3}/{p['game_length']:<3} "
              f"legal moves {p['legal_moves']:>3}  walls left {p['walls_left']}")
