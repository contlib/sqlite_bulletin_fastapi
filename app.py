import os
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from collections.abc import AsyncGenerator

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "bulletin.db"
load_dotenv(BASE_DIR / ".env")


class AuthCredentials(BaseModel):
    username: str
    password: str


class JoinRequest(AuthCredentials):
    name: str


class PostRequest(BaseModel):
    title: str
    content: str


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    init_db()
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "dev-only-change-this-secret-key"),
    same_site="lax",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.get("/", response_class=HTMLResponse)
@app.get("/index", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/api/auth/status")
async def auth_status(request: Request) -> dict[str, object]:
    if "user_id" in request.session:
        return {
            "logged_in": True,
            "name": request.session["name"],
            "id": request.session["user_id"],
        }
    return {"logged_in": False}


@app.post("/api/auth/login")
async def login(data: AuthCredentials, request: Request) -> JSONResponse:
    with closing(get_db()) as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (data.username,)
        ).fetchone()

    if user and check_password_hash(user["password"], data.password):
        request.session["user_id"] = user["id"]
        request.session["name"] = user["name"]
        return JSONResponse({"success": True})
    return JSONResponse(
        {"success": False, "message": "계정 정보가 일치하지 않습니다."},
        status_code=401,
    )


@app.post("/api/auth/join")
async def join(data: JoinRequest) -> JSONResponse:
    try:
        with closing(get_db()) as conn:
            conn.execute(
                "INSERT INTO users (username, password, name) VALUES (?, ?, ?)",
                (
                    data.username,
                    generate_password_hash(data.password),
                    data.name,
                ),
            )
            conn.commit()
        return JSONResponse({"success": True})
    except sqlite3.IntegrityError:
        return JSONResponse(
            {"success": False, "message": "이미 존재하는 아이디입니다."},
            status_code=400,
        )


@app.post("/api/auth/logout")
async def logout(request: Request) -> dict[str, bool]:
    request.session.clear()
    return {"success": True}


@app.get("/api/posts")
async def get_posts() -> list[dict[str, object]]:
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.title, u.name AS author,
                   strftime('%Y-%m-%d', p.created_at) AS date
            FROM posts p
            JOIN users u ON p.user_id = u.id
            ORDER BY p.id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/posts/{post_id}")
async def get_post(post_id: int, request: Request) -> JSONResponse:
    with closing(get_db()) as conn:
        row = conn.execute(
            """
            SELECT p.id, p.title, p.content, u.name AS author, p.user_id
            FROM posts p
            JOIN users u ON p.user_id = u.id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()

    if row:
        post = dict(row)
        return JSONResponse(
            {
                "post": post,
                "is_owner": request.session.get("user_id") == post["user_id"],
            }
        )
    return JSONResponse({"message": "글이 없습니다."}, status_code=404)


@app.post("/api/posts")
async def write_post(data: PostRequest, request: Request) -> JSONResponse:
    user_id = request.session.get("user_id")
    if user_id is None:
        return JSONResponse({"message": "로그인 필요"}, status_code=401)

    with closing(get_db()) as conn:
        conn.execute(
            "INSERT INTO posts (title, content, user_id) VALUES (?, ?, ?)",
            (data.title, data.content, user_id),
        )
        conn.commit()
    return JSONResponse({"success": True})


@app.put("/api/posts/{post_id}")
async def edit_post(
    post_id: int, data: PostRequest, request: Request
) -> JSONResponse:
    user_id = request.session.get("user_id")
    if user_id is None:
        return JSONResponse({"message": "로그인 필요"}, status_code=401)

    with closing(get_db()) as conn:
        conn.execute(
            "UPDATE posts SET title = ?, content = ? WHERE id = ? AND user_id = ?",
            (data.title, data.content, post_id, user_id),
        )
        conn.commit()
    return JSONResponse({"success": True})


@app.delete("/api/posts/{post_id}")
async def delete_post(post_id: int, request: Request) -> JSONResponse:
    user_id = request.session.get("user_id")
    if user_id is None:
        return JSONResponse({"message": "로그인 필요"}, status_code=401)

    with closing(get_db()) as conn:
        conn.execute(
            "DELETE FROM posts WHERE id = ? AND user_id = ?", (post_id, user_id)
        )
        conn.commit()
    return JSONResponse({"success": True})


if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
