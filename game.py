import secrets
import asyncio
import logging
from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect, Depends, Form

logger = logging.getLogger("chess")
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database import get_db
from models import User, Game
from auth import get_current_user, get_user_id_from_token
from game_manager import manager

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.post("/game/create")
async def create_game(
    request: Request,
    time_control: int = Form(600),
    mode: str = Form("friend"),
    ai_difficulty: int = Form(2),
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    time_control = max(60, min(time_control, 1800))
    invite_code = secrets.token_urlsafe(8)

    logger.info(f"Creating game: mode={mode}, ai_difficulty={ai_difficulty}, time={time_control}")

    if mode == "ai":
        ai_difficulty = max(1, min(ai_difficulty, 4))

        db_game = Game(
            invite_code=invite_code,
            white_player_id=user.id,
            white_username=user.username,
            black_player_id=-1,
            black_username="Computer",
            status="active",
            time_control=time_control,
        )
        db.add(db_game)
        await db.commit()
        await db.refresh(db_game)

        manager.create_ai_game(
            invite_code=invite_code,
            player_id=user.id,
            player_username=user.username,
            time_control=time_control,
            game_id=db_game.id,
            ai_difficulty=ai_difficulty,
        )
    else:
        db_game = Game(
            invite_code=invite_code,
            white_player_id=user.id,
            white_username=user.username,
            status="waiting",
            time_control=time_control,
        )
        db.add(db_game)
        await db.commit()
        await db.refresh(db_game)

        manager.create_game(
            invite_code=invite_code,
            white_player_id=user.id,
            white_username=user.username,
            time_control=time_control,
            game_id=db_game.id,
        )

    return RedirectResponse(url=f"/game/{invite_code}", status_code=303)


@router.get("/game/{invite_code}")
async def game_page(
    request: Request,
    invite_code: str,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    game = manager.get_game(invite_code)

    if not game:
        result = await db.execute(select(Game).where(Game.invite_code == invite_code))
        db_game = result.scalar_one_or_none()
        if not db_game:
            return templates.TemplateResponse(
                "error.html",
                {"request": request, "message": "Игра не найдена"},
                status_code=404,
            )
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "message": "Эта игра уже завершена"},
        )

    my_color = None
    if game.is_ai_game:
        if user.id == game.white_player_id:
            my_color = "white"
        else:
            return templates.TemplateResponse(
                "error.html",
                {"request": request, "message": "Это не ваша игра"},
            )
    else:
        if user.id == game.white_player_id:
            my_color = "white"
        elif user.id == game.black_player_id:
            my_color = "black"
        elif game.status == "waiting":
            my_color = "black"
            game.black_player_id = user.id
            game.black_username = user.username

            db_result = await db.execute(select(Game).where(Game.invite_code == invite_code))
            db_game = db_result.scalar_one_or_none()
            if db_game:
                db_game.black_player_id = user.id
                db_game.black_username = user.username
                db_game.status = "active"
                await db.commit()

            manager.start_game(invite_code)
        else:
            return templates.TemplateResponse(
                "error.html",
                {"request": request, "message": "Эта игра уже началась с другим игроком"},
            )

    return templates.TemplateResponse(
        "game.html",
        {
            "request": request,
            "user": user,
            "invite_code": invite_code,
            "my_color": my_color,
            "game": game.to_dict(),
            "time_control": game.time_control,
            "is_ai_game": game.is_ai_game,
        },
    )


@router.websocket("/ws/{invite_code}")
async def websocket_endpoint(websocket: WebSocket, invite_code: str):
    token = websocket.cookies.get("session_token")
    user_id = get_user_id_from_token(token)

    if not user_id:
        await websocket.close(code=4001, reason="Not authorized")
        return

    game = manager.get_game(invite_code)
    if not game:
        await websocket.close(code=4004, reason="Game not found")
        return

    if game.is_ai_game:
        if user_id != game.white_player_id:
            await websocket.close(code=4003, reason="Not your game")
            return
        color = "white"
    else:
        if user_id == game.white_player_id:
            color = "white"
        elif user_id == game.black_player_id:
            color = "black"
        else:
            await websocket.close(code=4003, reason="Not a participant")
            return

    await manager.connect(invite_code, color, websocket)
    username = game.white_username if color == "white" else game.black_username

    try:
        await websocket.send_json({
            "type": "connected",
            "color": color,
            "username": username,
            **game.to_dict(),
        })

        if game.status == "active" and not game.is_ai_game:
            opponent_color = "black" if color == "white" else "white"
            await manager.send_to(invite_code, opponent_color, {
                "type": "opponent_connected",
                "username": username,
            })

        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "move":
                from_sq = data.get("from", "")
                to_sq = data.get("to", "")
                move_uci = from_sq + to_sq

                result = manager.make_move(invite_code, move_uci, color)
                await manager.broadcast(invite_code, result)

                if game.is_ai_game and result.get("type") == "move_made" and game.status == "active":
                    await asyncio.sleep(0.3)
                    ai_result = await manager.make_ai_move(invite_code)
                    if ai_result:
                        await manager.broadcast(invite_code, ai_result)

            elif msg_type == "get_legal_moves":
                square = data.get("square", "")
                moves = manager.get_legal_moves(invite_code, square)
                await websocket.send_json({
                    "type": "legal_moves",
                    "square": square,
                    "moves": moves,
                })

            elif msg_type == "chat":
                message = data.get("message", "").strip()
                if message:
                    await manager.broadcast(invite_code, {
                        "type": "chat",
                        "username": username,
                        "message": message[:500],
                    })

            elif msg_type == "resign":
                result = manager.resign(invite_code, color)
                await manager.broadcast(invite_code, result)

    except WebSocketDisconnect:
        await manager.disconnect(invite_code, color)
        if game.status == "active" and not game.is_ai_game:
            await manager.broadcast(invite_code, {
                "type": "opponent_disconnected",
                "username": username,
            })
    except Exception as e:
        logger.exception(f"WebSocket error for {invite_code}: {e}")
        await manager.disconnect(invite_code, color)
