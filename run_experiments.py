"""Run the experiments from the command line and save CSV files in results/.

Examples
    python run_experiments.py                    # everything, report settings
    python run_experiments.py --quick            # small, fast version to try it out
    python run_experiments.py --suite positions  # only the 36 shared positions
    python run_experiments.py --suite games      # only AI-vs-AI games
    python run_experiments.py --sizes 5 7        # only some board sizes
    python run_experiments.py --resume           # continue a run that was interrupted

The full run takes a while (minimax at depth 3 on 9x9 needs up to about a
minute per position). Progress is saved after every position and every group of
games in results/progress.json, so an interrupted run can be continued with
--resume.
"""

import argparse
import json
import os
import sys
import time

from quoridor.experiments import (PRESETS, RESULTS_DIR, run_games, run_positions,
                                  summarize_games, summarize_positions, write_csv)
from quoridor.positions import load


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="small, fast settings")
    parser.add_argument("--suite", choices=("positions", "games", "all"), default="all")
    parser.add_argument("--sizes", type=int, nargs="+", choices=(5, 7, 9))
    parser.add_argument("--game-time", type=float, help="seconds per move in games")
    parser.add_argument("--no-quality", action="store_true",
                        help="skip the 'matches a deeper search' check (faster)")
    parser.add_argument("--resume", action="store_true",
                        help="continue from results/progress.json")
    parser.add_argument("--max-minutes", type=float,
                        help="stop (and save) after about this many minutes; use --resume later")
    parser.add_argument("--out", default=RESULTS_DIR, help="folder for the CSV files")
    args = parser.parse_args()

    settings = dict(PRESETS["quick" if args.quick else "full"])
    if args.sizes:
        settings["sizes"] = tuple(args.sizes)
    if args.game_time:
        settings["game_time"] = args.game_time
    if args.no_quality:
        settings["quality"] = False

    os.makedirs(args.out, exist_ok=True)
    progress_file = os.path.join(args.out, "progress.json")
    state = {"positions_done": [], "position_rows": [], "games_done": [], "game_rows": []}
    if args.resume and os.path.exists(progress_file):
        with open(progress_file, encoding="utf-8") as f:
            state = json.load(f)
        print(f"Resuming: {len(state['positions_done'])} positions and "
              f"{len(state['games_done'])} game groups already done.")

    def save_state():
        tmp = progress_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(tmp, progress_file)

    start = time.time()

    def out_of_time():
        return args.max_minutes is not None and time.time() - start > args.max_minutes * 60

    all_positions = [p for p in load() if p["size"] in settings["sizes"]]
    finished = True

    if args.suite in ("positions", "all"):
        todo = [p for p in all_positions if p["id"] not in state["positions_done"]]
        print(f"== Positions suite: {len(todo)} of {len(all_positions)} positions to do ==", flush=True)
        for i, pos in enumerate(todo, 1):
            if out_of_time():
                finished = False
                break

            def progress(_j, _n, text, i=i):
                print(f"[{i:>2}/{len(todo)}] {time.time() - start:7.0f}s  {text}", flush=True)

            rows = run_positions(settings, positions=[pos], progress=progress)
            state["position_rows"].extend(rows)
            state["positions_done"].append(pos["id"])
            save_state()

    if args.suite in ("games", "all") and finished:
        starts = []
        for size in settings["sizes"]:
            starts += [p for p in all_positions
                       if p["size"] == size and p["phase"] == "opening"][:settings["game_starts"]]
        todo = [p for p in starts if p["id"] not in state["games_done"]]
        print(f"== Games suite: {len(todo)} of {len(starts)} start positions to do "
              f"(6 games each) ==", flush=True)
        for i, pos in enumerate(todo, 1):
            if out_of_time():
                finished = False
                break
            one = dict(settings, sizes=(pos["size"],), game_starts=1)

            def progress(j, n, text, i=i):
                print(f"[{i:>2}/{len(todo)} game {j}/{n}] {time.time() - start:7.0f}s  {text}",
                      flush=True)

            rows = run_games(one, positions=[pos], progress=progress)
            state["game_rows"].extend(rows)
            state["games_done"].append(pos["id"])
            save_state()

    if not finished:
        print(f"Stopped after {args.max_minutes:g} minutes. Run again with --resume to continue.")
        return 0

    if state["position_rows"]:
        rows = state["position_rows"]
        print("saved", write_csv(rows, os.path.join(args.out, "positions_raw.csv")))
        print("saved", write_csv(summarize_positions(rows), os.path.join(args.out, "positions_summary.csv")))
    if state["game_rows"]:
        rows = state["game_rows"]
        print("saved", write_csv(rows, os.path.join(args.out, "games_raw.csv")))
        print("saved", write_csv(summarize_games(rows), os.path.join(args.out, "games_summary.csv")))
    print(f"Done in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
