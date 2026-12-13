# Release verification

The preparation branch includes the six Phase 5 commits from `origin/develop` through `1e0e5a9`. The rehearsal used the integrated code and a fresh local exchange process.

| Check | Result |
|---|---|
| Full test suite | 534 passed, 2 skipped. Ran `PYTHONPATH=engine:. python -m pytest tests/ -q` in the existing environment. |
| Simulation | `make sim` completed 3,600 ticks with 987 trades. |
| Local demo | Exchange and bot connected, 20 fills, kill switch fired, and 0 new strategy trades after the trigger. |
| Rehearsal portfolio | The exchange recording showed 21 shares in each of 10 equities before the shock at tick 35. At tick 101 the positions were empty and net worth was $156,220.18. |
| Filename history | No tracked `.env` found in fetched Git history. The local `.env` is ignored. |
| Clean offline install | Passed from a clean Git archive of `1e0e5a9`, without `.env`, on Apple Silicon with Python 3.12 and a pre-staged wheelhouse. `make install && make test && make sim` gave 534 passed, 2 network-dependent skips and 987 simulated trades in the network-restricted environment. |

## Reproduce the offline check

Prepare a compatible local wheelhouse before disconnecting. The command below downloads wheels for the platform and Python version in use. Keep the wheelhouse outside the repository.

```sh
python -m pip download --only-binary=:all: -r requirements.txt -d /path/to/wheelhouse
```

In an empty virtual environment in the clean checkout, run:

```sh
export PIP_NO_INDEX=1
export PIP_FIND_LINKS=/path/to/wheelhouse
make install && make test && make sim
```

A fresh offline environment needs compatible wheels. The macOS wheelhouse used for this check does not cover the instructor’s platform if it differs. Repeat the check on the final season tag.

## Record the local demo

From the repo root, with the project environment active, run `PYTHONPATH=engine:. python scripts/demo_local.py`. If the default port is in use, set `DEMO_PORT=8801`. In rehearsal, the $150 guard triggered at a $529.28 marked loss after the injected flash crash. The trader bought one MSFT at $414.82 before the shock, and the guard later sold the full resulting MSFT position. Exact marks and fills can vary between runs. The harness writes the local exchange recording to `logs/demo_sessions/`.

Use the recorder’s leaderboard `positions`, `net_worth` and `realized_pnl` fields as the position and P&L view. With `jq`, the following prints the first, peak-size and last observed position snapshots from the rehearsal recording. Replace the filename with the final recording’s filename.

```sh
jq -s '
  [.[] | select(.msg.type == "leaderboard") | .tick as $tick
   | .msg[] | arrays | .[] | objects
   | select(.team_id == "butter_chicken_pasta_trader_1" and has("positions"))
   | {$tick, positions, net_worth, realized_pnl,
      shares: ([.positions[] | length] | add // 0)}]
  | [first, max_by(.shares), last]
' logs/demo_sessions/session_20261212_181121.jsonl
```

The local rehearsal and its injected shock are demo evidence. The official Session 9 recording is still needed for the December 3 postmortem and automated grading lines.
