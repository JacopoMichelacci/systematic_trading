"""The recorded demo: our bot against the real exchange engine, on this machine.

    PYTHONPATH=engine:. python scripts/demo_local.py      (about two minutes)

Starts the course exchange on 127.0.0.1, a small market maker, and one seat of
team.trader in its own process. The bot connects and trades; then a market-wide
shock hits and the kill switch must flatten the book and stop the bot. Loss
limit $150 here, so it fires on camera; live it defaults to $10,000.
Nothing leaves this machine: the bot is pointed at localhost with no token.
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys
import time

import websockets
from shared.messages import CancelOrder, Handshake, PlaceOrder

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = os.environ.get("DEMO_PORT", "8799")
URL = f"ws://127.0.0.1:{PORT}"
SEAT, MAKER = "butter_chicken_pasta_trader_1", "demo_maker"
TRADE_SECONDS, AFTER_SECONDS = 45, 50
SHOW = ("Connecting", "Connected", "synced", "SEED BUY", "HEARTBEAT", "Fill:", "SHOCK",
        "KILL SWITCH", "Exchange error", "Traceback")


async def make_market() -> None:
    """Quote both sides of every equity around the venue's mark, forever."""
    async with websockets.connect(URL) as ws:
        await ws.send(Handshake(team_id=MAKER, role="broker", level=1).model_dump_json())
        resting: dict[str, list[str]] = {}
        quoted: dict[str, float] = {}
        async for raw in ws:
            msg = json.loads(raw)
            if msg["type"] == "order_ack" and msg["team_id"] == MAKER:
                resting.setdefault(msg["symbol"], []).append(msg["order_id"])
            if msg["type"] != "book_snapshot" or msg.get("asset_type") != "equity":
                continue
            symbol, mark = msg["symbol"], msg["ref_price"]
            if mark <= 0 or time.monotonic() - quoted.get(symbol, 0.0) < 2.0:
                continue
            quoted[symbol] = time.monotonic()
            for order_id in resting.pop(symbol, []):
                await ws.send(CancelOrder(team_id=MAKER, order_id=order_id,
                                          symbol=symbol).model_dump_json())
            for side, price in (("buy", mark * 0.9995), ("sell", mark * 1.0005)):
                await ws.send(PlaceOrder(team_id=MAKER, symbol=symbol, side=side, quantity=40,
                                         order_type="limit", price=round(price, 2)).model_dump_json())


async def show(stream: asyncio.StreamReader, seen: list[str]) -> None:
    """Print the bot's decisions, plus its P&L line about every five seconds."""
    last = 0.0
    async for raw in stream:
        line = raw.decode(errors="replace").rstrip()
        seen.append(line)
        if any(word in line for word in SHOW):
            print(line, flush=True)
        elif "net_worth=$" in line and time.monotonic() - last > 5:
            last = time.monotonic()
            print("    " + line, flush=True)


async def main() -> int:
    shared = {**os.environ, "PYTHONPATH": f"{ROOT / 'engine'}{os.pathsep}{ROOT}",
              "ARENA_TOKEN": "", "EXCHANGE_URL": URL, "PYTHONUNBUFFERED": "1"}
    venue_env = {**shared, "EXCHANGE_BIND": "127.0.0.1", "EXCHANGE_HOST": "127.0.0.1",
                 "EXCHANGE_PORT": PORT, "SESSION_AUTOOPEN": "true", "SEASON_PERSIST": "false",
                 "AUTH_REQUIRED": "false", "SESSIONS_DIR": str(ROOT / "logs" / "demo_sessions")}
    seat_env = {**shared, "TEAM_ID": SEAT, "BCP_TAKING": "1", "BCP_MAX_DAILY_LOSS": "150",
                "BCP_VENUE": "demo"}
    for name in ("BCP_FINALE", "BCP_WEEK08_ROUTER", "GAME_WEEK", "SCENARIO_PATH"):
        seat_env.pop(name, None)
        venue_env.pop(name, None)
    quiet = asyncio.subprocess.DEVNULL
    seen: list[str] = []
    venue = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "exchange.server", cwd=ROOT, env=venue_env,
        stdin=asyncio.subprocess.PIPE, stdout=quiet, stderr=quiet)
    tasks, seat = [], None
    try:
        await asyncio.sleep(4)
        tasks.append(asyncio.create_task(make_market()))
        await asyncio.sleep(4)
        print(f"── starting {SEAT} against {URL} ──", flush=True)
        seat = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "team.trader", cwd=ROOT, env=seat_env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        tasks.append(asyncio.create_task(show(seat.stdout, seen)))
        await asyncio.sleep(TRADE_SECONDS)
        print("── injecting a flash crash ──", flush=True)
        venue.stdin.write(b"shock flash_crash\n")
        await venue.stdin.drain()
        await asyncio.sleep(AFTER_SECONDS)
    finally:
        for process in (seat, venue):
            if process is not None and process.returncode is None:
                process.terminate()
                await process.wait()
        for task in tasks:
            task.cancel()

    fired = next((i for i, line in enumerate(seen) if "KILL SWITCH: down" in line), None)
    after = [] if fired is None else [s for s in seen[fired:] if "SEED BUY" in s or "HEARTBEAT" in s]
    print(f"── fills: {sum('Fill:' in s for s in seen)}, kill switch fired: {fired is not None}, "
          f"new trades after it: {len(after)} ──")
    return 0 if fired is not None and not after else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
