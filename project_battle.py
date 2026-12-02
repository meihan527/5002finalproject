import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pygame as pg

import project_chenmeihan as chenmeihan
import project_uct as uct


def new_game(seed):
    random = np.random.RandomState(seed)
    rows, cols = uct.NUM_OF_ROWS, uct.NUM_OF_COLS
    board = np.zeros((rows, cols), dtype=int)
    edge_h = random.random_sample((rows, cols - 1)) < uct.CONNECTIVITY_HORIZONTAL
    edge_v = random.random_sample((rows - 1, cols)) < uct.CONNECTIVITY_VERTICAL
    state = (board, edge_h, edge_v)
    background = uct.draw_board(state).copy()
    surface = pg.display.set_mode((uct.WINDOW_WIDTH, uct.WINDOW_HEIGHT + 100))
    surface.blit(background, (0, 0))
    pg.display.set_caption("AI Battle: chenmeihan vs UCT")
    return state, surface


def timed_move(agent, state, color):
    started = time.perf_counter()
    move = agent.best_move(state, color)
    return move, time.perf_counter() - started


def draw_status(surface, font, players, seed, moves, message):
    top = uct.WINDOW_HEIGHT
    surface.fill((245, 245, 245), (0, top, uct.WINDOW_WIDTH, 100))
    black = players[1].__name__.removeprefix("project_")
    white = players[-1].__name__.removeprefix("project_")
    lines = (
        f"Black: {black} | White: {white} | Seed: {seed} | Moves: {moves}",
        message,
        "R: new board | S: swap sides/restart | Space: pause | Esc: quit",
    )
    for index, text in enumerate(lines):
        surface.blit(font.render(text, True, (35, 35, 35)), (10, top + 10 + index * 28))
    pg.display.update()


def main():
    pg.init()
    executor = ThreadPoolExecutor(max_workers=1)
    pending = None
    seed = 5002
    np.random.seed(seed)
    players = {1: chenmeihan, -1: uct}
    generation = 0
    turn = 1
    moves = 0
    previous_move = None
    gameover = False
    paused = False
    running = True
    message = "Starting game..."
    next_move_at = time.perf_counter() + 0.25
    clock = pg.time.Clock()
    try:
        state, surface = new_game(seed)
        font = pg.font.Font(None, 22)
        print("Black: chenmeihan | White: uct | Seed: 5002", flush=True)
        while running:
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    running = False
                    break
                if event.type != pg.KEYDOWN:
                    continue
                if event.key == pg.K_ESCAPE:
                    running = False
                    break
                if event.key == pg.K_SPACE:
                    paused = not paused
                if event.key in (pg.K_r, pg.K_s):
                    if event.key == pg.K_r:
                        seed += 1
                    else:
                        players[1], players[-1] = players[-1], players[1]
                    generation += 1
                    state, surface = new_game(seed)
                    turn, moves = 1, 0
                    previous_move = None
                    gameover, paused = False, False
                    message = "Starting game..."
                    next_move_at = time.perf_counter() + 0.25
                    print(
                        f"New game | Black: {players[1].__name__} | "
                        f"White: {players[-1].__name__} | Seed: {seed}",
                        flush=True,
                    )
            if not running:
                break

            if pending is not None and pending.done() and not paused:
                move, elapsed = pending.result()
                pending = None
                # A restarted game must not receive the previous game's pending move.
                if pending_generation == generation:
                    board = state[0]
                    r, c = move
                    if previous_move is not None:
                        old_r, old_c = previous_move
                        uct.draw_stone(surface, old_r, old_c, board[old_r, old_c])
                    board[r, c] = turn
                    uct.draw_stone(surface, r, c, turn, highlight=True)
                    previous_move = (r, c)
                    moves += 1
                    side = "Black" if turn == 1 else "White"
                    name = players[turn].__name__.removeprefix("project_")
                    message = f"{side} ({name}): row {r + 1}, col {c + 1} | {elapsed:.3f}s"
                    print(f"Move {moves}: {message}", flush=True)
                    gameover, winning_line = uct.check_result(state)
                    if gameover:
                        winner = turn if winning_line[0, 0] != -1 else -1
                        if winning_line[0, 0] != -1:
                            for win_r, win_c in winning_line:
                                uct.draw_stone(surface, win_r, win_c, winner, highlight=True)
                        uct.print_result(surface, winner)
                        side = "Black" if winner == 1 else "White"
                        name = players[winner].__name__.removeprefix("project_")
                        reason = "exactly five" if winning_line[0, 0] != -1 else "board full"
                        message = f"{side} ({name}) wins: {reason}. Press R or S to play again."
                        print(message, flush=True)
                    else:
                        turn = -turn
                        next_move_at = time.perf_counter() + 0.25

            if not gameover and not paused and pending is None and time.perf_counter() >= next_move_at:
                side = "Black" if turn == 1 else "White"
                name = players[turn].__name__.removeprefix("project_")
                message = f"{side} ({name}) thinking..."
                pending_generation = generation
                snapshot = tuple(array.copy() for array in state)
                pending = executor.submit(timed_move, players[turn], snapshot, turn)

            draw_status(surface, font, players, seed, moves, "Paused. Press Space to continue." if paused else message)
            clock.tick(60)
    finally:
        pg.quit()
        if pending is not None:
            pending.cancel()
        executor.shutdown(wait=True, cancel_futures=True)


if __name__ == "__main__":
    main()
