import secrets
from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import bcrypt as _bcrypt

from database import get_db
from models import User

router = APIRouter()
templates = Jinja2Templates(directory="templates")

sessions: dict[str, int] = {}


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User | None:
    token = request.cookies.get("session_token")
    if not token or token not in sessions:
        return None
    user_id = sessions[token]
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


def get_user_id_from_token(token: str | None) -> int | None:
    if not token or token not in sessions:
        return None
    return sessions[token]


@router.get("/login")
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()

    if not user or not _bcrypt.checkpw(password.encode(), user.password_hash.encode()):
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": "Неверный логин или пароль"}
        )

    token = secrets.token_hex(32)
    sessions[token] = user.id
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie("session_token", token, httponly=True)
    return response


@router.get("/register")
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@router.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    if len(username) < 3:
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": "Имя пользователя минимум 3 символа"}
        )
    if len(password) < 4:
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": "Пароль минимум 4 символа"}
        )

    result = await db.execute(select(User).where(User.username == username))
    if result.scalar_one_or_none():
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": "Это имя уже занято"}
        )

    hashed = _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()
    user = User(username=username, password_hash=hashed)
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = secrets.token_hex(32)
    sessions[token] = user.id
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie("session_token", token, httponly=True)
    return response


@router.get("/logout")
async def logout(request: Request):
    token = request.cookies.get("session_token")
    if token and token in sessions:
        del sessions[token]
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("session_token")
    return response
