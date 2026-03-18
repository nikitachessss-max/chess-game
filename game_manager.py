import chess
import time
import asyncio
from dataclasses import dataclass, field
from fastapi import WebSocket


@dataclass
class GameState:
    board: chess.Board = field(default_factory=chess.Board)
    white_time: float = 600.0
    black_time: float = 600.0
    last_move_timestamp: float = 0.0
    status: str = "waiting"
    result: str | None = None
    result_reason: str | None = None
    winner: str | None = None
    time_control: int = 600
    white_player_id: int | None = None
    black_player_id: int | None = None
    white_username: str = ""
    black_username: str = ""
    invite_code: str = ""
    game_id: int = 0
    moves: list[str] = field(default_factory=list)
    is_ai_game: bool = False
    ai_difficulty: int = 2
    ai_color: str = "black"

    @property
    def current_turn(self) -> str:
        return "white" if self.board.turn == chess.WHITE else "black"

    def to_dict(self) -> dict:
        return {
            "fen": self.board.fen(),
            "turn": self.current_turn,
            "white_time": round(self.effective_white_time, 1),
            "black_time": round(self.effective_black_time, 1),
            "status": self.status,
            "result": self.result,
            "result_reason": self.result_reason,
            "winner": self.winner,
            "white_username": self.white_username,
            "black_username": self.black_username,
            "moves": self.moves,
            "is_check": self.board.is_check(),
            "is_ai_game": self.is_ai_game,
            "ai_difficulty": self.ai_difficulty,
        }

    @property
    def effective_white_time(self) -> float:
        if self.status != "active" or self.current_turn != "white" or self.last_move_timestamp == 0:
            return self.white_time
        elapsed = time.time() - self.last_move_timestamp
        return max(0, self.white_time - elapsed)

    @property
    def effective_black_time(self) -> float:
        if self.status != "active" or self.current_turn != "black" or self.last_move_timestamp == 0:
            return self.black_time
        elapsed = time.time() - self.last_move_timestamp
        return max(0, self.black_time - elapsed)


class GameManager:
    def __init__(self):
        self.games: dict[str, GameState] = {}
        self.connections: dict[str, dict[str, WebSocket]] = {}
        self.timer_tasks: dict[str, asyncio.Task] = {}

    def create_game(self, invite_code: str, white_player_id: int,
                    white_username: str, time_control: int, game_id: int) -> GameState:
        state = GameState(
            white_time=float(time_control),
            black_time=float(time_control),
            time_control=time_control,
            white_player_id=white_player_id,
            white_username=white_username,
            invite_code=invite_code,
            game_id=game_id,
        )
        self.games[invite_code] = state
        self.connections[invite_code] = {}
        return state

    def create_ai_game(self, invite_code: str, player_id: int,
                       player_username: str, time_control: int,
                       game_id: int, ai_difficulty: int) -> GameState:
        from chess_engine import DIFFICULTY_SETTINGS
        ai_name = DIFFICULTY_SETTINGS.get(ai_difficulty, DIFFICULTY_SETTINGS[2])["name"]
        state = GameState(
            white_time=float(time_control),
            black_time=float(time_control),
            time_control=time_control,
            white_player_id=player_id,
            white_username=player_username,
            black_player_id=-1,
            black_username=f"Компьютер ({ai_name})",
            invite_code=invite_code,
            game_id=game_id,
            status="active",
            last_move_timestamp=time.time(),
            is_ai_game=True,
            ai_difficulty=ai_difficulty,
            ai_color="black",
        )
        self.games[invite_code] = state
        self.connections[invite_code] = {}
        self._start_timer(invite_code)
        return state

    def get_game(self, invite_code: str) -> GameState | None:
        return self.games.get(invite_code)

    async def connect(self, invite_code: str, color: str, websocket: WebSocket):
        await websocket.accept()
        self.connections.setdefault(invite_code, {})[color] = websocket

    async def disconnect(self, invite_code: str, color: str):
        if invite_code in self.connections:
            self.connections[invite_code].pop(color, None)

    async def broadcast(self, invite_code: str, message: dict):
        if invite_code not in self.connections:
            return
        for color, ws in list(self.connections[invite_code].items()):
            try:
                await ws.send_json(message)
            except Exception:
                self.connections[invite_code].pop(color, None)

    async def send_to(self, invite_code: str, color: str, message: dict):
        conns = self.connections.get(invite_code, {})
        ws = conns.get(color)
        if ws:
            try:
                await ws.send_json(message)
            except Exception:
                conns.pop(color, None)

    def start_game(self, invite_code: str):
        game = self.games.get(invite_code)
        if not game:
            return
        game.status = "active"
        game.last_move_timestamp = time.time()
        self._start_timer(invite_code)

    def _start_timer(self, invite_code: str):
        if invite_code in self.timer_tasks:
            self.timer_tasks[invite_code].cancel()
        self.timer_tasks[invite_code] = asyncio.create_task(
            self._timer_loop(invite_code)
        )

    async def _timer_loop(self, invite_code: str):
        try:
            while True:
                game = self.games.get(invite_code)
                if not game or game.status != "active":
                    break

                if game.current_turn == "white":
                    remaining = game.effective_white_time
                else:
                    remaining = game.effective_black_time

                if remaining <= 0:
                    loser = game.current_turn
                    winner = "black" if loser == "white" else "white"
                    if loser == "white":
                        game.white_time = 0
                    else:
                        game.black_time = 0
                    game.status = "finished"
                    game.result = f"{winner}_wins"
                    game.result_reason = "time"
                    game.winner = winner
                    await self.broadcast(invite_code, {
                        "type": "game_over",
                        "reason": "time",
                        "winner": winner,
                        **game.to_dict(),
                    })
                    break

                await asyncio.sleep(min(remaining, 0.5))
        except asyncio.CancelledError:
            pass

    def make_move(self, invite_code: str, move_uci: str, color: str) -> dict:
        game = self.games.get(invite_code)
        if not game:
            return {"type": "error", "message": "Игра не найдена"}

        if game.status != "active":
            return {"type": "error", "message": "Игра не активна"}

        if game.current_turn != color:
            return {"type": "error", "message": "Не ваш ход"}

        now = time.time()
        if game.last_move_timestamp > 0:
            elapsed = now - game.last_move_timestamp
            if color == "white":
                game.white_time -= elapsed
                if game.white_time <= 0:
                    game.white_time = 0
                    game.status = "finished"
                    game.result = "black_wins"
                    game.result_reason = "time"
                    game.winner = "black"
                    return {"type": "game_over", "reason": "time", "winner": "black", **game.to_dict()}
            else:
                game.black_time -= elapsed
                if game.black_time <= 0:
                    game.black_time = 0
                    game.status = "finished"
                    game.result = "white_wins"
                    game.result_reason = "time"
                    game.winner = "white"
                    return {"type": "game_over", "reason": "time", "winner": "white", **game.to_dict()}

        try:
            move = chess.Move.from_uci(move_uci)
            if move not in game.board.legal_moves:
                promo = chess.Move.from_uci(move_uci + "q")
                if promo in game.board.legal_moves:
                    move = promo
                else:
                    return {"type": "error", "message": "Недопустимый ход"}
        except (ValueError, chess.InvalidMoveError):
            return {"type": "error", "message": "Некорректный формат хода"}

        san = game.board.san(move)
        game.board.push(move)
        game.moves.append(san)
        game.last_move_timestamp = now

        self._start_timer(invite_code)

        if game.board.is_checkmate():
            winner = "white" if game.board.turn == chess.BLACK else "black"
            game.status = "finished"
            game.result = f"{winner}_wins"
            game.result_reason = "checkmate"
            game.winner = winner
            return {"type": "game_over", "reason": "checkmate", "winner": winner, **game.to_dict()}

        if game.board.is_stalemate():
            game.status = "finished"
            game.result = "draw"
            game.result_reason = "stalemate"
            return {"type": "game_over", "reason": "stalemate", "winner": None, **game.to_dict()}

        if game.board.is_insufficient_material():
            game.status = "finished"
            game.result = "draw"
            game.result_reason = "insufficient_material"
            return {"type": "game_over", "reason": "insufficient_material", "winner": None, **game.to_dict()}

        if game.board.can_claim_fifty_moves():
            game.status = "finished"
            game.result = "draw"
            game.result_reason = "fifty_moves"
            return {"type": "game_over", "reason": "fifty_moves", "winner": None, **game.to_dict()}

        if game.board.can_claim_threefold_repetition():
            game.status = "finished"
            game.result = "draw"
            game.result_reason = "repetition"
            return {"type": "game_over", "reason": "repetition", "winner": None, **game.to_dict()}

        return {
            "type": "move_made",
            "move": move_uci,
            "san": san,
            **game.to_dict(),
        }

    def get_legal_moves(self, invite_code: str, square: str) -> list[str]:
        game = self.games.get(invite_code)
        if not game or game.status != "active":
            return []
        try:
            sq = chess.parse_square(square)
        except ValueError:
            return []
        return [
            chess.square_name(m.to_square)
            for m in game.board.legal_moves
            if m.from_square == sq
        ]

    def resign(self, invite_code: str, color: str) -> dict:
        game = self.games.get(invite_code)
        if not game or game.status != "active":
            return {"type": "error", "message": "Игра не активна"}

        winner = "black" if color == "white" else "white"
        game.status = "finished"
        game.result = f"{winner}_wins"
        game.result_reason = "resignation"
        game.winner = winner

        if invite_code in self.timer_tasks:
            self.timer_tasks[invite_code].cancel()

        return {"type": "game_over", "reason": "resignation", "winner": winner, **game.to_dict()}

    async def make_ai_move(self, invite_code: str) -> dict | None:
        from chess_engine import get_ai_move

        game = self.games.get(invite_code)
        if not game or game.status != "active" or not game.is_ai_game:
            return None
        if game.current_turn != game.ai_color:
            return None

        ai_move = await get_ai_move(game.board, game.ai_difficulty)
        if not ai_move:
            return None

        move_uci = ai_move.uci()
        result = self.make_move(invite_code, move_uci, game.ai_color)
        return result


manager = GameManager()
