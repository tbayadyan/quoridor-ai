"""All explanation texts shown in the app, kept in one place."""

RULES = """\
GOAL
Be the first to move your pawn to any square of the opposite side.
Player 1 (blue) starts at the bottom and moves first. Player 2 (red) starts at the top.

ON YOUR TURN do ONE of these:
1. Move your pawn one square forward, backward, left or right.
   Diagonal steps are not allowed.
2. Place a wall. A wall is two squares long and goes in the grooves
   between squares. You have a limited number of walls
   (9x9: 10 each, 7x7: 7 each, 5x5: 4 each).

JUMPING (the rule new players often get wrong)
* If the other pawn stands right next to you, you may jump straight over it.
* If a wall or the board edge is behind the other pawn, you cannot jump
  straight. Instead you may step to the square on its left or right side.
  This is the only diagonal step in the game.

WALL RULES
* Walls cannot overlap or cross another wall.
* A wall may never cut a player off completely: both players must always
  have at least one path to their goal.
"""

ALGORITHMS = """\
All three agents use the same list of legal moves and the same evaluation
function. Only the way they search is different.

1. MINIMAX (baseline)
The AI imagines every move it can make, every reply of the opponent, and so
on, down to a fixed depth (number of moves ahead). At the bottom it scores the
positions with the evaluation function. Going back up, the AI (MAX) takes the
highest score and the opponent (MIN) the lowest. Minimax looks at every
single position, so the work grows like b^d (b = moves per turn, d = depth).

2. ALPHA-BETA PRUNING
The same search, with two running bounds:
  alpha = the best score the AI is already sure to get
  beta  = the best score the opponent is already sure to get
When a branch can no longer change the final decision, the rest of it is
skipped ("pruned"). Alpha-beta always picks the same move as minimax at the
same depth, but it visits far fewer positions.

3. ALPHA-BETA + MOVE ORDERING (+ iterative deepening)
Pruning works best when good moves are tried first. This agent tries:
  first the best move found by the previous, shallower search,
  then pawn moves that shorten its own path,
  then walls that block the opponent's shortest path (closest first),
  then everything else.
It searches depth 1, then 2, then 3 ... (iterative deepening). With a time
limit it plays the move of the deepest search that finished in time.

WITH A TIME LIMIT all three agents use iterative deepening, so a faster
agent simply gets deeper in the same time.
"""

EVALUATION = """\
score = (opponent's shortest path - AI's shortest path)
        + w x (AI's walls left - opponent's walls left),   w = 0.5

Shortest paths are found with breadth-first search (BFS).
A won game is worth +1000 and a lost game -1000 (a quicker win scores a
little higher), so a real win always beats any heuristic score.
"""

EVAL_SHORT = ("score = (opp path - AI path) + 0.5 x (AI walls - opp walls);  "
              "win = +1000, loss = -1000")

PLAY = """\
Pick a board size, an opponent and its strength, then press New game.
* Click a square to move your pawn. Legal squares have a small dot.
* Click a groove between squares to place a wall: a horizontal groove gives a
  horizontal wall, a vertical groove a vertical wall. Where two grooves
  cross, the wall is always horizontal. The preview is green if the wall is legal and red
  (with the reason) if it is not.
* The dashed lines are each player's current shortest path.
* After the AI moves, the panel shows its 5 best moves and their scores.
  "<= x" means alpha-beta stopped early: the move is worth at most x.
"""

WATCH = """\
Choose an agent for each player and press Start. Pause, Step (one move) and
the speed slider control the game. The table lists every move with the depth
the agent reached, the positions it visited and the time it used.
With a time limit, faster agents search deeper in the same time. That is the
fair way to see whether the speed of alpha-beta turns into better play.
"""

COMPARE = """\
Pick a position (the start, the current Play position or one of the 36 test
positions) and a depth or time limit, then press Run all three.
* On the board each agent's chosen move is drawn in its own color.
* The table shows the metrics. Pruning % = share of minimax's nodes that the
  agent did NOT need to visit. The ordered agent's count includes all its
  iterative-deepening rounds (depth 1, 2, ...).
* At the same depth minimax and alpha-beta must agree on the move. The
  ordered agent always finds the same score, but if several moves are
  equally good it may pick a different one of them.
Minimax on 9x9 at depth 3 can take up to about a minute; searches stop after 120 s.
"""

SEARCH = """\
This tab shows HOW the algorithms search. Use a small board (5x5) and depth
2 or 3, otherwise the tree is too big to read.
* Step plays the search one position at a time, in the order the agent
  visits them. Both trees move together, so you can see alpha-beta finish
  much earlier than minimax.
* MAX rows are the AI's turn, MIN rows the opponent's turn.
  Value = the score backed up so far. alpha / beta = the bounds when the
  node was visited.
* Grey rows were skipped (pruned). Their note explains which bound caused
  the cut.
* Click any row to see that position on the small board, with the moves
  that lead there numbered.
* For the ordered agent each iteration of iterative deepening (depth 1,
  depth 2, ...) is a separate top-level row.
* "Root moves by value" lists the first moves sorted by score (useful on
  9x9 where the tree is too wide to read).
"""

EXPERIMENTS = """\
Runs all agents on the shared test positions (12 per board size: opening,
middle game, late game) and plays AI-vs-AI games with equal time per move.
* Quick: 5x5 and 7x7, one run each, short games. A few minutes.
* Full (report): all sizes, 5 timing runs, 1 s per move. Can take an hour or
  more. You can also run it from a terminal:  python run_experiments.py
Metrics: nodes visited, decision time, pruning %, depth reached within a
time limit, game results (and how often the move matches a deeper search, depths 1-2).
Save CSV writes the raw data and the summaries for the report.
Load saved results shows the full run stored in the results folder
(useful for a demo, because the full run itself takes 1-2 hours).
"""
