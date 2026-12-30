"""Experiments: run all three agents on the same test positions and games.

Two suites:

1. Positions suite (fixed depth and fixed time) on the 36 shared positions
   * nodes visited, leaf evaluations, cut-offs
   * decision time (median of several runs)
   * pruning percentage = (1 - nodes / minimax nodes) x 100, same position and depth
   * depth reached within a time limit
   * same move / same value as minimax (correctness check)
   * optional move quality: does the move match an alpha-beta search 2 plies deeper?

2. Games suite: AI-vs-AI games with equal time per move. Every pair of agents
   plays from the same opening positions, each agent playing both sides.
   * wins, losses, draws, game length, average depth reached per move

Run from the command line (see run_experiments.py) or from the GUI's
Experiments tab. Results are written as CSV files.
"""

import csv
import itertools
import os
import statistics
import time

from .agents import AGENTS, AlphaBetaAgent, OrderedAlphaBetaAgent
from .evaluation import WIN
from .positions import load, to_game

AGENT_KEYS = ("minimax", "alphabeta", "ordered")
RESULTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")

# Settings used for the final report. "quick" is for trying things out.
PRESETS = {
    "full": {
        "sizes": (5, 7, 9),
        "depths": (1, 2, 3),
        "runs": 5,                # repeat fast searches 5 times and keep the median time
        "repeat_below_ms": 2000,  # searches slower than this are timed once
        "time_cap": 120.0,        # give up on one fixed-depth search after this many seconds
        "time_limits": (1.0,),    # for "depth reached within a time limit"
        "quality": True,
        "quality_max_depth": 2,   # compare with a search 2 plies deeper (up to depth 4)
        "game_time": 1.0,         # seconds per move in AI-vs-AI games
        "game_starts": 4,         # opening positions used as game starts (per board)
        "max_plies": 200,
    },
    "quick": {
        "sizes": (5, 7),
        "depths": (1, 2, 3),
        "runs": 1,
        "repeat_below_ms": 0,
        "time_cap": 20.0,
        "time_limits": (0.5,),
        "quality": False,
        "game_time": 0.3,
        "game_starts": 2,
        "max_plies": 150,
    },
}


class Stop(Exception):
    """Raised when the user presses Stop in the GUI."""


def _check(stop_event):
    if stop_event is not None and stop_event.is_set():
        raise Stop()



# Suite 1: shared positions
def run_positions(settings, positions=None, progress=None, stop_event=None):
    """Fixed-depth and fixed-time searches. Returns a list of row dicts."""
    positions = positions or load()
    positions = [p for p in positions if p["size"] in settings["sizes"]]
    agents = {k: AGENTS[k]() for k in AGENT_KEYS}
    reference = OrderedAlphaBetaAgent()
    rows = []
    jobs = len(positions) * (len(settings["depths"]) + len(settings["time_limits"]))
    try:
        _positions_loop(settings, positions, agents, reference, rows, jobs, progress, stop_event)
    except Stop:
        pass            # keep the rows finished so far
    return rows


def _positions_loop(settings, positions, agents, reference, rows, jobs, progress, stop_event):
    done = 0
    for pos in positions:
        game = to_game(pos)
        legal = len(game.legal_moves())

        # fixed depth
        for depth in settings["depths"]:
            _check(stop_event)
            done += 1
            if progress:
                progress(done, jobs, f"{pos['id']}  depth {depth}")
            mm_nodes = mm_move = mm_value = None
            depth_rows = []
            for key, agent in agents.items():
                _check(stop_event)
                result = agent.choose_move(game, depth=depth, time_cap=settings["time_cap"])
                times = [result.time_ms]
                if not result.stopped and result.time_ms < settings["repeat_below_ms"]:
                    for _ in range(settings["runs"] - 1):
                        times.append(agent.choose_move(game, depth=depth).time_ms)
                row = _base_row(pos, legal, key, "depth", depth)
                row.update({
                    "move": game.move_name(result.move) if result.move else "",
                    "value": "" if result.stopped else result.value,
                    "nodes": result.nodes,
                    "leaves": result.leaves,
                    "cutoffs": result.cutoffs,
                    "time_ms": round(statistics.median(times), 3),
                    "runs": len(times),
                    "depth_reached": result.depth,
                    "stopped": int(result.stopped),
                })
                if key == "minimax" and not result.stopped:
                    mm_nodes, mm_move, mm_value = result.nodes, result.move, result.value
                depth_rows.append((row, result))

            for row, result in depth_rows:
                if mm_nodes and not result.stopped:
                    row["pruning_pct"] = round((1 - result.nodes / mm_nodes) * 100, 2)
                    row["same_move_as_minimax"] = int(result.move == mm_move)
                    row["same_value_as_minimax"] = int(result.value == mm_value)
                else:
                    row["pruning_pct"] = row["same_move_as_minimax"] = row["same_value_as_minimax"] = ""
                if (settings["quality"] and not result.stopped
                        and depth <= settings.get("quality_max_depth", depth)):
                    row.update(_move_quality(game, result.move, depth + 2, reference,
                                             settings["time_cap"]))
                rows.append(row)

        # fixed time: how deep does each agent get?
        for limit in settings["time_limits"]:
            _check(stop_event)
            done += 1
            if progress:
                progress(done, jobs, f"{pos['id']}  {limit:g} s per move")
            for key, agent in agents.items():
                result = agent.choose_move(game, time_limit=limit)
                row = _base_row(pos, legal, key, "time", limit)
                row.update({
                    "move": game.move_name(result.move) if result.move else "",
                    "value": result.value,
                    "nodes": result.nodes,
                    "leaves": result.leaves,
                    "cutoffs": result.cutoffs,
                    "time_ms": round(result.time_ms, 3),
                    "runs": 1,
                    "depth_reached": result.depth,
                    "stopped": 0,
                })
                rows.append(row)


def _base_row(pos, legal, key, mode, setting):
    return {
        "position": pos["id"], "size": pos["size"], "phase": pos["phase"],
        "legal_moves": legal, "walls_left": pos["walls_left"],
        "agent": AGENTS[key].name, "agent_key": key, "mode": mode, "setting": setting,
    }


def _move_quality(game, move, ref_depth, reference, time_cap):
    """Compare a move with the result of a deeper alpha-beta search.

    quality_loss = (deeper search's best value) - (deeper search's value of our move).
    0 means the move is as good as the deeper search's choice.
    """
    best = reference.choose_move(game, depth=ref_depth, time_cap=time_cap)
    if best.stopped:
        return {"ref_depth": ref_depth, "matches_deeper": "", "quality_loss": ""}
    if move == best.move:
        return {"ref_depth": ref_depth, "matches_deeper": 1, "quality_loss": 0}
    # Value of our move at the reference depth: search only that root move.
    g = game.clone()
    g.apply(move)
    if g.is_over():
        ours = WIN - 1
    else:
        reply = AlphaBetaAgent().choose_move(g, depth=ref_depth - 1, time_cap=time_cap)
        if reply.stopped:
            return {"ref_depth": ref_depth, "matches_deeper": "", "quality_loss": ""}
        ours = -reply.value     # the reply's value is from the opponent's side
        # A win/loss score counts plies from where the search started. The reply
        # search started one ply later, so add that ply back (a win 1 ply later
        # is worth 1 less), otherwise a slower win would look as good as a faster one.
        if ours >= WIN - 200:
            ours -= 1
        elif ours <= -WIN + 200:
            ours += 1
    loss = round(max(0.0, best.value - ours), 3)
    return {"ref_depth": ref_depth, "matches_deeper": int(loss == 0), "quality_loss": loss}



# Suite 2: AI-vs-AI games with equal time per move
def play_game(game, agents, time_per_move, max_plies, tie_seed=0, on_move=None, stop_event=None):
    """Play until someone wins or max_plies. agents = (agent for P1, agent for P2)."""
    game = game.clone()
    stats = {0: {"moves": 0, "depth": 0, "nodes": 0, "time_ms": 0.0},
             1: {"moves": 0, "depth": 0, "nodes": 0, "time_ms": 0.0}}
    seen = {}
    while not game.is_over() and game.ply < max_plies:
        _check(stop_event)
        side = game.turn
        result = agents[side].choose_move(game, time_limit=time_per_move,
                                          tie_seed=tie_seed * 1000 + game.ply)
        s = stats[side]
        s["moves"] += 1
        s["depth"] += result.depth
        s["nodes"] += result.nodes
        s["time_ms"] += result.time_ms
        game.apply(result.move)
        if on_move:
            on_move(game, result)
        key = game.key()
        seen[key] = seen.get(key, 0) + 1
        if seen[key] >= 3:          # same position three times: call it a draw
            break
    return game, stats


def run_games(settings, positions=None, progress=None, stop_event=None):
    positions = positions or load()
    rows = []
    pairs = list(itertools.combinations(AGENT_KEYS, 2))
    jobs = []
    for size in settings["sizes"]:
        starts = [p for p in positions if p["size"] == size and p["phase"] == "opening"]
        for pos in starts[:settings["game_starts"]]:
            for a, b in pairs:
                jobs.append((pos, a, b))
                jobs.append((pos, b, a))
    try:
        _games_loop(settings, jobs, rows, progress, stop_event)
    except Stop:
        pass            # keep the games finished so far
    return rows


def _games_loop(settings, jobs, rows, progress, stop_event):
    for i, (pos, k1, k2) in enumerate(jobs, 1):
        _check(stop_event)
        if progress:
            progress(i, len(jobs), f"{pos['id']}: {AGENTS[k1].name} vs {AGENTS[k2].name}")
        start = to_game(pos)
        agents = (AGENTS[k1](), AGENTS[k2]())
        # The position's side to move plays agent 0's role ("first agent").
        order = (agents[0], agents[1]) if start.turn == 0 else (agents[1], agents[0])
        keys = (k1, k2) if start.turn == 0 else (k2, k1)
        t0 = time.perf_counter()
        end, stats = play_game(start, order, settings["game_time"], settings["max_plies"],
                               tie_seed=i, stop_event=stop_event)
        winner = end.winner()
        row = {
            "start_position": pos["id"], "size": pos["size"],
            "player1_agent": AGENTS[keys[0]].name, "player2_agent": AGENTS[keys[1]].name,
            "time_per_move": settings["game_time"],
            "winner_agent": AGENTS[keys[winner]].name if winner is not None else "draw",
            "plies": end.ply - start.ply,
            "seconds": round(time.perf_counter() - t0, 1),
        }
        for side, label in ((0, "p1"), (1, "p2")):
            s = stats[side]
            m = max(1, s["moves"])
            row[f"{label}_avg_depth"] = round(s["depth"] / m, 2)
            row[f"{label}_avg_nodes"] = round(s["nodes"] / m, 1)
            row[f"{label}_avg_time_ms"] = round(s["time_ms"] / m, 1)
        rows.append(row)



# Summaries
def summarize_positions(rows):
    """Average / min / max per board size, agent and depth (or time limit)."""
    groups = {}
    for r in rows:
        groups.setdefault((r["size"], r["mode"], r["setting"], r["agent"]), []).append(r)
    out = []
    for (size, mode, setting, agent), rs in sorted(groups.items(),
                                                   key=lambda kv: (kv[0][0], kv[0][1], kv[0][2],
                                                                   [AGENTS[k].name for k in AGENT_KEYS].index(kv[0][3]))):
        done = [r for r in rs if not r["stopped"]]
        nodes = [r["nodes"] for r in done] or [0]
        times = [r["time_ms"] for r in done] or [0]
        prun = [r["pruning_pct"] for r in done if r.get("pruning_pct", "") != ""]
        same = [r["same_move_as_minimax"] for r in done if r.get("same_move_as_minimax", "") != ""]
        sval = [r["same_value_as_minimax"] for r in done if r.get("same_value_as_minimax", "") != ""]
        qual = [r["matches_deeper"] for r in done if r.get("matches_deeper", "") != ""]
        depths = [r["depth_reached"] for r in rs]
        out.append({
            "size": size, "mode": mode, "setting": setting, "agent": agent,
            "positions": len(rs), "finished": len(done),
            "avg_nodes": round(statistics.mean(nodes), 1),
            "min_nodes": min(nodes), "max_nodes": max(nodes),
            "avg_time_ms": round(statistics.mean(times), 2),
            "median_time_ms": round(statistics.median(times), 2),
            "max_time_ms": round(max(times), 2),
            "avg_pruning_pct": round(statistics.mean(prun), 2) if prun else "",
            "same_move_as_minimax_pct": round(100 * statistics.mean(same), 1) if same else "",
            "same_value_as_minimax_pct": round(100 * statistics.mean(sval), 1) if sval else "",
            "matches_deeper_pct": round(100 * statistics.mean(qual), 1) if qual else "",
            "avg_depth_reached": round(statistics.mean(depths), 2) if depths else "",
            "min_depth_reached": min(depths) if depths else "",
            "max_depth_reached": max(depths) if depths else "",
        })
    return out


def summarize_games(rows):
    """Wins / losses / draws and average depth per board size and agent."""
    out = []
    sizes = sorted({r["size"] for r in rows})
    names = [AGENTS[k].name for k in AGENT_KEYS]
    for size in sizes:
        rs = [r for r in rows if r["size"] == size]
        for name in names:
            games = wins = losses = draws = 0
            depth_sum = depth_n = 0
            plies = []
            for r in rs:
                for side in ("p1", "p2"):
                    if r[f"{'player1' if side == 'p1' else 'player2'}_agent"] == name:
                        games += 1
                        plies.append(r["plies"])
                        depth_sum += r[f"{side}_avg_depth"]
                        depth_n += 1
                        if r["winner_agent"] == "draw":
                            draws += 1
                        elif r["winner_agent"] == name and r["player1_agent"] != r["player2_agent"]:
                            wins += 1
                        else:
                            losses += 1
            if games:
                out.append({
                    "size": size, "agent": name, "games": games, "wins": wins,
                    "losses": losses, "draws": draws,
                    "win_rate_pct": round(100 * wins / games, 1),
                    "avg_game_length": round(statistics.mean(plies), 1),
                    "avg_depth_per_move": round(depth_sum / depth_n, 2) if depth_n else "",
                })
    return out


def write_csv(rows, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if not rows:
        open(path, "w").close()
        return path
    fields = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path
