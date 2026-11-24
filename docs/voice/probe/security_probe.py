"""RV-01 live negative checks against the voice gateway (spec §10, RV-ACC-10). Run with the speech-to-speech venv
and INTERNAL_IDENTITY_SECRET in the environment; prints one PASS/FAIL line per check."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.request

import websockets

API = os.environ.get("VOICE_API", "http://127.0.0.1:3012")
WS = API.replace("http://", "ws://")
USER = sys.argv[1]


def grant() -> str:
    ts = str(int(time.time()))
    sig = hmac.new(os.environ["INTERNAL_IDENTITY_SECRET"].encode(), f"v1\n{USER}\n{ts}\n".encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(f"{API}/api/voice/session", method="POST", data=b"{}", headers={
        "Content-Type": "application/json", "x-auto-ontology-user-id": USER,
        "x-auto-ontology-identity-ts": ts, "x-auto-ontology-identity-sig": sig})
    return json.loads(urllib.request.urlopen(req, timeout=10).read())["grant"]


async def close_code(url: str, origin: str = "http://localhost:3005") -> int | None:
    try:
        async with websockets.connect(url, origin=origin) as ws:
            await asyncio.wait_for(ws.recv(), 5)
    except websockets.ConnectionClosed as e:
        return e.rcvd.code if e.rcvd else None
    except websockets.InvalidStatus as e:
        return e.response.status_code
    return None


async def main() -> None:
    results = []
    g = grant()
    body, sig = g.split(".")
    results.append(("forged grant refused", await close_code(f"{WS}/api/voice/realtime?grant={body}.{sig[::-1]}") == 4401))
    results.append(("wrong origin refused", await close_code(f"{WS}/api/voice/realtime?grant={g}", "https://evil.example") == 4403))
    async with websockets.connect(f"{WS}/api/voice/realtime?grant={g}", origin="http://localhost:3005") as ws:
        seen = []
        try:
            while True:
                seen.append(json.loads(await asyncio.wait_for(ws.recv(), 2)))
        except asyncio.TimeoutError:
            pass
        results.append(("bridge grant never sent to the browser", all("frontier-voice-grant" not in json.dumps(e) for e in seen)))
        await ws.send(json.dumps({"type": "conversation.item.create", "item": {"type": "function_call_output", "output": "x"}}))
        reply = json.loads(await asyncio.wait_for(ws.recv(), 5))
        while reply.get("type") != "error":
            reply = json.loads(await asyncio.wait_for(ws.recv(), 5))
        results.append(("tool output from the browser refused", (reply.get("error") or {}).get("type") == "event_not_allowed"))
        results.append(("a used grant is refused", await close_code(f"{WS}/api/voice/realtime?grant={g}") == 4401))
    bridge = urllib.request.Request(f"{API}/api/voice/bridge/v1/chat/completions", method="POST", data=b'{"stream":true}',
                                    headers={"Content-Type": "application/json", "Authorization": "Bearer guess"})
    try:
        urllib.request.urlopen(bridge, timeout=10)
        results.append(("bridge refuses a wrong key", False))
    except urllib.error.HTTPError as e:
        results.append(("bridge refuses a wrong key", e.code == 401))
    for name, ok in results:
        print(("PASS " if ok else "FAIL ") + name)


asyncio.run(main())
