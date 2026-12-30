# Results of the full experiment run

These files are the output of `python run_experiments.py` (the "Full (report)" preset).
The charts were made with `python make_charts.py`. To see the same tables and charts in
the app, open the Experiments tab and press **Load saved results (full run)**.

| File | Contents |
|---|---|
| `positions_raw.csv` | one row per (test position, agent, depth or time limit) |
| `positions_summary.csv` | averages per board size, setting and agent |
| `games_raw.csv` | one row per AI-vs-AI game |
| `games_summary.csv` | wins, losses and depth per board size and agent |
| `test_positions_list.txt` | the 36 shared test positions (12 per board size) |
| `*.png` | charts for the report |

Setup: 12 test positions per board size (opening, middle game, late game), fixed depths
1 to 3 and a time limit of 1 s per move. Games: 1 s per move, every pair of agents plays
from the same openings, each agent playing both sides (16 games per agent per board size).

## 1. Positions visited at a fixed depth (average of 12 positions)

| Board | Depth | Minimax | Alpha-beta | Alpha-beta + ordering |
|---|---|---:|---:|---:|
| 5x5 | 2 | 528 | 97 | 93 |
| 5x5 | 3 | 13,016 | 1,187 | 745 |
| 7x7 | 2 | 2,878 | 196 | 193 |
| 7x7 | 3 | 168,038 | 4,833 | 3,201 |
| 9x9 | 2 | 10,048 | 834 | 454 |
| 9x9 | 3 | 1,089,314 | 21,851 | 13,301 |

On 9x9 at depth 3 alpha-beta visits about 50 times fewer positions than minimax, and
move ordering cuts another 39%. The ordered agent's count includes all its
iterative-deepening rounds (depth 1, 2 and 3).

## 2. Pruning and correctness at depth 3

| Board | Alpha-beta pruning % | Ordering pruning % | Same value as minimax |
|---|---:|---:|---:|
| 5x5 | 63% | 63% | 100% |
| 7x7 | 84% | 83% | 100% |
| 9x9 | 90% | 90% | 100% |

(Pruning % here is the average over positions of the share of the search that was cut,
as reported by each agent.) Alpha-beta always chose the same move as minimax. The ordered
agent always found the same value; where several moves were equally good it sometimes
picked a different one of them (83-92% same move).

## 3. Decision time at depth 3 (average)

| Board | Minimax | Alpha-beta | Alpha-beta + ordering |
|---|---:|---:|---:|
| 5x5 | 0.07 s | 0.009 s | 0.007 s |
| 7x7 | 1.7 s | 0.06 s | 0.05 s |
| 9x9 | 16.3 s | 0.48 s | 0.28 s |

## 4. Depth reached in 1 second (average)

| Board | Minimax | Alpha-beta | Alpha-beta + ordering |
|---|---:|---:|---:|
| 5x5 | 4.7 | 5.9 | 6.3 |
| 7x7 | 3.3 | 4.9 | 5.5 |
| 9x9 | 2.3 | 3.2 | 3.3 |

## 5. AI-vs-AI games, 1 s per move (16 games per agent per board)

| Board | Minimax | Alpha-beta | Alpha-beta + ordering |
|---|---:|---:|---:|
| 5x5 | 12.5% (depth 5.4) | 68.8% (depth 6.1) | 68.8% (depth 7.1) |
| 7x7 | 6.2% (depth 4.1) | 43.8% (depth 5.6) | 100% (depth 5.9) |
| 9x9 | 25.0% (depth 3.6) | 68.8% (depth 5.5) | 56.2% (depth 5.8) |

Win rate, with the average search depth per move in brackets. No game was a draw.
With 1 s per move the faster agents search 1.5 to 2 moves deeper and win most games.
With only 16 games a few results move a percentage a lot: the 9x9 difference between
the two alpha-beta agents (11 wins against 9) is within that noise.

## Notes

* This run checked move quality (same move as a search 2 plies deeper) at depths 1 to 3.
  The current code checks it only at depths 1 and 2 (`quality_max_depth`), because the
  check at depth 3 means a depth-5 search and makes the full run much longer.
* Timings depend on the computer; the node counts do not.
