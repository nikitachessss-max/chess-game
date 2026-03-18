import chess
import random
import asyncio
from functools import partial

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

PAWN_TABLE = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
]

KNIGHT_TABLE = [
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50,
]

BISHOP_TABLE = [
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20,
]

ROOK_TABLE = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0,
]

QUEEN_TABLE = [
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
     -5,  0,  5,  5,  5,  5,  0, -5,
      0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20,
]

KING_TABLE_MIDDLE = [
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
     20, 20,  0,  0,  0,  0, 20, 20,
     20, 30, 10,  0,  0, 10, 30, 20,
]

PIECE_TABLES = {
    chess.PAWN: PAWN_TABLE,
    chess.KNIGHT: KNIGHT_TABLE,
    chess.BISHOP: BISHOP_TABLE,
    chess.ROOK: ROOK_TABLE,
    chess.QUEEN: QUEEN_TABLE,
    chess.KING: KING_TABLE_MIDDLE,
}

DIFFICULTY_SETTINGS = {
    1: {"depth": 1, "randomness": 60, "name": "Новичок"},
    2: {"depth": 2, "randomness": 25, "name": "Любитель"},
    3: {"depth": 3, "randomness": 5,  "name": "Сильный"},
    4: {"depth": 4, "randomness": 0,  "name": "Эксперт"},
}


def _position_bonus(piece_type: int, square: int, is_white: bool) -> int:
    table = PIECE_TABLES.get(piece_type)
    if not table:
        return 0
    idx = square if is_white else chess.square_mirror(square)
    return table[63 - idx]


def evaluate(board: chess.Board) -> int:
    if board.is_checkmate():
        return -99999 if board.turn == chess.WHITE else 99999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0

    score = 0
    for square in chess.SQUARES:
        piece = board.piece_at(square)
        if not piece:
            continue
        value = PIECE_VALUES[piece.piece_type] + _position_bonus(piece.piece_type, square, piece.color == chess.WHITE)
        score += value if piece.color == chess.WHITE else -value

    if board.is_check():
        score += -50 if board.turn == chess.WHITE else 50

    score += (board.legal_moves.count()) * (1 if board.turn == chess.WHITE else -1)

    return score


def _order_moves(board: chess.Board):
    moves = list(board.legal_moves)

    def score(m):
        s = 0
        if board.is_capture(m):
            victim = board.piece_at(m.to_square)
            attacker = board.piece_at(m.from_square)
            if victim and attacker:
                s += 10 * PIECE_VALUES.get(victim.piece_type, 0) - PIECE_VALUES.get(attacker.piece_type, 0)
        if m.promotion:
            s += 800
        return s

    moves.sort(key=score, reverse=True)
    return moves


def minimax(board: chess.Board, depth: int, alpha: float, beta: float, maximizing: bool) -> int:
    if depth == 0 or board.is_game_over():
        return evaluate(board)

    if maximizing:
        max_eval = -999999
        for move in _order_moves(board):
            board.push(move)
            val = minimax(board, depth - 1, alpha, beta, False)
            board.pop()
            max_eval = max(max_eval, val)
            alpha = max(alpha, val)
            if beta <= alpha:
                break
        return max_eval
    else:
        min_eval = 999999
        for move in _order_moves(board):
            board.push(move)
            val = minimax(board, depth - 1, alpha, beta, True)
            board.pop()
            min_eval = min(min_eval, val)
            beta = min(beta, val)
            if beta <= alpha:
                break
        return min_eval


def _find_best_move(board: chess.Board, difficulty: int) -> chess.Move | None:
    settings = DIFFICULTY_SETTINGS.get(difficulty, DIFFICULTY_SETTINGS[2])
    depth = settings["depth"]
    randomness = settings["randomness"]
    is_white = board.turn == chess.WHITE

    scored: list[tuple[int, chess.Move]] = []

    for move in _order_moves(board):
        board.push(move)
        score = minimax(board, depth - 1, -999999, 999999, not is_white)
        board.pop()
        if randomness > 0:
            score += random.randint(-randomness, randomness)
        scored.append((score, move))

    if not scored:
        return None

    scored.sort(key=lambda x: x[0], reverse=is_white)
    return scored[0][1]


async def get_ai_move(board: chess.Board, difficulty: int) -> chess.Move | None:
    board_copy = board.copy()
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, partial(_find_best_move, board_copy, difficulty))
