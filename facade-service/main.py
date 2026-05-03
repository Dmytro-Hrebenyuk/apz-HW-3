from fastapi import FastAPI, HTTPException
import httpx
import time
import random

app = FastAPI()

LOGGING_SERVICES = [
    "http://logging-service-1:8081",
    "http://logging-service-2:8081",
    "http://logging-service-3:8081",
]

COUNTER_URL = "http://counter-service:8082"

last_logging_call_ms = 0
last_counter_call_ms = 0


def get_shuffled_logging_services():
    services = LOGGING_SERVICES.copy()
    random.shuffle(services)
    return services


@app.post("/transaction")
async def transaction(msg: dict):
    global last_logging_call_ms, last_counter_call_ms

    user_id = msg["user_Id"]
    amount = msg["amount"]
    transaction_id = int(time.time() * 1000)

    payload = {
        "transaction_ID": transaction_id,
        "user_Id": user_id,
        "amount": amount,
    }

    # Try logging services in random order with fallback
    services = get_shuffled_logging_services()
    logged = False
    chosen_service = None

    async with httpx.AsyncClient(timeout=3.0) as client:
        for service_url in services:
            try:
                start = time.time()
                resp = await client.post(f"{service_url}/log", json=payload)
                last_logging_call_ms = (time.time() - start) * 1000
                resp.raise_for_status()
                logged = True
                chosen_service = service_url
                print(f"[FACADE] POST /log -> {service_url} ({last_logging_call_ms:.1f}ms)")
                break
            except Exception as e:
                print(f"[FACADE] logging-service {service_url} unavailable: {e}, trying next...")

        if not logged:
            raise HTTPException(status_code=503, detail="All logging services unavailable")

        # Counter service
        try:
            start = time.time()
            resp = await client.post(f"{COUNTER_URL}/update", json=payload)
            last_counter_call_ms = (time.time() - start) * 1000
            resp.raise_for_status()
            balance = resp.json()["balance"]
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"Counter service unavailable: {e}")

    return {
        "transaction_ID": transaction_id,
        "balance": balance,
        "logging_service_used": chosen_service,
        "logging_ms": last_logging_call_ms,
        "counter_ms": last_counter_call_ms,
    }


@app.get("/transactions/{user_id}")
async def get_transactions(user_id: int):
    services = get_shuffled_logging_services()

    async with httpx.AsyncClient(timeout=3.0) as client:
        for service_url in services:
            try:
                resp = await client.get(f"{service_url}/user/{user_id}")
                resp.raise_for_status()
                print(f"[FACADE] GET /user/{user_id} -> {service_url}")
                return resp.json()
            except Exception as e:
                print(f"[FACADE] logging-service {service_url} unavailable: {e}, trying next...")

    raise HTTPException(status_code=503, detail="All logging services unavailable")


@app.get("/timing")
def get_timing():
    return {
        "last_logging_call_ms": last_logging_call_ms,
        "last_counter_call_ms": last_counter_call_ms,
    }


@app.post("/reset-timing")
def reset_timing():
    global last_logging_call_ms, last_counter_call_ms
    last_logging_call_ms = 0
    last_counter_call_ms = 0
    return {"status": "reset"}