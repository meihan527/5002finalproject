import argparse
import ast
import csv
import hashlib
import importlib.util
import inspect
import json
import operator
from pathlib import Path
import sys
import textwrap
import time

import numpy as np

import project_uct as rules


SEEDS = list(range(5002, 5012))
BUDGET = 1.75
ROOT = Path(__file__).resolve().parent


def load_strategy(path):
    path = path.resolve()
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if not callable(getattr(module, "best_move", None)):
        raise ValueError(f"{path.name} must define best_move(state, color)")
    return module


def with_budget(module):
    tree = ast.parse(textwrap.dedent(inspect.getsource(module.best_move)))
    assignments = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "deadline" for target in node.targets)
    ]
    if len(assignments) != 1:
        raise ValueError(f"{module.__name__}.best_move must assign deadline = started + seconds once")
    value = assignments[0].value
    if not (isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add)
            and isinstance(value.left, ast.Name) and value.left.id == "started"
            and isinstance(value.right, ast.Constant) and isinstance(value.right.value, (int, float))):
        raise ValueError(f"{module.__name__}.best_move must use deadline = started + a numeric constant")
    value.right = ast.Constant(value=BUDGET)
    namespace = dict(vars(module))
    # The shared budget changes only the in-memory function, not the strategy file.
    exec(compile(ast.fix_missing_locations(tree), module.__file__, "exec"), namespace)
    return namespace["best_move"]


def create_state(seed):
    random = np.random.RandomState(seed)
    rows, cols = rules.NUM_OF_ROWS, rules.NUM_OF_COLS
    return (
        np.zeros((rows, cols), dtype=int),
        random.random_sample((rows, cols - 1)) < rules.CONNECTIVITY_HORIZONTAL,
        random.random_sample((rows - 1, cols)) < rules.CONNECTIVITY_VERTICAL,
    )


def summarize(games, names):
    stats = {}
    for name in names:
        selected = [game for game in games if name in (game["black"], game["white"])]
        turns = [move for game in selected for move in game["moves"] if move["agent"] == name]
        wins = sum(game["winner"] == name for game in selected)
        stats[name] = {
            "games": len(selected),
            "wins": wins,
            "win_rate": wins / len(selected) if selected else None,
            "black_games": sum(game["black"] == name for game in selected),
            "black_wins": sum(game["black"] == name and game["winner"] == name for game in selected),
            "white_games": sum(game["white"] == name for game in selected),
            "white_wins": sum(game["white"] == name and game["winner"] == name for game in selected),
            "moves": len(turns),
            "total_thinking_seconds": sum(move["seconds"] for move in turns),
            "mean_move_seconds": sum(move["seconds"] for move in turns) / len(turns) if turns else None,
        }
    return stats


def save(path, results):
    results["summary"] = summarize(results["games"], results["config"]["strategy_files"])
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(results, indent=2), encoding="utf-8")
    # Windows readers can briefly block atomic file replacement.
    for attempt in range(40):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def export_csv(path, games, names):
    fields = ["game", "seed", "black", "white", "winner", "winner_color", "reason", "moves"]
    fields.extend(name + "_seconds" for name in names)
    with path.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for game in games:
            row = {field: game[field] for field in fields[:7]}
            row["moves"] = len(game["moves"])
            for name in names:
                row[name + "_seconds"] = sum(move["seconds"] for move in game["moves"] if move["agent"] == name)
            writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description="20 paired games with a shared 1.75-second search budget")
    parser.add_argument("--strategy-a", type=Path, default=ROOT / "project_chenmeihan.py")
    parser.add_argument("--strategy-b", type=Path, default=ROOT / "project_uct.py")
    parser.add_argument("--output", type=Path, default=ROOT / "tournament_chenmeihan_uct.json")
    parser.add_argument("--max-games", type=int, default=20)
    args = parser.parse_args()
    if args.max_games < 1:
        parser.error("--max-games must be positive")
    paths = (args.strategy_a.resolve(), args.strategy_b.resolve())
    if any(not path.is_file() or path.suffix != ".py" for path in paths):
        parser.error("Both strategies must be existing .py files")
    names = tuple(path.stem.removeprefix("project_") for path in paths)
    if names[0] == names[1]:
        parser.error("The strategies must have different names")
    modules = tuple(load_strategy(path) for path in paths)
    try:
        agents = {name: with_budget(module) for name, module in zip(names, modules)}
    except ValueError as error:
        parser.error(str(error))
    output = args.output.resolve()
    config = {
        "seeds": SEEDS,
        "games_per_seed": 2,
        "strategy_files": {name: path.name for name, path in zip(names, paths)},
        "budget_seconds": {name: BUDGET for name in names},
        "rows": rules.NUM_OF_ROWS,
        "cols": rules.NUM_OF_COLS,
        "connectivity_horizontal": rules.CONNECTIVITY_HORIZONTAL,
        "connectivity_vertical": rules.CONNECTIVITY_VERTICAL,
        "full_board_winner": "white",
        "simulation_seed": "board_seed * 1000 + move_number (1-based)",
        "numpy_version": np.__version__,
        "source_sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in zip(names, paths)},
    }
    candidates = [path for path in (output, output.with_suffix(output.suffix + ".tmp")) if path.exists()]
    if candidates:
        for checkpoint in sorted(candidates, key=lambda path: path.stat().st_mtime_ns, reverse=True):
            try:
                results = json.loads(checkpoint.read_text(encoding="utf-8"))
                break
            except json.JSONDecodeError:
                continue
        else:
            raise RuntimeError("No complete tournament checkpoint was found")
        if results["config"] != config:
            raise RuntimeError("Saved tournament uses a different configuration or source; choose another --output")
    else:
        results = {"config": config, "games": [], "current": None}
        save(output, results)

    total_games = 2 * len(SEEDS)
    completed = 0
    print(f"Equal budget: {BUDGET}s each | Completed: {len(results['games'])}/{total_games}", flush=True)
    while len(results["games"]) < total_games and completed < args.max_games:
        index = len(results["games"])
        seed = SEEDS[index // 2]
        black, white = names if index % 2 == 0 else names[::-1]
        state = create_state(seed)
        board, edge_h, edge_v = state
        board_hash = hashlib.sha256(edge_h.tobytes() + edge_v.tobytes()).hexdigest()
        if results["current"] is None:
            results["current"] = {
                "game": index + 1, "seed": seed, "black": black, "white": white,
                "board_sha256": board_hash, "moves": [],
            }
            save(output, results)
        game = results["current"]
        if (game["game"], game["seed"], game["black"], game["white"], game["board_sha256"]) != (index + 1, seed, black, white, board_hash):
            raise RuntimeError("Checkpoint does not match the scheduled game")
        for number, move in enumerate(game["moves"], 1):
            color = 1 if number % 2 else -1
            if move["color"] != color or board[move["row"], move["col"]] != 0:
                raise RuntimeError("Invalid saved move")
            board[move["row"], move["col"]] = color
        print(f"GAME {index + 1}/{total_games} | seed={seed} | black={black} white={white} | resume_moves={len(game['moves'])}", flush=True)
        gameover, winning_line = rules.check_result(state)
        while not gameover:
            number = len(game["moves"]) + 1
            color = 1 if number % 2 else -1
            name = black if color == 1 else white
            snapshot = tuple(array.copy() for array in state)
            np.random.seed(seed * 1000 + number)
            started = time.perf_counter()
            move = agents[name](snapshot, color)
            elapsed = time.perf_counter() - started
            r, c = map(operator.index, move)
            if not (0 <= r < board.shape[0] and 0 <= c < board.shape[1]) or board[r, c] != 0:
                raise RuntimeError(f"Illegal move from {name}: {move}")
            if not all(np.array_equal(before, after) for before, after in zip(state, snapshot)):
                raise RuntimeError(f"{name} modified its input state")
            board[r, c] = color
            game["moves"].append({"number": number, "agent": name, "color": color, "row": r, "col": c, "seconds": elapsed})
            gameover, winning_line = rules.check_result(state)
            save(output, results)
            if number % 10 == 0:
                print(f"  move {number} | {name} | {elapsed:.3f}s", flush=True)
        winner_color = int(board[tuple(winning_line[0])]) if winning_line[0, 0] != -1 else -1
        game["winner"] = black if winner_color == 1 else white
        game["winner_color"] = "black" if winner_color == 1 else "white"
        game["reason"] = "exactly_five" if winning_line[0, 0] != -1 else "board_full"
        results["games"].append(game)
        results["current"] = None
        save(output, results)
        export_csv(output, results["games"], names)
        completed += 1
        print(f"RESULT {index + 1}/{total_games} | winner={game['winner']} ({game['winner_color']}) | moves={len(game['moves'])}", flush=True)
        print("SUMMARY " + json.dumps(results["summary"]), flush=True)
    export_csv(output, results["games"], names)
    print(f"BATCH_DONE completed={len(results['games'])}/{total_games} | results={output}", flush=True)


if __name__ == "__main__":
    main()
