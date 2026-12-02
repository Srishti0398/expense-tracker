import datetime as dt
import hashlib
import hmac
import os
import sqlite3
import time

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

SECRET = os.getenv("SECRET_KEY", "dev-only-secret-key-change-me-before-deploying-1234")
DB_PATH = os.getenv("DB_PATH", "expenses.db")

app = FastAPI(title="Expense Tracker")
oauth2 = OAuth2PasswordBearer(tokenUrl="login")


# ---------- Database ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            title TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL
        );
        """
    )
    conn.close()


init_db()


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# ---------- Auth helpers ----------
def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 100_000
    ).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt = stored.split("$")[0]
    return hmac.compare_digest(hash_password(password, salt), stored)


def create_token(user_id: int) -> str:
    payload = {"sub": str(user_id), "exp": int(time.time()) + 3600}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def current_user_id(token: str = Depends(oauth2)) -> int:
    try:
        return int(jwt.decode(token, SECRET, algorithms=["HS256"])["sub"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")


# ---------- Web page ----------
@app.get("/", include_in_schema=False)
def home():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))


# ---------- Schemas ----------
class Credentials(BaseModel):
    username: str = Field(min_length=3)
    password: str = Field(min_length=6)


class ExpenseIn(BaseModel):
    title: str = Field(min_length=1)
    amount: float = Field(gt=0)
    category: str = Field(min_length=1)
    date: dt.date


# ---------- Auth routes ----------
@app.post("/register", status_code=201)
def register(creds: Credentials, db: sqlite3.Connection = Depends(get_db)):
    try:
        db.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (creds.username, hash_password(creds.password)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Username already taken")
    return {"message": "User created"}


@app.post("/login")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: sqlite3.Connection = Depends(get_db),
):
    user = db.execute(
        "SELECT id, password_hash FROM users WHERE username = ?", (form.username,)
    ).fetchone()
    if not user or not verify_password(form.password, user["password_hash"]):
        raise HTTPException(401, "Wrong username or password")
    return {"access_token": create_token(user["id"]), "token_type": "bearer"}


# ---------- Expense CRUD ----------
@app.post("/expenses", status_code=201)
def add_expense(
    e: ExpenseIn,
    uid: int = Depends(current_user_id),
    db: sqlite3.Connection = Depends(get_db),
):
    cur = db.execute(
        "INSERT INTO expenses (user_id, title, amount, category, date) "
        "VALUES (?, ?, ?, ?, ?)",
        (uid, e.title, e.amount, e.category, e.date.isoformat()),
    )
    db.commit()
    return {"id": cur.lastrowid, **e.model_dump(mode="json")}


@app.get("/expenses")
def list_expenses(
    category: str | None = None,
    uid: int = Depends(current_user_id),
    db: sqlite3.Connection = Depends(get_db),
):
    sql = "SELECT id, title, amount, category, date FROM expenses WHERE user_id = ?"
    params: list = [uid]
    if category:
        sql += " AND category = ?"
        params.append(category)
    rows = db.execute(sql + " ORDER BY date DESC", params).fetchall()
    return [dict(r) for r in rows]


@app.put("/expenses/{expense_id}")
def update_expense(
    expense_id: int,
    e: ExpenseIn,
    uid: int = Depends(current_user_id),
    db: sqlite3.Connection = Depends(get_db),
):
    cur = db.execute(
        "UPDATE expenses SET title=?, amount=?, category=?, date=? "
        "WHERE id=? AND user_id=?",
        (e.title, e.amount, e.category, e.date.isoformat(), expense_id, uid),
    )
    db.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, "Expense not found")
    return {"id": expense_id, **e.model_dump(mode="json")}


@app.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(
    expense_id: int,
    uid: int = Depends(current_user_id),
    db: sqlite3.Connection = Depends(get_db),
):
    cur = db.execute(
        "DELETE FROM expenses WHERE id=? AND user_id=?", (expense_id, uid)
    )
    db.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, "Expense not found")


# ---------- Monthly summary ----------
@app.get("/summary")
def monthly_summary(
    month: str = Query(pattern=r"^\d{4}-\d{2}$", description="e.g. 2026-11"),
    uid: int = Depends(current_user_id),
    db: sqlite3.Connection = Depends(get_db),
):
    rows = db.execute(
        "SELECT category, SUM(amount) AS total, COUNT(*) AS count "
        "FROM expenses WHERE user_id = ? AND substr(date, 1, 7) = ? "
        "GROUP BY category ORDER BY total DESC",
        (uid, month),
    ).fetchall()
    by_category = [dict(r) for r in rows]
    return {
        "month": month,
        "total": round(sum(r["total"] for r in by_category), 2),
        "by_category": by_category,
    }