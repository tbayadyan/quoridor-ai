"""The three search agents compared in the project.

1. MinimaxAgent           depth-limited minimax (the baseline)
2. AlphaBetaAgent         the same search with alpha-beta pruning
3. OrderedAlphaBetaAgent  alpha-beta + move ordering + iterative deepening

All three use the same move generator (Quoridor.legal_moves) and the same
evaluation function (evaluation.evaluate), so differences in the results come
from the search alone.

Every agent can be run in two ways:
* fixed depth:  choose_move(game, depth=3)
* time limit:   choose_move(game, time_limit=2.0)  -> iterative deepening,
  returning the best move of the deepest search that finished in time.

Each call returns a SearchResult with the metrics used in the project
(nodes visited, leaf evaluations, cut-offs, time, depth reached) and the
value of every root move. An optional TreeRecorder logs every step of the
search so the "Search view" tab can replay it.
"""

import random
import time
from dataclasses import dataclass, field

from .evaluation import DEFAULT_W, WIN, evaluate, explain, terminal_value

INF = float("inf")


class SearchTimeout(Exception):
    """Raised inside the search when the time budget runs out."""


class TreeTooBig(Exception):
    """Raised when a recorded search tree grows past the recorder's limit."""


def fmt(x):
    if x == INF:
        return "+inf"
    if x == -INF:
        return "-inf"
    if x is None:
        return ""
    return f"{x:g}"



# Results
@dataclass
class RootMove:
    move: tuple
    value: float
    exact: bool = True      # False: alpha-beta only proved "value or lower"


@dataclass
class SearchResult:
    agent: str
    move: tuple = None
    value: float = None
    depth: int = 0                  # deepest search that fully finished
    nodes: int = 0                  # positions visited (all iterations)
    leaves: int = 0                 # evaluations at leaves / finished games
    cutoffs: int = 0                # alpha-beta cut-offs
    time_ms: float = 0.0
    timed_out: bool = False         # time limit hit (normal with iterative deepening)
    stopped: bool = False           # fixed-depth search did not finish in the time cap
    root_moves: list = field(default_factory=list)
    iterations: list = field(default_factory=list)
    pv: list = field(default_factory=list)          # expected line of play

    def top_moves(self, k=5):
        """Best root moves first; moves whose value is only a bound go last."""
        exact = sorted((r for r in self.root_moves if r.exact), key=lambda r: -r.value)
        bounds = sorted((r for r in self.root_moves if not r.exact), key=lambda r: -r.value)
        return (exact + bounds)[:k]


# Search tree recording (for the Search view tab)
class TreeRecorder:
    """Keeps an ordered list of search events that the GUI can replay.

    Event tuples:
      ("iter",  node_id, depth)
      ("enter", node_id, parent_id, move_name, ply, kind, alpha, beta, move_seq)
      ("leaf",  node_id, value, explanation)
      ("exit",  node_id, value, best_child_id)
      ("prune", node_id, [skipped move names], reason)
    kind is "MAX" (the AI to move) or "MIN" (the opponent to move).
    """

    def __init__(self, max_nodes=25000):
        self.events = []
        self.max_nodes = max_nodes
        self.count = 0

    def _new_id(self):
        self.count += 1
        if self.count > self.max_nodes:
            raise TreeTooBig(f"more than {self.max_nodes} nodes")
        return self.count

    def iteration(self, depth):
        nid = self._new_id()
        self.events.append(("iter", nid, depth))
        return nid

    def enter(self, parent, move_name, ply, kind, alpha, beta, move_seq):
        nid = self._new_id()
        self.events.append(("enter", nid, parent, move_name, ply, kind, alpha, beta, move_seq))
        return nid

    def leaf(self, nid, value, text):
        self.events.append(("leaf", nid, value, text))

    def exit(self, nid, value, best_child):
        self.events.append(("exit", nid, value, best_child))

    def prune(self, nid, skipped, reason):
        self.events.append(("prune", nid, skipped, reason))



# Base class
class Agent:
    key = "base"
    name = "Agent"
    short = "?"
    description = ""

    def __init__(self, w=DEFAULT_W):
        self.w = w

    # public 
    def choose_move(self, game, depth=None, time_limit=None, recorder=None,
                    tie_seed=None, time_cap=None, max_depth=20):
        """Pick a move for the side to move in 'game' (the game is not changed).

        depth       fixed search depth in plies (moves of either player)
        time_limit  seconds per move; uses iterative deepening
        recorder    TreeRecorder to log the search 
        tie_seed    shuffles the root moves first, so equal moves are broken
                    randomly but reproducibly (used in AI-vs-AI games)
        time_cap    for fixed-depth searches: give up after this many seconds
        """
        if depth is None and time_limit is None:
            raise ValueError("give a depth or a time limit")
        start = time.perf_counter()
        result = SearchResult(agent=self.name)
        self._reset_counters()
        self.root_player = game.turn
        self.recorder = recorder

        root_moves = game.legal_moves()
        if not root_moves:
            result.time_ms = (time.perf_counter() - start) * 1000
            return result
        if tie_seed is not None:
            random.Random(tie_seed).shuffle(root_moves)

        if time_limit is not None:
            depths = range(1, max_depth + 1)
            deadline = start + time_limit
        else:
            depths = self._fixed_depths(depth)
            deadline = start + time_cap if time_cap else None

        pv = []
        for d in depths:
            # Depth 1 always runs to the end so there is always a move to play.
            self.deadline = deadline if (d > 1 or time_limit is None) else None
            work = game.clone()
            it_start = time.perf_counter()
            nodes_before = self.nodes
            try:
                rec_parent = recorder.iteration(d) if (recorder and self.records_iterations) else None
                move, value, entries, pv = self._search_root(work, d, root_moves, pv, rec_parent)
            except SearchTimeout:
                if self._cancelled:
                    result.stopped = True
                elif time_limit is not None:
                    result.timed_out = True
                else:
                    result.stopped = True
                break
            result.move, result.value, result.root_moves, result.pv = move, value, entries, pv
            result.depth = d
            result.iterations.append({
                "depth": d, "move": move, "value": value,
                "nodes": self.nodes - nodes_before,
                "time_ms": (time.perf_counter() - it_start) * 1000,
            })
            if abs(value) >= WIN - 200:      # forced win or loss found: no need to go deeper
                break
            if self._cancelled:
                result.stopped = True
                break
            if time_limit is not None and time.perf_counter() >= deadline:
                result.timed_out = True
                break

        result.nodes, result.leaves, result.cutoffs = self.nodes, self.leaves, self.cutoffs
        result.time_ms = (time.perf_counter() - start) * 1000
        return result

    # helpers for subclasses 
    records_iterations = False

    def _fixed_depths(self, depth):
        return [depth]

    def _reset_counters(self):
        self.nodes = 0
        self.leaves = 0
        self.cutoffs = 0
        self.deadline = None
        self._cancelled = False

    def cancel(self):
        """Ask a running search (in another thread) to stop as soon as possible."""
        self._cancelled = True

    def _tick(self):
        self.nodes += 1
        if (self.nodes & 63) == 0 and (
                self._cancelled
                or (self.deadline is not None and time.perf_counter() > self.deadline)):
            raise SearchTimeout()

    def _leaf_value(self, g, ply):
        """Value of a finished game or a cut-off position, from the root player's view."""
        self.leaves += 1
        win = g.winner()
        if win is not None:
            return terminal_value(win, self.root_player, ply)
        return evaluate(g, self.root_player, self.w)

    def _leaf_text(self, g):
        win = g.winner()
        if win is not None:
            who = "the AI" if win == self.root_player else "the opponent"
            return f"game over: {who} reached the goal"
        return explain(g, self.root_player, self.w)[1]



# 1. Minimax
class MinimaxAgent(Agent):
    key = "minimax"
    name = "Minimax"
    short = "MM"
    description = ("Looks at every possible move down to the chosen depth. "
                   "The AI picks the highest value, the opponent the lowest.")

    def _search_root(self, g, depth, root_moves, pv, rec_parent):
        rec = self.recorder
        self._tick()
        rid = rec.enter(rec_parent, "root", 0, "MAX", None, None, []) if rec else None
        best, best_move, best_child, entries = -INF, None, None, []
        best_line = []
        for m in root_moves:
            name = g.move_name(m)
            g.apply(m)
            v, line, cid = self._value(g, depth - 1, 1, rid, name, [name])
            g.undo()
            entries.append(RootMove(m, v, True))
            if v > best:
                best, best_move, best_child, best_line = v, m, cid, [m] + line
        if rec:
            rec.exit(rid, best, best_child)
        return best_move, best, entries, best_line

    def _value(self, g, depth, ply, parent, name, seq):
        """Returns (value, best line below this node, recorder id)."""
        self._tick()
        rec = self.recorder
        maximizing = g.turn == self.root_player
        nid = rec.enter(parent, name, ply, "MAX" if maximizing else "MIN", None, None, seq) if rec else None

        moves = None
        if depth > 0 and g.winner() is None:
            moves = g.legal_moves()
        if not moves:
            v = self._leaf_value(g, ply)
            if rec:
                rec.leaf(nid, v, self._leaf_text(g))
                rec.exit(nid, v, None)
            return v, [], nid

        best = -INF if maximizing else INF
        best_line, best_child = [], None
        for m in moves:
            child_name = g.move_name(m)
            g.apply(m)
            v, line, cid = self._value(g, depth - 1, ply + 1, nid, child_name, seq + [child_name] if rec else seq)
            g.undo()
            if (v > best) if maximizing else (v < best):
                best, best_line, best_child = v, [m] + line, cid
        if rec:
            rec.exit(nid, best, best_child)
        return best, best_line, nid



# 2. Alpha-beta
class AlphaBetaAgent(Agent):
    key = "alphabeta"
    name = "Alpha-beta"
    short = "AB"
    description = ("Same search as minimax, but skips branches that cannot change "
                   "the decision. Picks the same move as minimax, faster.")
    use_ordering = False

    def _order(self, g, moves, pv_move):
        return moves

    def _search_root(self, g, depth, root_moves, pv, rec_parent):
        rec = self.recorder
        self._tick()
        alpha, beta = -INF, INF
        rid = rec.enter(rec_parent, "root", 0, "MAX", alpha, beta, []) if rec else None
        moves = self._order(g, list(root_moves), pv[0] if pv else None) if self.use_ordering else root_moves
        best, best_move, best_child, best_line = -INF, None, None, []
        entries = []
        for m in moves:
            name = g.move_name(m)
            g.apply(m)
            follow = pv[1:] if (self.use_ordering and pv and pv[0] == m) else None
            v, line, cid = self._ab(g, depth - 1, 1, alpha, beta, rid, name, [name], follow)
            g.undo()
            # A move that does not beat alpha was cut off early inside: its value
            # is only an upper bound ("this move is worth at most v").
            entries.append(RootMove(m, v, exact=(v > alpha or alpha == -INF)))
            if v > best:
                best, best_move, best_child, best_line = v, m, cid, [m] + line
                alpha = max(alpha, best)
        if rec:
            rec.exit(rid, best, best_child)
        return best_move, best, entries, best_line

    def _ab(self, g, depth, ply, alpha, beta, parent, name, seq, pv):
        """Alpha-beta as in AIMA Fig. 6.7. Returns (value, best line, recorder id).

        alpha = best value the AI (MAX) is already sure to get on this path
        beta  = best value the opponent (MIN) is already sure to get
        """
        self._tick()
        rec = self.recorder
        maximizing = g.turn == self.root_player
        nid = rec.enter(parent, name, ply, "MAX" if maximizing else "MIN", alpha, beta, seq) if rec else None

        moves = None
        if depth > 0 and g.winner() is None:
            moves = g.legal_moves()
        if not moves:
            v = self._leaf_value(g, ply)
            if rec:
                rec.leaf(nid, v, self._leaf_text(g))
                rec.exit(nid, v, None)
            return v, [], nid

        if self.use_ordering:
            moves = self._order(g, moves, pv[0] if pv else None)

        best_line, best_child = [], None
        if maximizing:
            v = -INF
            for i, m in enumerate(moves):
                child_name = g.move_name(m)
                follow = pv[1:] if (pv and pv[0] == m) else None
                g.apply(m)
                v2, line, cid = self._ab(g, depth - 1, ply + 1, alpha, beta, nid, child_name,
                                         seq + [child_name] if rec else seq, follow)
                g.undo()
                if v2 > v:
                    v, best_line, best_child = v2, [m] + line, cid
                    alpha = max(alpha, v)
                if v >= beta:
                    self.cutoffs += 1
                    if rec:
                        rest = [g.move_name(x) for x in moves[i + 1:]]
                        rec.prune(nid, rest,
                                  f"Cut: this MAX node already has {fmt(v)} >= beta {fmt(beta)}. "
                                  f"The MIN player above can already hold the score to {fmt(beta)}, "
                                  f"so it will never let the game come here. "
                                  f"{len(rest)} remaining move(s) skipped.")
                    break
        else:
            v = INF
            for i, m in enumerate(moves):
                child_name = g.move_name(m)
                follow = pv[1:] if (pv and pv[0] == m) else None
                g.apply(m)
                v2, line, cid = self._ab(g, depth - 1, ply + 1, alpha, beta, nid, child_name,
                                         seq + [child_name] if rec else seq, follow)
                g.undo()
                if v2 < v:
                    v, best_line, best_child = v2, [m] + line, cid
                    beta = min(beta, v)
                if v <= alpha:
                    self.cutoffs += 1
                    if rec:
                        rest = [g.move_name(x) for x in moves[i + 1:]]
                        rec.prune(nid, rest,
                                  f"Cut: this MIN node already has {fmt(v)} <= alpha {fmt(alpha)}. "
                                  f"The MAX player above can already get {fmt(alpha)}, "
                                  f"so it will never choose this branch. "
                                  f"{len(rest)} remaining move(s) skipped.")
                    break
        if rec:
            rec.exit(nid, v, best_child)
        return v, best_line, nid



# 3. Alpha-beta with move ordering and iterative deepening
class OrderedAlphaBetaAgent(AlphaBetaAgent):
    key = "ordered"
    name = "Alpha-beta + ordering"
    short = "AB+O"
    description = ("Alpha-beta that tries the most promising moves first, and "
                   "searches depth 1, 2, 3... reusing the best line found so far.")
    use_ordering = True
    records_iterations = True

    def _fixed_depths(self, depth):
        # Iterative deepening is part of this agent even at a fixed depth:
        # each shallower search gives a better move order for the next one.
        return list(range(1, depth + 1))

    def _order(self, g, moves, pv_move):
        """Most promising moves first.

        0. the best move from the previous, shallower search (if any)
        1. pawn moves that make our own path shorter
        2. walls that block a step of the opponent's shortest path
           (only these can make the opponent's route longer), the ones
           closest to the opponent's pawn first
        3. other pawn moves
        4. all other walls
        """
        me = g.turn
        dist = g.distance_map(me)
        here = dist[g.pos[me]]
        opp_path = g.shortest_path(1 - me) or []
        step_index = {}
        for i, (a, b) in enumerate(zip(opp_path, opp_path[1:])):
            step_index[(a, b)] = i
            step_index[(b, a)] = i

        def priority(m):
            kind, x = m
            if m == pv_move:
                return (0, 0)
            if kind == 'P':
                return (1, dist[x]) if dist[x] < here else (3, dist[x])
            best = None
            for cell, d in g.wall_edges(kind, x):
                other = cell + g.delta[d]
                idx = step_index.get((cell, other))
                if idx is not None and (best is None or idx < best):
                    best = idx
            if best is not None:
                return (2, best)
            return (4, 0)

        return sorted(moves, key=priority)


AGENT_CLASSES = (MinimaxAgent, AlphaBetaAgent, OrderedAlphaBetaAgent)
AGENTS = {cls.key: cls for cls in AGENT_CLASSES}


def make_agent(key, w=DEFAULT_W):
    return AGENTS[key](w)
