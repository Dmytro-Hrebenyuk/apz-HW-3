from fastapi import FastAPI
import hazelcast
import os
import time

app = FastAPI()

# Each logging-service instance connects to its own Hazelcast node
# but they all form one cluster and share the same Distributed Map
HZ_HOST = os.getenv("HZ_HOST", "hazelcast-1")
SERVICE_NAME = os.getenv("SERVICE_NAME", "logging-service-1")

hz_client = None
transactions_map = None


def get_hz_client():
    global hz_client, transactions_map
    if transactions_map is None:
        print(f"[{SERVICE_NAME}] Connecting to Hazelcast at {HZ_HOST}:5701 ...")
        hz_client = hazelcast.HazelcastClient(
            cluster_members=[f"{HZ_HOST}:5701"],
            cluster_name="dev",
        )
        transactions_map = hz_client.get_map("transactions").blocking()
        print(f"[{SERVICE_NAME}] Connected to Hazelcast!")
    return transactions_map


@app.on_event("startup")
def startup():
    retries = 10
    for i in range(retries):
        try:
            get_hz_client()
            return
        except Exception as e:
            print(f"[{SERVICE_NAME}] Hazelcast not ready ({i+1}/{retries}): {e}")
            time.sleep(3)
    print(f"[{SERVICE_NAME}] WARNING: Could not connect to Hazelcast on startup")


@app.post("/log")
def log_transaction(msg: dict):
    tx_map = get_hz_client()
    key = str(msg["transaction_ID"])
    tx_map.put(key, msg)
    print(f"[{SERVICE_NAME}] Stored transaction {key}: {msg}")
    return {"status": "ok", "stored_by": SERVICE_NAME}


@app.get("/user/{user_id}")
def get_transactions(user_id: int):
    tx_map = get_hz_client()
    all_values = tx_map.values()
    user_transactions = [t for t in all_values if t["user_Id"] == user_id]
    print(f"[{SERVICE_NAME}] GET transactions for user {user_id}: {len(user_transactions)} found")
    return {"transactions": user_transactions, "served_by": SERVICE_NAME}


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE_NAME}