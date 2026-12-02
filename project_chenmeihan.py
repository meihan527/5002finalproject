import pygame as pg
import numpy as np
import time

#%% Constants that may be modified during tests ###############################

COLOR_EDGE  = [209, 139,  71] # dark  brown
COLOR_BOARD = [255, 206, 158] # light brown
COLOR_STONE  = {+1: [  0,   0,   0], # black
                -1: [255, 255, 255]} # white
COLOR_BORDER = {+1: [ 75,  75,  75], # dark  grey
                -1: [235, 235, 235]} # light grey
COLOR_HIGHLIGHT = [255,   0,   0] # red

WINDOW_WIDTH  = 640
WINDOW_HEIGHT = 720
WINDOW_CAPTION = 'Five-in-a-row'

NUM_OF_ROWS = 17 # N_R
NUM_OF_COLS = 13 # N_C

PAD_x = WINDOW_WIDTH  / NUM_OF_COLS
PAD_y = WINDOW_HEIGHT / NUM_OF_ROWS

SEP_x = (WINDOW_WIDTH -2*PAD_x) / (NUM_OF_COLS-1) # separation between columns
SEP_y = (WINDOW_HEIGHT-2*PAD_y) / (NUM_OF_ROWS-1) # separation between rows

STONE_RADIUS = min(SEP_x, SEP_y) * 0.3

CONNECTIVITY_HORIZONTAL = .85 # C_H = P(a horizontal edge exists)
CONNECTIVITY_VERTICAL   = .7  # C_V = P(a vertical   edge exists)

#%% Utility functions that you can use ########################################

def draw_board(state):
    """ This function draws an empty board in the game window.
    """
    board, edgeH, edgeV = state

    surface = pg.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    surface.fill(COLOR_BOARD)

    def draw_line(xy1, xy2, thickness):
        pg.draw.line(surface, COLOR_EDGE, xy1, xy2, thickness)

    for r in range(NUM_OF_ROWS):
        for c in range(NUM_OF_COLS):
            x = PAD_x + c * SEP_x
            y = PAD_y + r * SEP_y
            pg.draw.circle(surface, COLOR_EDGE, (x, y), STONE_RADIUS/2)
            if c > 0: draw_line((x-SEP_x, y), (x, y), 3*edgeH[r, c-1])
            if r > 0: draw_line((x, y-SEP_y), (x, y), 3*edgeV[r-1, c])

    pg.display.set_caption(WINDOW_CAPTION)
    pg.display.update()
    return surface

def draw_stone(surface, r, c, color, highlight=False):
    """ This function draws a stone in the rth row and cth column of
        the game board (0 <= r < NUM_OF_ROWS and 0 <= c < NUM_OF_COLS).

        If color = +1, the stone is black.
        If color = -1, the stone is white.
        If highlight = True, the stone has a highlighted border.
    """
    x = PAD_x + c * SEP_x
    y = PAD_y + r * SEP_y

    def draw_circle(color, width=0):
        pg.draw.circle(surface, color, [x, y], STONE_RADIUS, width)

    draw_circle(COLOR_STONE[color])
    draw_circle(COLOR_BORDER[color], 2)
    if highlight: draw_circle(COLOR_HIGHLIGHT, 3)
    pg.display.update()

def print_result(surface, winner):
    """ The function prints the game result
        in the upper left corner of the game window.
    """
    if   winner ==  0: msg, c = 'Draw!'      , COLOR_EDGE
    elif winner == +1: msg, c = 'Black wins!', COLOR_STONE[+1]
    elif winner == -1: msg, c = 'White wins!', COLOR_STONE[-1]

    font = pg.font.Font('freesansbold.ttf', 32)
    text = font.render(msg, True, c)
    textRect = text.get_rect()
    textRect.topleft = (0, 0)
    surface.blit(text, textRect)
    pg.display.update()

#%% Functions that you need to complete #######################################


def best_move(state, color):
    """Forced four sequences, opponent refutation checks and guided UCT."""
    started = time.perf_counter()
    deadline = started + 1.75
    board, edgeH, edgeV = state
    rows, cols = board.shape
    size = board.size
    # 末位是哨兵。没有相连邻点时读它，值始终为 0。
    position = np.zeros(size + 1, dtype=np.int8)
    position[:size] = board.ravel()
    empty = np.flatnonzero(position[:size] == 0)
    if empty.size == 0:
        raise ValueError("best_move requires an empty point")

    def coordinates(point):
        return divmod(int(point), cols)

    row, col = np.divmod(np.arange(size), cols)
    distance = np.abs(2 * row - rows + 1) + np.abs(2 * col - cols + 1)
    centrality = 1.0 / (1 + distance)
    central_move = empty[np.argmax(centrality[empty])]
    if empty.size == 1:
        return coordinates(central_move)

    def linked(r, c, nr, nc):
        if not (0 <= nr < rows and 0 <= nc < cols):
            return False
        if r == nr:
            return edgeH[r, min(c, nc)]
        if c == nc:
            return edgeV[min(r, nr), c]
        return True

    # 从每段连通直线的起点走到终点，记录所有五格窗口和紧邻的两端。
    windows, neighbors = [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        for r in range(rows):
            if time.perf_counter() >= deadline:
                return coordinates(central_move)
            for c in range(cols):
                if linked(r, c, r - dr, c - dc):
                    continue
                rr, cc = r, c
                line = [rr * cols + cc]
                while linked(rr, cc, rr + dr, cc + dc):
                    rr, cc = rr + dr, cc + dc
                    line.append(rr * cols + cc)
                for i in range(len(line) - 4):
                    windows.append(line[i:i + 5])
                    before = line[i - 1] if i else size
                    after = line[i + 5] if i + 5 < len(line) else size
                    neighbors.append((before, after))
    if not windows:
        return coordinates(central_move)
    windows = np.asarray(windows, dtype=np.intp)
    flat_windows = windows.ravel()
    neighbors = np.asarray(neighbors, dtype=np.intp)
    if empty.size == size:
        # 开局兼顾中心和实际连通性。断边较多时，中心未必有最多成五机会。
        coverage = np.bincount(flat_windows, minlength=size)
        return coordinates(np.argmax(coverage + centrality))

    shape_weights = np.array([1, 5, 32, 155, 750, 0], dtype=float)

    class Threats:
        def __init__(self, side, count, rival_count, cells, ends):
            viable = (rival_count == 0) & (ends[:, 0] != side) & (ends[:, 1] != side)
            weights = shape_weights[count] * viable
            self.score = np.bincount(flat_windows, np.repeat(weights, 5), minlength=size)
            four = viable & (count == 4)
            self.wins = set(windows[four][cells[four] == 0].tolist())
            # 每段三子、两空的有效窗口给出一对点，填其中一点就威胁另一点。
            three = viable & (count == 3)
            gaps = windows[three][cells[three] == 0].reshape(-1, 2)
            self.followups = {}
            for a, b in gaps.tolist():
                self.followups.setdefault(a, set()).add(b)
                self.followups.setdefault(b, set()).add(a)
            self.forks = {a: ends for a, ends in self.followups.items() if len(ends) >= 2}

    profile_cache = {}

    def profiles(pos, side):
        key = pos.tobytes()
        pair = profile_cache.get(key)
        if pair is None:
            cells, ends = pos[windows], pos[neighbors]
            black = np.count_nonzero(cells == 1, axis=1)
            white = np.count_nonzero(cells == -1, axis=1)
            pair = (Threats(1, black, white, cells, ends),
                    Threats(-1, white, black, cells, ends))
            if len(profile_cache) < min(2048, 300000 // size):
                profile_cache[key] = pair
        return pair if side == 1 else (pair[1], pair[0])

    def assess(pos, side):
        """Return ordered moves, a score for the side to move, and a proven result."""
        legal = np.flatnonzero(pos[:size] == 0)
        if legal.size == 0:
            return [], float(-side), True  # 竞赛满盘计白胜
        own, rival = profiles(pos, side)
        if own.wins:
            return sorted(own.wins), 1.0, True
        if rival.wins:
            blocks = sorted(rival.wins, key=lambda p: (-own.score[p], p))
            if len(blocks) > 1:
                return blocks, -1.0, True
            return blocks, -0.12, False
        if own.forks:
            moves = sorted(own.forks, key=lambda p: (-len(own.forks[p]), -own.score[p], p))
            return moves, 1.0, True

        priority = own.score + 0.96 * rival.score + centrality
        for move in own.followups:
            priority[move] += 75
        if rival.forks:
            # 我下 move 后，对手原有的一对空点，只可能被我占掉其中一个。
            # 我若同时造出冲四，对手还必须在我的唯一胜点应手。
            danger_count = []
            for move in legal.tolist():
                forced = own.followups.get(move)
                dangers = 0
                persistent = False
                for setup, targets in rival.forks.items():
                    if setup == move or len(targets) - int(move in targets) < 2:
                        continue
                    persistent = True
                    if not forced or setup in forced:
                        dangers += 1
                danger_count.append(dangers)
                if not persistent:
                    priority[move] += 110
            danger_count = np.asarray(danger_count)
            least = int(danger_count.min())
            legal = legal[danger_count == least]
            if least:
                ranked = legal[np.argsort(-priority[legal], kind="stable")]
                return ranked.tolist(), -1.0, True

        ranked = legal[np.argsort(-priority[legal], kind="stable")]
        attack = own.score[legal].max()
        defense = rival.score[legal].max()
        value = float(0.8 * (attack - defense) / (attack + defense + 25))
        return ranked.tolist(), value, False

    root_moves, root_value, solved = assess(position, color)
    if solved or len(root_moves) == 1:
        return coordinates(root_moves[0])

    # 连续冲四搜索。每一步都给出一个可验证的强制应手，找不到证明就交给 UCT。
    class TimeLimit(Exception):
        pass

    # 残局只剩八个以内的空点时，可以尝试把双方应手一直算到终局。
    if empty.size <= 8:
        endings = {}

        def solve_ending(pos, side):
            if time.perf_counter() >= started + 0.75:
                raise TimeLimit
            key = (pos.tobytes(), side)
            if key in endings:
                return endings[key]
            moves, value, proven = assess(pos, side)
            if proven:
                return int(value), moves[0] if moves else None
            outcome = (-1, moves[0])
            for move in moves:
                future = pos.copy()
                future[move] = side
                opponent_result, _ = solve_ending(future, -side)
                if opponent_result == -1:
                    outcome = (1, move)
                    break
            endings[key] = outcome
            return outcome

        try:
            _, move = solve_ending(position, color)
            return coordinates(move)
        except TimeLimit:
            pass

    proof_cache = {}

    def forcing_win(pos, attacker, remaining, stop):
        """Return a proven attacking move in the given horizon, or None."""
        if time.perf_counter() >= stop:
            raise TimeLimit
        key = (pos.tobytes(), attacker, remaining)
        if key in proof_cache:
            return proof_cache[key]
        attack, defense = profiles(pos, attacker)
        if attack.wins:
            return min(attack.wins)
        if len(defense.wins) > 1:
            return None

        # 若对手已经冲四，能继续进攻的着法必须同时堵住那个胜点。
        moves = [m for m in attack.followups if not defense.wins or m in defense.wins]
        moves.sort(key=lambda m: (-len(attack.followups[m]), -attack.score[m], m))
        for move in moves:
            targets = attack.followups[move]
            if len(targets) >= 2:
                proof_cache[key] = move
                return move
            if remaining > 1:
                reply = next(iter(targets))
                future = pos.copy()
                future[move] = attacker
                future[reply] = -attacker
                # 对手若下在别处，我就能在 reply 取胜；只需验证这一个防点。
                if forcing_win(future, attacker, remaining - 1, stop) is not None:
                    proof_cache[key] = move
                    return move
        proof_cache[key] = None
        return None

    attack, defense = profiles(position, color)
    if attack.followups:
        try:
            for length in (2, 3, 4):
                move = forcing_win(position, color, length, started + 0.55)
                if move is not None:
                    return coordinates(move)
        except TimeLimit:
            pass

    if defense.followups:
        # 对每个候选落点交换双方角色，剔除对手有连续冲四必胜路线的分支。
        checked, unknown = [], []
        for i, move in enumerate(root_moves):
            now = time.perf_counter()
            if len(checked) >= 14 or now >= started + 1.05:
                unknown.extend(root_moves[i:])
                break
            future = position.copy()
            future[move] = color
            try:
                reply = forcing_win(future, -color, 3, min(started + 1.05, now + 0.08))
                if reply is None:
                    checked.append(move)
            except TimeLimit:
                unknown.append(move)
        if checked or unknown:
            root_moves = checked + unknown
        else:
            return coordinates(root_moves[0])
        if len(root_moves) == 1:
            return coordinates(root_moves[0])


    class Node:
        def __init__(self, move, moves, value, solved):
            self.move = move
            self.moves = moves
            self.value = value
            self.proof = int(value) if solved else 0  # 从轮到行棋的一方看
            self.children = []
            self.visits = 0
            self.total = 0.0

    def simulate(pos, side, node):
        moves, value = node.moves, node.value
        first_side = side
        for depth in range(6):
            if time.perf_counter() >= deadline:
                break
            # 小概率试排在前列的其他走法；必须应对的威胁已由 assess 筛过。
            pick = 0
            if len(moves) > 1 and np.random.random() < 0.30:
                pick = int(np.random.randint(1, min(len(moves), 4)))
            pos[moves[pick]] = side
            side = -side
            moves, value, solved = assess(pos, side)
            if solved:
                break
        return value * side * first_side

    root = Node(None, root_moves, root_value, False)
    while not root.proof and time.perf_counter() < deadline:
        pos, side = position.copy(), color
        node, path = root, [root]
        while not node.proof:
            # 先比较排序靠前的着法，访问多的节点再逐渐放宽候选数目。
            viable = [child for child in node.children if child.proof != 1]
            width = 2 + int(node.visits ** 0.5)
            if len(node.children) < len(node.moves) and (len(node.children) < width or not viable):
                move = node.moves[len(node.children)]
                pos[move] = side
                side = -side
                child = Node(move, *assess(pos, side))
                node.children.append(child)
                node = child
                path.append(node)
                break
            # 子节点的均分属于对手，所以挑选时先取负号。
            bonus = float(np.log(max(2, node.visits))) ** 0.5
            node = max(viable, key=lambda child: -child.total / child.visits
                       + 0.95 * bonus / child.visits ** 0.5)
            pos[node.move] = side
            side = -side
            path.append(node)

        result = node.proof or simulate(pos, side, node)
        for visited in reversed(path):
            if not visited.proof and visited.children:
                if any(child.proof == -1 for child in visited.children):
                    visited.proof = 1
                elif len(visited.children) == len(visited.moves) and all(
                        child.proof == 1 for child in visited.children):
                    visited.proof = -1
            result = visited.proof or result
            visited.visits += 1
            visited.total += result
            result = -result

    for child in root.children:
        if child.proof == -1:
            return coordinates(child.move)
    viable = [child for child in root.children if child.proof != 1]
    if viable:
        best = max(viable, key=lambda child: (child.visits, -child.total / child.visits))
        return coordinates(best.move)
    if len(root.children) < len(root_moves):
        return coordinates(root_moves[len(root.children)])
    return coordinates(root_moves[0])


def check_result(state):
    board, edgeH, edgeV = state
    rows, cols = board.shape
    directions = ((0, 1), (1, 0), (1, 1), (1, -1))
    def same_neighbor(r, c, dr, dc):
        nr, nc = r + dr, c + dc
        if not (0 <= nr < rows and 0 <= nc < cols):
            return False
        if board[nr, nc] != board[r, c]:
            return False
        if dr == 0:
            return edgeH[r, min(c, nc)]
        if dc == 0:
            return edgeV[min(r, nr), c]
        return True
    for r in range(rows):
        for c in range(cols):
            if board[r, c] == 0:
                continue
            for dr, dc in directions:
                if same_neighbor(r, c, -dr, -dc):
                    continue
                line = [(r, c)]
                nr, nc = r, c
                while same_neighbor(nr, nc, dr, dc):
                    nr += dr
                    nc += dc
                    line.append((nr, nc))
                if len(line) == 5:
                    return True, np.array(line, dtype=int)
    gameover = not np.any(board == 0)
    return gameover, np.full((5, 2), -1, dtype=int)


def main(human_color):
    pg.init()
    board = np.zeros((NUM_OF_ROWS, NUM_OF_COLS)).astype(int)
    random = np.random.random
    edgeH = random((NUM_OF_ROWS, NUM_OF_COLS-1)) < CONNECTIVITY_HORIZONTAL
    edgeV = random((NUM_OF_ROWS-1, NUM_OF_COLS)) < CONNECTIVITY_VERTICAL
    state = (board, edgeH, edgeV)
    surface = draw_board(state)
    running, gameover, congratulated = True, False, False
    previous_move = None
    turn = +1
    running = human_color in (+1, -1)
    clock = pg.time.Clock()
    while running:
        move = None
        for event in pg.event.get():
            if event.type == pg.QUIT:
                running = False
                break
            if gameover or turn != human_color or move is not None:
                continue
            if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                x, y = event.pos
                r = round((y - PAD_y) / SEP_y)
                c = round((x - PAD_x) / SEP_x)
                if 0 <= r < board.shape[0] and 0 <= c < board.shape[1]:
                    if board[r, c] == 0:
                        move = (r, c)
        if not running:
            break
        if not gameover and turn != human_color:
            move = best_move(state, turn)
            if pg.event.peek(pg.QUIT):
                running = False
                break
            pg.event.clear(pg.MOUSEBUTTONDOWN)
        if move is not None:
            r, c = move
            if previous_move is not None:
                old_r, old_c = previous_move
                draw_stone(surface, old_r, old_c, board[old_r, old_c])
            board[r, c] = turn
            draw_stone(surface, r, c, turn, highlight=True)
            previous_move = (r, c)
            gameover, winning_line = check_result(state)
            if gameover and not congratulated:
                winner = 0
                if winning_line[0, 0] != -1:
                    winner = turn
                    for win_r, win_c in winning_line:
                        draw_stone(surface, win_r, win_c, winner, True)
                print_result(surface, winner)
                congratulated = True
            if not gameover:
                turn = -turn
        clock.tick(60)
    pg.quit()
    return state



if __name__ == '__main__':
    SEED = 5002 # used to initalize board; you can change it
    WINDOW_CAPTION += f' (seed: {SEED})'

    np.random.seed(SEED)
    state = main(human_color=+1)
