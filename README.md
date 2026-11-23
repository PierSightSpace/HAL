# pxi_hal

Hardware Abstraction Layer (HAL) + TestBench for a PXI-based hardware test bench.

The HAL exposes hardware-independent **capabilities** (digital I/O, analog
in/out, counters, arbitrary waveform generation, clocked digital patterns, serial
buses) that the DUT layer and test cases consume. Each capability has two
backends:

- **simulated** — pure Python, scriptable; runs anywhere with no NI software.
- **real** — thin adapters over NI-DAQmx / NI-FGEN / NI-VISA; used on the PXI machine.

A per-card config flag (`backend: simulated | real`) selects the backend, so cards
can be brought online one at a time as hardware arrives, mixing real and simulated
in the same session.

## Install (development machine, no NI hardware)

```bash
pip install -e .[dev]
pytest -q          # runs the full simulated stack — no NI packages required
```

## Install (PXI bench machine)

```bash
pip install -e .[dev,real]
pytest -m hw       # hardware smoke tests (edit resource names in tests/hw/ first)
```

Full controller setup (transfer, Python version, NI runtimes, bring-up) is in
[`DEPLOYMENT.md`](DEPLOYMENT.md).

### Python version on the bench machine

NI Python package support (checked 2026-06; see `docs/ni-driver-support.md`):

| Package  | Supports 3.13 | Supports 3.14 |
|----------|:------------:|:-------------:|
| nidaqmx  | yes | yes |
| pyvisa   | yes | yes |
| nifgen (nimi-python 1.4.9) | yes (classified) | not yet classified |

**Recommendation: use Python 3.13 on the PXI machine.** All three packages
support it. `nifgen` declares `requires-python >=3.9` (so it installs on 3.14) but
its latest release classifies only through 3.13, so 3.14 is unverified by NI. The
**dev machine is unaffected** — it runs the simulated stack only and imports no NI
package, so any Python ≥3.11 (here: 3.14.5) is fine.

## Layout

```
pxi_hal/
  capabilities/   abstract interfaces (the contract the DUT layer uses)
  backends/       simulated/ (scriptable mocks) and real/ (driver adapters)
  config.py       two-tier config: cards inventory + logical-signal map
  factory.py      per-card backend selection
  testbench.py    manager: start() / stop() / bench["LOGICAL_NAME"]; drives outputs safe
  bridge/         TCP service exposing a chassis to the HIL API (lease, safe states)
```

Every output signal declares a `safe:` value in config. `TestBench` drives it
there at start-up and stop. The bridge service also drives it there on lease
lapse, disconnect and exit. See [`docs/bridge-protocol.md`](docs/bridge-protocol.md)
and [`DEPLOYMENT.md`](DEPLOYMENT.md#6-bridge-service-hil-api--this-chassis).

See `docs/ideas/pxi-hal.md` for the design rationale and `tasks/plan.md` for the
implementation plan.
