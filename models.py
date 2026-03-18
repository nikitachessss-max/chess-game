from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class Game(Base):
    __tablename__ = "games"

    id = Column(Integer, primary_key=True, index=True)
    invite_code = Column(String(20), unique=True, nullable=False, index=True)
    white_player_id = Column(Integer, nullable=False)
    black_player_id = Column(Integer, nullable=True)
    white_username = Column(String(50), nullable=False)
    black_username = Column(String(50), nullable=True)
    status = Column(String(20), default="waiting")
    result = Column(String(50), nullable=True)
    time_control = Column(Integer, default=600)
    created_at = Column(DateTime, server_default=func.now())
