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
pytest -m hw       # hardware smoke tests
```

## Layout

```
pxi_hal/
  capabilities/   abstract interfaces (the contract the DUT layer uses)
  backends/       simulated/ (scriptable mocks) and real/ (driver adapters)
  config.py       two-tier config: cards inventory + logical-signal map
  factory.py      per-card backend selection
  testbench.py    manager: start() / stop() / bench["LOGICAL_NAME"]
```

See `docs/ideas/pxi-hal.md` for the design rationale and `tasks/plan.md` for the
implementation plan.
