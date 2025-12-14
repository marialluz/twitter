from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import Optional, List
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

processes = [
    "http://localhost:8080",
    "http://localhost:8081",
    "http://localhost:8082",
]
N = len(processes)

# Vector clock local (um contador por processo)
local_vc: List[int] = [0] * N

# Estado do “Twitter”
posts = {}  # evtId -> Event
replies = defaultdict(list)  # parentEvtId -> [Event]

# Controle de duplicatas e buffer causal
seen_evt_ids = set()
buffer: List["Event"] = []

# ------------------------------------------------------------
# Modelo de evento
# ------------------------------------------------------------
class Event(BaseModel):
    processId: int
    evtId: str
    parentEvtId: Optional[str] = None
    author: str
    text: str

    # Relógio vetorial: obrigatório para causal
    vclock: List[int] = Field(default_factory=list)


# ------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------
@app.post("/post")
def post(msg: Event):
    """
    Evento criado localmente:
      - incrementa local_vc[myProcessId]
      - anexa vclock ao evento
      - entrega localmente (sem buffer, pois foi gerado aqui)
      - replica para os outros nós via /share
    """
    # Garante que a msg foi “criada” por este processo
    # (nos seus testes com curl, você vai mandar processId coerente)
    if msg.processId != myProcessId:
        # Em geral, você pode rejeitar; aqui só ajustamos para evitar confusão
        msg.processId = myProcessId

    # Incrementa relógio vetorial local
    local_vc[myProcessId] += 1
    msg.vclock = local_vc.copy()

    deliver(msg)

    # Replica para os demais
    for i, proc in enumerate(processes):
        if i != myProcessId:
            async_send(f"{proc}/share", msg.model_dump())

    return {"status": "ok", "replica": myProcessId, "vc": local_vc}


@app.post("/share")
def share(msg: Event):
    """
    Recebe evento de outra réplica:
      - tenta entregar causalmente
      - se não puder, vai pro buffer
      - tenta drenar o buffer após receber algo
    """
    receive(msg)
    return {"status": "received", "replica": myProcessId, "vc": local_vc}


# ------------------------------------------------------------
# Rede
# ------------------------------------------------------------
def async_send(url: str, payload: dict):
    def worker():
        try:
            # (Opcional) delay pra simular rede fora de ordem
            # Ajuda MUITO a ver o buffer em ação
            if myProcessId == 0:
                time.sleep(1.5)

            requests.post(url, json=payload, timeout=3)
        except Exception as e:
            print(f"[Replica {myProcessId}] Erro ao enviar para {url}: {e}")

    threading.Thread(target=worker, daemon=True).start()


# ------------------------------------------------------------
# Consistência Causal
# ------------------------------------------------------------
def is_deliverable(msg: Event) -> bool:
    """
    Regra clássica de entrega causal com vector clock:
    Para msg de processId = j, com vclock = V:

    1) V[j] == local_vc[j] + 1
    2) Para todo k != j: V[k] <= local_vc[k]

    Além disso (regra extra do enunciado):
    - Se msg é reply, só entrega se parentEvtId já existe em posts.
    """
    j = msg.processId
    V = msg.vclock

    if not V or len(V) != N:
        return False

    # Regra extra: reply não pode ser entregue sem o post pai
    if msg.parentEvtId is not None and msg.parentEvtId not in posts:
        return False

    # Condição 1
    if V[j] != local_vc[j] + 1:
        return False

    # Condição 2
    for k in range(N):
        if k == j:
            continue
        if V[k] > local_vc[k]:
            return False

    return True


def receive(msg: Event):
    """
    Ao receber:
      - ignora duplicatas
      - se deliverable -> entrega
      - senão -> buffer
      - tenta drenar buffer
    """
    if msg.evtId in seen_evt_ids:
        return

    if is_deliverable(msg):
        deliver(msg)
        drain_buffer()
    else:
        buffer.append(msg)
        showStatus(note=f"BUFFERED {msg.evtId}")


def drain_buffer():
    """
    Tenta entregar mensagens do buffer enquanto for possível.
    """
    made_progress = True
    while made_progress:
        made_progress = False

        remaining = []
        for m in buffer:
            if m.evtId in seen_evt_ids:
                continue

            if is_deliverable(m):
                deliver(m)
                made_progress = True
            else:
                remaining.append(m)

        buffer[:] = remaining

    showStatus(note="BUFFER DRAINED")


def deliver(msg: Event):
    """
    Entrega definitiva do evento:
      - marca como visto
      - atualiza estado (posts/replies)
      - atualiza local_vc = max(local_vc, msg.vclock) e também garante o +1
      - mostra feed
    """
    seen_evt_ids.add(msg.evtId)

    # Aplica no feed
    if msg.parentEvtId is None:
        posts[msg.evtId] = msg
    else:
        replies[msg.parentEvtId].append(msg)

    # Atualiza VC local (merge)
    for i in range(N):
        local_vc[i] = max(local_vc[i], msg.vclock[i])

    showFeed()


# ------------------------------------------------------------
# Apresentação / debug
# ------------------------------------------------------------
def showStatus(note: str = ""):
    if note:
        print(f"\n[Replica {myProcessId}] {note} | VC={local_vc} | buffer={len(buffer)}")


def showFeed():
    print("\n" + "=" * 60)
    print(f"Replica {myProcessId} | VC={local_vc} | buffer={len(buffer)}")
    print("=" * 60)

    # Ordena posts por (max do VC, evtId) só pra ficar estável na tela
    def post_key(item):
        evtId, ev = item
        return (max(ev.vclock) if ev.vclock else 0, evtId)

    for evtId, p in sorted(posts.items(), key=post_key):
        print(f"[POST] {p.evtId} | {p.author}: {p.text} | vc={p.vclock}")

        # Replies do post (ordem estável)
        for r in sorted(replies.get(evtId, []), key=lambda x: (max(x.vclock) if x.vclock else 0, x.evtId)):
            print(f"   ↳ [REPLY] {r.evtId} | {r.author}: {r.text} | vc={r.vclock}")

    # IMPORTANTE: em causal NÃO mostramos replies órfãs
    # porque elas ficam no buffer até o pai chegar
    print("=" * 60)


# ------------------------------------------------------------
# Inicialização
# ------------------------------------------------------------
if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python3 consistencia-causal.py <processId>")
        sys.exit(1)

    myProcessId = int(sys.argv[1])
    host, port = processes[myProcessId].replace("http://", "").split(":")

    uvicorn.run(app, host=host, port=int(port))
