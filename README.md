# Expense Tracker

An expense tracking app: a FastAPI REST backend with a simple web interface.
Users can sign up, log in, record expenses, and see a monthly summary by category.

<!--**Demo:** -->

<!-- screenshots 
-->

## Features
- Sign up and log in with JWT authentication (passwords stored as salted PBKDF2 hashes)
- Add, edit and delete your own expenses
- Monthly summary with total spent and a per-category breakdown
- Each user can only see and change their own data
- Interactive API docs at `/docs`

## Tech stack
Python, FastAPI, SQLite (raw SQL), PyJWT, Pydantic, HTML/CSS/JavaScript, pytest

## Run locally
```bash
pip install -r requirements.txt
uvicorn main:app --reload
```
Open http://127.0.0.1:8000 for the app, or http://127.0.0.1:8000/docs for the API docs.

Optionally set a real secret key (recommended):
```bash
export SECRET_KEY="a-long-random-string"      # Mac/Linux
$env:SECRET_KEY="a-long-random-string"        # Windows PowerShell
```

## Run tests
```bash
pytest -v
```

## API endpoints
| Method | Path | Description |
|---|---|---|
| POST | /register | Create an account |
| POST | /login | Get an access token |
| POST | /expenses | Add an expense |
| GET | /expenses?category= | List your expenses |
| PUT | /expenses/{id} | Edit an expense |
| DELETE | /expenses/{id} | Delete an expense |
| GET | /summary?month=YYYY-MM | Monthly summary |

## Design decisions
- **Raw SQL instead of an ORM:** keeps the queries visible and easy to reason about, at the cost of some repetition.
- **JWT authentication:** stateless and simple. Tokens expire after 1 hour.
- **Ownership checks in SQL:** every query filters by `user_id`, so one user can't read or change another user's expenses.

## Planned improvements
- Move from SQLite to PostgreSQL
- Deploy with a public link
- Budgets and CSV export

