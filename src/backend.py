"""
backend.py
==========
FastAPI backend for bhajan live lyric tracker.

Wraps the IndicConformer pipeline, exposes:
  WS  /ws          — broadcasts state to all connected clients
  GET /bhajans      — list available bhajan JSON files
  POST /load        — load a bhajan
  POST /pause       — toggle mic pause
  POST /advance     — manual line advance/back

USAGE:
    uvicorn src.backend:app --host 0.0.0.0 --port 8000
"""

import asyncio
import glob
import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np
import torch
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from rapidfuzz import fuzz

# ── Config ────────────────────────────────────────────────────────────────────

CHUNK_SEC   = 3
SAMPLE_RATE = 16000
LOOKAHEAD   = 2
LANGUAGE    = "gu"
LYRICS_DIR  = "lyrics"

JUMP_THRESHOLDS = {
    1: (65, 0),
    2: (80, 15),
}

# ── App & state ───────────────────────────────────────────────────────────────

app = FastAPI(title="Bhajan Live Lyrics")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

state = {
    "bhajan_title":  "",
    "bhajan_lines":  [],
    "current_idx":   0,
    "last_score":    0.0,
    "last_heard":    "",
    "is_paused":     False,
    "is_running":    False,
}

_connections: list[WebSocket] = []
_loop: Optional[asyncio.AbstractEventLoop] = None
_model = None
_audio_q: queue.Queue = queue.Queue()
_pipeline_thread: Optional[threading.Thread] = None

# ── Matching logic (mirrors live_terminal.py) ─────────────────────────────────

def try_advance(heard_gu: str, lines: list, current: int) -> tuple[int, float]:
    stay_score = fuzz.partial_ratio(heard_gu, lines[current]["guj"])
    window_end = min(current + 1 + LOOKAHEAD, len(lines))
    best_score = 0.0
    best_jump  = 0

    for i, line in enumerate(lines[current + 1 : window_end], start=1):
        score = fuzz.partial_ratio(heard_gu, line["guj"])
        if score > best_score:
            best_score = score
            best_jump  = i

    if best_jump == 0:
        return current, stay_score

    min_score, min_gap = JUMP_THRESHOLDS.get(best_jump, (95, 25))
    if best_score >= min_score and best_score > stay_score + min_gap:
        return current + best_jump, best_score

    return current, stay_score

# ── WebSocket broadcast ───────────────────────────────────────────────────────

def build_state_msg() -> dict:
    lines = state["bhajan_lines"]
    return {
        "type":         "state",
        "bhajan_title": state["bhajan_title"],
        "current_idx":  state["current_idx"],
        "total_lines":  len(lines),
        "last_score":   round(state["last_score"], 1),
        "last_heard":   state["last_heard"],
        "is_paused":    state["is_paused"],
        "lines": [{"display": l["display"], "index": i} for i, l in enumerate(lines)],
    }


async def _broadcast(msg: dict):
    dead = []
    for ws in list(_connections):
        try:
            await ws.send_json(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _connections.remove(ws)


def broadcast_from_thread(msg: dict):
    if _loop is not None:
        asyncio.run_coroutine_threadsafe(_broadcast(msg), _loop)

# ── IndicConformer pipeline (background thread) ───────────────────────────────

def load_model():
    global _model
    if _model is not None:
        return
    from transformers import AutoModel
    print("Loading IndicConformer...", flush=True)
    _model = AutoModel.from_pretrained(
        "ai4bharat/indic-conformer-600m-multilingual",
        trust_remote_code=True
    )
    _model.eval()
    print("Model ready.", flush=True)


def pipeline_loop():
    import sounddevice as sd

    def audio_callback(indata, frames, time_info, status):
        _audio_q.put(indata[:, 0].copy())

    stream = sd.InputStream(
        samplerate = SAMPLE_RATE,
        channels   = 1,
        dtype      = "float32",
        blocksize  = CHUNK_SEC * SAMPLE_RATE,
        callback   = audio_callback,
    )
    stream.start()
    print("Mic open.", flush=True)

    while state["is_running"]:
        try:
            audio_np = _audio_q.get(timeout=2)
        except queue.Empty:
            continue

        if state["is_paused"]:
            continue

        if not state["bhajan_lines"]:
            continue

        rms = float(np.sqrt(np.mean(audio_np ** 2)))
        if rms < 0.005:
            continue

        wav_tensor = torch.tensor(audio_np).unsqueeze(0)
        try:
            raw = _model(wav_tensor, LANGUAGE, "rnnt")
        except Exception as e:
            print(f"ASR error: {e}", flush=True)
            continue

        gu_text = (raw or "").strip()
        if not gu_text:
            continue

        state["last_heard"] = gu_text

        lines   = state["bhajan_lines"]
        cur     = state["current_idx"]
        total   = len(lines)

        if cur < total - 1:
            new_idx, score = try_advance(gu_text, lines, cur)
            state["current_idx"] = new_idx
            state["last_score"]  = score

        broadcast_from_thread(build_state_msg())

    stream.stop()
    print("Pipeline stopped.", flush=True)

# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    global _loop, _pipeline_thread
    _loop = asyncio.get_running_loop()

    threading.Thread(target=load_model, daemon=True).start()

    state["is_running"] = True
    _pipeline_thread = threading.Thread(target=pipeline_loop, daemon=True)
    _pipeline_thread.start()

# ── WebSocket endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    _connections.append(ws)
    await ws.send_json(build_state_msg())  # send current state immediately
    try:
        while True:
            await ws.receive_text()  # keep alive; clients don't send messages
    except WebSocketDisconnect:
        if ws in _connections:
            _connections.remove(ws)

# ── REST endpoints ────────────────────────────────────────────────────────────

@app.get("/bhajans")
def list_bhajans():
    files = sorted(Path(LYRICS_DIR).glob("*_en.json"))
    return {"bhajans": [f.name for f in files]}


class LoadBody(BaseModel):
    filename: str

@app.post("/load")
async def load_bhajan(body: LoadBody):
    path = Path(LYRICS_DIR) / body.filename
    if not path.exists():
        return {"ok": False, "error": "File not found"}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    state["bhajan_title"] = data["title"]
    state["bhajan_lines"] = data["lines"]
    state["current_idx"]  = 0
    state["last_score"]   = 0.0
    state["last_heard"]   = ""
    await _broadcast(build_state_msg())
    return {"ok": True}


@app.post("/pause")
async def toggle_pause():
    state["is_paused"] = not state["is_paused"]
    await _broadcast(build_state_msg())
    return {"is_paused": state["is_paused"]}


class AdvanceBody(BaseModel):
    delta: int

@app.post("/advance")
async def advance(body: AdvanceBody):
    total = len(state["bhajan_lines"])
    if total == 0:
        return {"current_idx": 0}
    new_idx = max(0, min(total - 1, state["current_idx"] + body.delta))
    state["current_idx"] = new_idx
    await _broadcast(build_state_msg())
    return {"current_idx": new_idx}


# ── Serve built frontend (optional) ──────────────────────────────────────────

frontend_dist = Path("frontend/dist")
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="static")
