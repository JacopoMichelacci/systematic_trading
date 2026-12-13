# Release checks

Run on macOS with Python 3.11 on Dec 12, 2026, on the code of release 1.1.0.

| Check | Result |
|---|---|
| `make test` | 567 passed, 1 skipped |
| Coverage of `team/` | 79% (the CI floor is 70%) |
| `make sim` | Completes. Output in [make_sim.txt](../../artifacts/make_sim.txt) |
| Integrated run | Same table as in [HW9.md](../../HW9.md) |
| Local demo | 20 fills, kill switch fired, 0 new trades after it, flat at the end |
| `.env` in the git history | None |

An earlier check by Jacopo, on commit `1e0e5a9`, ran `make install && make test
&& make sim` from a clean archive with the network blocked and a local folder of
wheels: 534 passed, 2 skipped.

## Repeat the offline check

`make install` needs the packages once. Download them while online, for the same
platform and Python version, and keep the folder outside the repo:

```sh
python -m pip download --only-binary=:all: -r requirements.txt -d /path/to/wheelhouse
```

Then, offline, in an empty virtual environment in a clean clone:

```sh
export PIP_NO_INDEX=1
export PIP_FIND_LINKS=/path/to/wheelhouse
make install && make test && make sim
```

## Repeat the demo

```sh
PYTHONPATH=engine:. python scripts/demo_local.py      # DEMO_PORT=8801 if the port is busy
python scripts/demo_positions.py                      # positions and P&L from that run
```

Fills and marks vary a little between runs. The recording of each run is saved
in `logs/demo_sessions/`.
