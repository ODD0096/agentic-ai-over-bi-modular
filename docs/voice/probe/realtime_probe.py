"""RV-00 probe: stream a spoken question into the local speech-to-speech Realtime server at real-time pace and time
every event (Realtime Voice Engine spec §6, §13). Run it with the speech-to-speech venv (it needs ``websockets``):

    ~/tools/voice-s2s/.venv/bin/python docs/voice/probe/realtime_probe.py fixtures/q01.pcm --out results/q01.json

The input is raw 16 kHz mono PCM16 (the server's native pipeline rate). ``--barge_in other.pcm`` streams a second
utterance while the assistant is speaking and measures how quickly its audio stops. Nothing here touches the app or
any business data: the server's own local LLM answers, which is allowed for this technical smoke test only.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import time
import wave
from pathlib import Path

import websockets

RATE = 16000
CHUNK_MS = 20
CHUNK = RATE * 2 * CHUNK_MS // 1000  # bytes of PCM16 per chunk


def session_update() -> dict:
    return {
        "type": "session.update",
        "session": {
            "type": "realtime",
            "extensions": ["speech_to_speech.input_audio_transcription.snapshot"],
            "audio": {"input": {"turn_detection": {"type": "server_vad", "interrupt_response": True}}, "output": {}},
            "instructions": "Answer in one short English sentence.",
        },
    }


async def stream(ws: websockets.ClientConnection, pcm: bytes, t0: float, log: list, label: str,
                 lead_s: float = 0.0) -> None:
    silence = b"\x00" * CHUNK
    for _ in range(int(lead_s * 1000 / CHUNK_MS)):  # silence first: let the greeting finish
        await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(silence).decode()}))
        await asyncio.sleep(CHUNK_MS / 1000)
    log.append({"t": time.monotonic() - t0, "type": f"probe.{label}.speech_begin"})
    for i in range(0, len(pcm), CHUNK):
        await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm[i:i + CHUNK]).decode()}))
        await asyncio.sleep(CHUNK_MS / 1000)
    log.append({"t": time.monotonic() - t0, "type": f"probe.{label}.speech_end"})
    silence = b"\x00" * CHUNK
    for _ in range(int(1500 / CHUNK_MS)):  # trailing silence so the VAD closes the turn
        await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(silence).decode()}))
        await asyncio.sleep(CHUNK_MS / 1000)


def gateway_url(args: argparse.Namespace) -> str:
    """A session grant from our API as ``--user`` (signed like the Next.js gateway), then the gateway's URL."""
    import hashlib
    import hmac
    import os
    import urllib.request

    secret = os.environ["INTERNAL_IDENTITY_SECRET"].encode()
    ts = str(int(time.time()))
    sig = hmac.new(secret, f"v1\n{args.user}\n{ts}\n".encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        f"{args.api}/api/voice/session", method="POST", data=json.dumps({"conversation_id": args.conversation}).encode(),
        headers={"Content-Type": "application/json", "x-auto-ontology-user-id": args.user,
                 "x-auto-ontology-identity-ts": ts, "x-auto-ontology-identity-sig": sig})
    body = json.loads(urllib.request.urlopen(req, timeout=10).read())
    ws = args.api.replace("http://", "ws://").replace("https://", "wss://")
    return f"{ws}{body['ws_path']}?grant={body['grant']}"


async def run(args: argparse.Namespace) -> dict:
    pcm = Path(args.pcm).read_bytes()
    barge = Path(args.barge_in).read_bytes() if args.barge_in else None
    log: list[dict] = []
    audio_out = bytearray()
    t0 = time.monotonic()
    url = gateway_url(args) if args.user else args.url
    extra = {"origin": args.origin} if args.user else {}
    async with websockets.connect(url, max_size=None, **extra) as ws:
        await ws.send(json.dumps(session_update()))
        sender = asyncio.create_task(stream(ws, pcm, t0, log, "q", args.lead_s))
        barge_sent = False
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError:
                if sender.done() and any(e["type"] == "response.done" for e in log) and not (barge and not barge_sent):
                    if barge is None or sum(e["type"] == "response.done" for e in log) >= 2:
                        break
                continue
            ev = json.loads(raw)
            t = time.monotonic() - t0
            kind = ev.get("type", "")
            row = {"t": round(t, 4), "type": kind}
            for k in ("item_id", "response_id", "delta", "transcript", "text"):
                if k in ev and isinstance(ev[k], str):
                    row[k] = ev[k][:200] if k != "delta" or "audio" not in kind else len(ev[k])
            if kind == "response.done":
                row["status"] = (ev.get("response") or {}).get("status")
            log.append(row)
            if kind == "response.output_audio.delta":
                audio_out.extend(base64.b64decode(ev["delta"]))
                if barge and not barge_sent and sum(e["type"] == "response.output_audio.delta" for e in log) >= 5:
                    barge_sent = True
                    asyncio.create_task(stream(ws, barge, t0, log, "barge"))
        sender.cancel()
    if args.wav and audio_out:
        with wave.open(args.wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(bytes(audio_out))
    return {"input": args.pcm, "events": log, "audio_out_seconds": round(len(audio_out) / (RATE * 2), 2)}


def summary(r: dict) -> dict:
    ev = r["events"]

    def first(kind: str, after: float = -1.0) -> float | None:
        return next((e["t"] for e in ev if e["type"] == kind and e["t"] > after), None)

    begin, end = first("probe.q.speech_begin"), first("probe.q.speech_end")
    partial = min(filter(None, [first("conversation.item.input_audio_transcription.delta"),
                                first("speech_to_speech.input_audio_transcription.snapshot")]), default=None)
    final = first("conversation.item.input_audio_transcription.completed")
    stopped = first("input_audio_buffer.speech_stopped")
    final_text = next((e.get("transcript") for e in ev if e["type"] == "conversation.item.input_audio_transcription.completed"), None)
    audio1 = first("response.output_audio.delta")
    said = next((e.get("transcript") for e in ev if e["type"] == "response.output_audio_transcript.done"), None)
    out = {
        "partial_after_speech_begin_ms": round((partial - begin) * 1000) if partial and begin is not None else None,
        "partial_before_final": bool(partial and final and partial < final),
        "final_after_speech_end_ms": round((final - end) * 1000) if final and end else None,
        "final_after_vad_stop_ms": round((final - stopped) * 1000) if final and stopped else None,
        "vad_stop_after_speech_end_ms": round((stopped - end) * 1000) if stopped and end else None,
        "first_audio_after_final_ms": round((audio1 - final) * 1000) if audio1 and final else None,
        "user_final_text": final_text,
        "assistant_spoken_text": said,
        "audio_out_seconds": r["audio_out_seconds"],
    }
    bb = first("probe.barge.speech_begin")
    if bb is not None:
        last_old_audio = max((e["t"] for e in ev if e["type"] == "response.output_audio.delta" and e["t"] < bb + 5
                              and not any(x["type"] == "input_audio_buffer.speech_started" and bb <= x["t"] <= e["t"] for x in ev)), default=None)
        started = first("input_audio_buffer.speech_started", bb)
        cancelled = next((e["t"] for e in ev if e["type"] == "response.done" and e.get("status") in ("cancelled", "incomplete") and e["t"] > bb), None)
        out["barge_speech_started_after_begin_ms"] = round((started - bb) * 1000) if started else None
        out["barge_response_cancelled_after_speech_started_ms"] = round((cancelled - started) * 1000) if cancelled and started else None
        out["last_old_audio_after_speech_started_ms"] = round((last_old_audio - started) * 1000) if last_old_audio and started else None
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("pcm")
    p.add_argument("--url", default="ws://127.0.0.1:8765/v1/realtime")
    p.add_argument("--barge_in")
    p.add_argument("--user", help="go through the gateway as this user id (needs INTERNAL_IDENTITY_SECRET)")
    p.add_argument("--api", default="http://127.0.0.1:3012")
    p.add_argument("--origin", default="http://localhost:3005")
    p.add_argument("--conversation")
    p.add_argument("--lead_s", type=float, default=0.0, help="seconds of silence before speaking")
    p.add_argument("--timeout", type=float, default=90)
    p.add_argument("--out")
    p.add_argument("--wav")
    args = p.parse_args()
    r = asyncio.run(run(args))
    r["summary"] = summary(r)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(r, indent=1))
    print(json.dumps(r["summary"]))


if __name__ == "__main__":
    main()
