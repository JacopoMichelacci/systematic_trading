"""Run every seat for a live block and keep it connected.

    python -m team.run_block               # every seat on every venue
    python -m team.run_block --house-only  # the house venue only
    python -m team.run_block --finale     # finale signals on the house venue
    python -m team.run_block --venues 8770,8773   # house + these team venues
    python -m team.run_block --no-broker   # trader seats only
    python -m team.run_block --start-at 15:15 --stop-at 16:35
                                           # unattended: wait, run, stop
    Ctrl-C                                 # stops everything cleanly

--start-at / --stop-at are local wall-clock times (HH:MM, today). Launch it
whenever you like and walk away: the machine is kept awake from the moment
the command starts, the seats connect at --start-at and are stopped at
--stop-at, so nothing keeps trading open play overnight.

Every seat, the broker seat included, runs team.trader: the broker does not
quote in graded blocks yet, but it answers flashes like the others (the venue
takes each seat's role from the roster, not from the bot).

Venues: the house venue (the address in .env) plus the four team venues,
which live at wss://feed-<port>.<arena host>. A flash is drawn per venue and
is graded "on that venue", so each seat runs once per venue. Every copy only
answers flashes: liquidity-taking stays off (BCP_TAKING is not set), also on
the venues where it would be cheap.

Each seat on each venue is its own process (the engine reads TEAM_ID and
EXCHANGE_URL at import). The
engine already reconnects by itself when the socket drops; this supervisor
covers what it cannot: a process that dies is started again, and on macOS
the machine is kept awake for as long as the supervisor runs.

Console output of each seat goes to logs/console_<TEAM_ID>.log; the
structured log the write-ups quote stays in logs/<TEAM_ID>.log. A status
line per seat is printed every 30 seconds.

Only ONE machine may run a seat: two processes with the same TEAM_ID fight
over the connection.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import signal
import subprocess
import sys
import time
import tempfile

from team.config import BROKER_IDS, TRADER_IDS

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
RESTART_DELAY_SEC = 2.0
STATUS_EVERY_SEC = 30.0
# The four student-run venues (dashboard venue list, /api/venues).
TEAM_VENUE_PORTS = (8767, 8769, 8770, 8773)


def house_url() -> str:
    """EXCHANGE_URL from the shell, else from .env (as the engine resolves it)."""
    url = os.environ.get("EXCHANGE_URL", "").strip()
    env_file = ROOT / ".env"
    if not url and env_file.exists():
        for line in env_file.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "EXCHANGE_URL":
                url = value.strip().strip('"').strip("'")
    return url


def venue_urls(house: str, ports) -> dict[str, str]:
    """{tag: url} for the team venues: wss://feed.<host> -> wss://feed-<port>.<host>.

    Empty when the house address is not the hosted arena's (local play)."""
    prefix = "wss://feed."
    if not house.startswith(prefix):
        return {}
    return {str(port): f"wss://feed-{port}.{house[len(prefix):]}"
            for port in ports}


class Seat:
    def __init__(self, team_id: str, module: str, venue: str = "",
                 url: str = "") -> None:
        self.team_id = team_id
        self.module = module
        self.venue = venue              # "" = the house venue
        self.url = url
        self.name = f"{team_id}@{venue}" if venue else team_id
        self.proc: subprocess.Popen | None = None
        self.starts = 0
        self.started_at = 0.0
        self.next_start = 0.0
        self.router_dir: str | None = None
        self.finale_mode = ""

    def start(self) -> None:
        env = dict(os.environ)
        env["TEAM_ID"] = self.team_id
        env.pop("BCP_FINALE", None)
        if self.finale_mode:
            env["BCP_FINALE"] = self.finale_mode
            env.pop("BCP_WEEK08_ROUTER", None)
            env["EXCHANGE_URL"] = self.url
        if self.router_dir:
            env["BCP_WEEK08_ROUTER"] = self.router_dir
        env["PYTHONUNBUFFERED"] = "1"
        env.pop("BCP_TAKING", None)         # flash-only on every venue
        if self.venue:
            env["EXCHANGE_URL"] = self.url  # the shell wins over .env
            env["BCP_VENUE"] = self.venue   # names this copy's log file
        else:
            env.pop("BCP_VENUE", None)
        # The trading loop is only the fallback path for a flash (the order
        # normally leaves from the event handler); keep it as fast as the
        # fast-market feed. on_tick is O(1), so this costs nothing.
        env.setdefault("TICK_INTERVAL", "0.2")
        env["PYTHONPATH"] = os.pathsep.join(
            ["engine", ".", env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
        with open(LOGS / f"console_{self.name}.log", "ab") as console:
            self.proc = subprocess.Popen(
                [sys.executable, "-m", self.module], cwd=ROOT, env=env,
                stdout=console, stderr=subprocess.STDOUT,
                start_new_session=True)     # our Ctrl-C must not hit it directly
        self.starts += 1
        self.started_at = time.time()
        print(f"[{time.strftime('%H:%M:%S')}] started {self.name} "
              f"(pid {self.proc.pid}, start #{self.starts})", flush=True)

    def poll(self) -> None:
        """Start the seat, or restart it if the process has died."""
        now = time.time()
        if self.proc is not None and self.proc.poll() is not None:
            print(f"[{time.strftime('%H:%M:%S')}] {self.name} exited with "
                  f"code {self.proc.returncode} after "
                  f"{now - self.started_at:.0f}s — restarting", flush=True)
            self.proc = None
            self.next_start = now + RESTART_DELAY_SEC
        if self.proc is None and now >= self.next_start:
            self.start()

    def stop(self) -> None:
        if self.proc is None or self.proc.poll() is not None:
            return
        try:
            self.proc.send_signal(signal.SIGINT)
        except (ValueError, OSError):       # Windows has no SIGINT to send
            self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def status(self) -> str:
        log = LOGS / f"{self.name}.log"
        connected = "no log yet"
        rejects = 0
        orders = 0
        flashes = 0
        answered = 0
        last = ""
        if log.exists():
            lines = log.read_text(errors="replace").splitlines()
            since = 0
            for i, line in enumerate(lines):
                if "Connected to" in line:
                    since = i
            tail = lines[since:]
            connected = ("connected " + tail[0][:8]) if tail and \
                "Connected to" in tail[0] else "NOT CONNECTED"
            if any("reconnecting" in ln or "Could not reach" in ln
                   for ln in tail[1:]):
                connected = "RECONNECTING"
            rejects = sum("Exchange error" in ln for ln in lines)
            orders = sum((" BUY " in ln or " SELL " in ln)
                         and "team.trader" in ln and "FILL" not in ln
                         for ln in tail)
            flashes = sum("EVENT FLASH" in ln for ln in tail)
            answered = sum("FLASH ORDER" in ln for ln in tail)
            last = lines[-1][:8] if lines else ""
        alive = self.proc is not None and self.proc.poll() is None
        return (f"{self.name:<39} {'up' if alive else 'DOWN':<4} "
                f"{connected:<19} starts={self.starts} orders={orders:<3} "
                f"flashes={answered}/{flashes} rejections={rejects} "
                f"last_log={last}")


def _clock_arg(flag: str) -> float | None:
    """`--flag HH:MM` as an epoch time today, or None if the flag is absent."""
    if flag not in sys.argv:
        return None
    try:
        hour, minute = sys.argv[sys.argv.index(flag) + 1].split(":")
        target = time.localtime()
        return time.mktime((target.tm_year, target.tm_mon, target.tm_mday,
                            int(hour), int(minute), 0, 0, 0, -1))
    except (IndexError, ValueError):
        sys.exit(f"{flag} needs a time like 15:15")


def main() -> None:
    LOGS.mkdir(exist_ok=True)
    start_at = _clock_arg("--start-at")
    stop_at = _clock_arg("--stop-at")
    if stop_at is not None and stop_at <= max(time.time(), start_at or 0):
        sys.exit("--stop-at is not after now / --start-at — nothing to run")
    bots = list(TRADER_IDS)
    if "--no-broker" not in sys.argv:
        bots += list(BROKER_IDS)
    finale = "--finale" in sys.argv
    if finale:
        sys.path.insert(0, str(ROOT / "engine"))
        from shared.exchange_url import SOURCE_DEFAULT, resolve_exchange_url

        house, source = resolve_exchange_url(ROOT / ".env")
        if source == SOURCE_DEFAULT:
            sys.exit("Finale requires EXCHANGE_URL or EXCHANGE_HOST in the shell or registered .env")
        if not os.getenv("ARENA_TOKEN", "").strip():
            sys.exit("Finale requires your team's ARENA_TOKEN in the shell or registered .env")
    else:
        house = house_url()
    ports: tuple = TEAM_VENUE_PORTS
    if finale or "--house-only" in sys.argv:
        ports = ()
    elif "--venues" in sys.argv:
        try:
            ports = tuple(int(p) for p in
                          sys.argv[sys.argv.index("--venues") + 1].split(","))
        except (IndexError, ValueError):
            sys.exit("--venues needs ports like 8770,8773")
    venues = venue_urls(house, ports)
    if ports and not venues:
        print("Not the hosted arena (EXCHANGE_URL is not wss://feed.…): "
              "running the house venue only.", flush=True)
    seats = [Seat(bot, "team.trader") for bot in bots]
    for tag, url in venues.items():
        seats += [Seat(bot, "team.trader", tag, url) for bot in bots]
    print("Venues: house" + "".join(f", {t}" for t in venues), flush=True)

    router = None if finale else tempfile.TemporaryDirectory(prefix="arena-week08-")
    for seat in seats:
        if finale:
            seat.url = house
            seat.finale_mode = "active" if seat.team_id == TRADER_IDS[0] else "standby"
        elif seat.team_id == TRADER_IDS[0]:
            seat.router_dir = router.name
    if finale:
        print(f"Finale trading seat: {TRADER_IDS[0]}. Other seats stay connected.", flush=True)
        print("Pause orders with logs/FINALE.STOP, or press Ctrl-C to stop all seats.", flush=True)

    awake = None
    if sys.platform == "darwin" and shutil.which("caffeinate"):
        # Keep the Mac (and its network) awake while we run.
        awake = subprocess.Popen(
            ["caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())])
        print("caffeinate: keeping this Mac awake while the block runs "
              "(keep the lid open and the charger in)", flush=True)

    stopping = False

    def _stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    fmt = "%H:%M:%S"
    if start_at is not None and start_at > time.time():
        print(f"Waiting until {time.strftime(fmt, time.localtime(start_at))} "
              f"to start {len(seats)} seats — Ctrl-C to cancel.", flush=True)
        while not stopping and time.time() < start_at:
            time.sleep(1.0)
    if stop_at is not None:
        print(f"Will stop every seat at "
              f"{time.strftime(fmt, time.localtime(stop_at))}.", flush=True)
    print(f"Running {len(seats)} seats — Ctrl-C to stop them all.", flush=True)
    next_status = time.time() + 10
    try:
        while not stopping:
            if stop_at is not None and time.time() >= stop_at:
                print(f"[{time.strftime(fmt)}] --stop-at reached", flush=True)
                break
            for seat in seats:
                seat.poll()
            if time.time() >= next_status:
                print(f"--- {time.strftime('%H:%M:%S')}", flush=True)
                for seat in seats:
                    print("  " + seat.status(), flush=True)
                next_status = time.time() + STATUS_EVERY_SEC
            time.sleep(1.0)
    finally:
        print("Stopping all seats…", flush=True)
        for seat in seats:
            seat.stop()
        if awake is not None:
            awake.terminate()
        print("All seats stopped.", flush=True)


if __name__ == "__main__":
    main()
