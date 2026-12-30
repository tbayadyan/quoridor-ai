# Quoridor AI

CS246 Artificial Intelligence, Fall 2026, group project.
Team: Ruzanna Margaryan, Anna Aghinyan, Tamara Bayadyan, Zhanna Ashughyan.

An interactive Quoridor application that compares three adversarial search
agents on the same positions:

1. **Minimax** (depth-limited, the baseline)
2. **Alpha-beta pruning**
3. **Alpha-beta with move ordering and iterative deepening**

All three agents use the same move generator and the same evaluation function, so
any difference in the results comes from the search method.

## Running the app

You need Python 3.8 or newer. Nothing else has to be installed: the app uses
only Python's standard library, and the interface uses Tkinter.

* **Windows:** install Python from python.org (Tkinter is included).
* **macOS:** the python.org installer includes Tkinter. With Homebrew Python, run
  `brew install python-tk` once.
* **Linux:** `sudo apt install python3-tk`

From this folder:

```
python main.py          (on macOS/Linux: python3 main.py)
```

## The five tabs

| Tab | What it does? |
| --- | --- |
| Play | Play against any agent (fixed depth or time per move). Legal moves are marked, illegal walls are shown in red with the reason, both shortest paths are drawn, and after each AI move you see its 5 best moves with scores. |
| Watch | Two agents play each other. Start/Pause, Step and a speed slider. Every move is logged with depth, nodes and time. |
| Compare | Runs all three agents on the same position (start, the Play position or one of the 36 test positions). Each agent's move is drawn in its own colour; table and bar chart with the metrics; a short text explains the differences. |
| Search view | Replays the search tree step by step, two agents side by side (for example minimax on the left, alpha-beta on the right). Shows alpha and beta, greys out pruned branches and explains each cut. Click a row to see that position. |
| Experiments | Batch runs on the shared test positions and AI-vs-AI games, with summary tables, charts and CSV export. "Load saved results" shows the full run from `results/` without re-running it. |

Every tab has a help panel with the rules, the algorithms and the evaluation function.

## Rules as implemented

* Pawns move one square forward, backward, left or right. A pawn can jump over the
  other pawn; if a wall or the edge is behind it, it may step to the left or right of
  the other pawn instead (the only diagonal move).
* Walls are two squares long, they cannot overlap or cross, and may never cut a player
  off from their goal.
* Walls per player: 10 on 9x9 (official), 7 on 7x7, 4 on 5x5.
* Notation: squares like chess (`e1` is Player 1's start on 9x9). A wall is named by
  the lower-left square of the 2x2 block it sits in plus `h` or `v` (for example `d4h`).
* In AI-vs-AI games, a game is a draw after 200 moves or when the same position
  appears three times.

## Evaluation function

```
score = (opponent's shortest path - AI's shortest path)
        + 0.5 x (AI's walls left - opponent's walls left)
```

Shortest paths come from breadth-first search. A won game is +1000 and a lost game
-1000 (a quicker win scores slightly higher).

## Experiments

The 36 shared test positions are in `data/test_positions.json`: 12 per board size,
4 each from the opening, the middle game and the late game. They come from seeded
greedy games, and the phase is decided by how many walls have been used. Running
`python -m quoridor.positions` recreates exactly the same file.

```
python run_experiments.py            # full settings for the final report
python run_experiments.py --quick    # small version, a few minutes
python run_experiments.py --suite positions --sizes 5 7
python make_charts.py                # PNG charts (needs: pip install matplotlib)
```

CSV files and charts are written to `results/`.

Metrics:

* **Positions visited:** every call of the search function on a position, plus leaf evaluations and cut-offs counted separately. For the ordered agent this includes all its iterative-deepening rounds (depth 1, 2, ... up to the chosen depth), so the comparison is not in its favour.
* **Decision time:** wall-clock time around the search call only, median of 5 runs for searches under 2 s.
* **Pruning %:** (1 - nodes / minimax nodes) x 100, on the same position and depth.
* **Depth reached under a time limit:** the deepest search that fully finished in 1 s.
* **Game results:** wins, losses, draws and game length in AI-vs-AI games with 1 s per move. Every pair of agents plays from the same opening positions, each agent playing both sides.
* **Move quality:** whether the move matches an alpha-beta search 2 plies deeper (checked at depths 1 and 2).

The full run takes about 1 to 2 hours, mostly because minimax at depth 3 on 9x9
visits about 1 million positions on average (up to about 2 million) and needs
up to about a minute per position.

## Tests

```
python -m unittest discover tests
```

The tests cover:

* **Rules:** pawn jumps and side steps, wall overlap and crossing, walls that would trap a player.
* **Wall shortcut:** the faster BFS check gives exactly the same legal walls as checking every wall.
* **Undo:** undoing a move restores everything.
* **Minimax vs alpha-beta:** alpha-beta always returns the same move and score as minimax.
* **Ordered agent:** it always finds the same best score.
* **Search limits:** time limits work and recorded search trees are consistent.
* **Board clicks:** click detection works for every square and wall slot.
* **Interface smoke test:** every tab is driven with a stand-in for Tkinter. This test only runs when real Tkinter is missing.

## Project structure

| File | Responsibility |
| --- | --- |
| `quoridor/game.py` | Board, pawn moves with jumps, walls, legality (BFS with the shortest-path shortcut), apply/undo, notation, save/load |
| `quoridor/evaluation.py` | The shared evaluation function |
| `quoridor/agents.py` | Minimax, alpha-beta, alpha-beta with ordering, iterative deepening, time limits, metrics, search-tree recording |
| `quoridor/positions.py` | Generates and loads the 36 test positions |
| `quoridor/experiments.py` | Experiment suites, summaries, CSV export |
| `quoridor/gui/geometry.py` | Pixel geometry and click detection for the board |
| `quoridor/gui/common.py` | Board drawing, background worker thread, bar chart, help panel, shared inputs |
| `quoridor/gui/play_tab.py`, `watch_tab.py`, `compare_tab.py`, `search_tab.py`, `experiments_tab.py` | The five tabs |
| `quoridor/gui/help_texts.py` | All explanation texts shown in the app |
| `main.py` | Starts the app |
| `run_experiments.py`, `make_charts.py` | Command-line experiments and charts for the report |
| `tests/` | Unit tests |

The searches run in a background thread, so the window stays responsive. Results
come back to the interface through a queue, because Tkinter may only be used from
the main thread.

## Running in VS Code

1. Install VS Code and its **Python** extension (VS Code suggests it when you open the folder).
2. Open this folder with **File > Open Folder**.
3. Choose a Python interpreter (3.8 or newer) when VS Code asks, or use **Python: Select Interpreter** in the command palette.
4. Open **Run and Debug** (Ctrl+Shift+D, or Cmd+Shift+D on a Mac). Pick one of the ready-made entries and press the green arrow:
   * 1. Run the Quoridor app
   * 2. Run all tests
   * 3. Experiments: quick
   * 4. Experiments: full, for the report
   * 5. Make charts from results
   * 6. Recreate the 36 test positions

The `results/` folder already contains the output of a full run (see `results/RESULTS.md`).
If a long experiment run is interrupted, continue it with `python run_experiments.py --resume`.
