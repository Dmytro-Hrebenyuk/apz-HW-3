from fastapi import FastAPI, HTTPException
import psycopg2
import psycopg2.extras
import os
import time

app = FastAPI()

DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "counterdb")
DB_USER = os.getenv("DB_USER", "user")
DB_PASS = os.getenv("DB_PASS", "password")

conn = None


def get_conn():
    global conn
    if conn is None or conn.closed:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASS,
        )
        conn.autocommit = True
    return conn


def init_db():
    retries = 10
    for i in range(retries):
        try:
            c = get_conn()
            with c.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS balances (
                        user_id BIGINT PRIMARY KEY,
                        balance NUMERIC DEFAULT 0
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS transactions (
                        transaction_id BIGINT PRIMARY KEY,
                        user_id BIGINT NOT NULL,
                        amount NUMERIC NOT NULL,
                        created_at TIMESTAMP DEFAULT NOW()
                    )
                """)
            print("[COUNTER] DB initialized")
            return
        except Exception as e:
            print(f"[COUNTER] DB not ready ({i+1}/{retries}): {e}")
            time.sleep(3)
    raise RuntimeError("Cannot connect to PostgreSQL")


@app.on_event("startup")
def startup():
    init_db()


@app.post("/update")
def update(msg: dict):
    user_id = msg["user_Id"]
    amount = msg["amount"]
    transaction_id = msg["transaction_ID"]

    c = get_conn()
    with c.cursor() as cur:
        # Insert transaction
        cur.execute(
            "INSERT INTO transactions (transaction_id, user_id, amount) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (transaction_id, user_id, amount),
        )
        # Upsert balance
        cur.execute("""
            INSERT INTO balances (user_id, balance)
            VALUES (%s, %s)
            ON CONFLICT (user_id)
            DO UPDATE SET balance = balances.balance + EXCLUDED.balance
            RETURNING balance
        """, (user_id, amount))
        balance = cur.fetchone()[0]

    print(f"[COUNTER] user={user_id} tx={transaction_id} amount={amount} => balance={balance}")
    return {"balance": float(balance)}


@app.get("/balance/{user_id}")
def get_balance(user_id: int):
    c = get_conn()
    with c.cursor() as cur:
        cur.execute("SELECT balance FROM balances WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
    return {"balance": float(row[0]) if row else 0}


@app.get("/balances")
def get_all_balances():
    c = get_conn()
    with c.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT user_id, balance FROM balances")
        rows = cur.fetchall()
    return {str(r["user_id"]): float(r["balance"]) for r in rows}


@app.get("/health")
def health():
    return {"status": "ok"}