from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional
from collections import defaultdict
import threading
import time
import sys
import requests
import uvicorn

app = FastAPI()

# ------------------------------------------------------------
# Estado global
# ------------------------------------------------------------
myProcessId = 0
timestamp = 0  # relógio lógico simples (Lamport)
posts = {}     # evtId -> Event
replies = defaultdict(list)  # parentEvtId -> [Event]

processes = [
    "http://localhost:8080",
    "http://localhost:8081",
    "http://localhost:8082",
]

# ------------------------------------------------------------
# Modelo de evento
# ------------------------------------------------------------
class Event(BaseModel):
    processId: int
    evtId: str
    parentEvtId: Optional[str] = None
    author: str
    text: str
    timestamp: Optional[int] = None


# ------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------
@app.post("/post")
def post(msg: Event):
    global timestamp

    # Evento local
    if msg.processId == myProcessId:
        timestamp += 1
        msg.timestamp = timestamp

    processMsg(msg)

    # Reenvia para as outras réplicas
    for i, proc in enumerate(processes):
        if i != myProcessId:
            async_send(f"{proc}/share", msg.dict())

    return {"status": "ok", "replica": myProcessId}


@app.post("/share")
def share(msg: Event):
    processMsg(msg)
    return {"status": "received", "replica": myProcessId}


# ------------------------------------------------------------
# Rede
# ------------------------------------------------------------
def async_send(url: str, payload: dict):
    def worker():
        try:
            # delay artificial para evidenciar inconsistência
            if myProcessId == 0:
                time.sleep(2)

            requests.post(url, json=payload, timeout=3)
        except Exception as e:
            print(f"[Replica {myProcessId}] Erro ao enviar para {url}: {e}")

    threading.Thread(target=worker, daemon=True).start()


# ------------------------------------------------------------
# Aplicação
# ------------------------------------------------------------
def processMsg(msg: Event):
    global timestamp

    # Atualiza relógio lógico
    if msg.timestamp is not None:
        timestamp = max(timestamp, msg.timestamp)

    if msg.parentEvtId is None:
        # Post
        posts[msg.evtId] = msg
    else:
        # Reply (mesmo que o post pai ainda não exista)
        replies[msg.parentEvtId].append(msg)

    showFeed()


# ------------------------------------------------------------
# Debug / Visualização
# ------------------------------------------------------------
def showFeed():
    print("\n" + "=" * 50)
    print(f"Replica {myProcessId} | Clock {timestamp}")
    print("=" * 50)

    # Posts conhecidos
    for evtId, post in sorted(posts.items(), key=lambda x: x[1].timestamp):
        print(f"[POST] {post.evtId} | {post.author}: {post.text} (ts={post.timestamp})")

        for r in replies.get(evtId, []):
            print(f"   ↳ [REPLY] {r.evtId} | {r.author}: {r.text} (ts={r.timestamp})")

    # Replies órfãs
    orphan_replies = [
        r for parent, rs in replies.items()
        if parent not in posts
        for r in rs
    ]

    if orphan_replies:
        print("\n[REPLIES ÓRFÃS]")
        for r in orphan_replies:
            print(f"   ↳ {r.evtId} responde {r.parentEvtId} | {r.author}: {r.text}")

    print("=" * 50)


# ------------------------------------------------------------
# Inicialização
# ------------------------------------------------------------
if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python app.py <processId>")
        sys.exit(1)

    myProcessId = int(sys.argv[1])
    host, port = processes[myProcessId].replace("http://", "").split(":")

    uvicorn.run(app, host=host, port=int(port))
