# Implementation Plan — PXI HAL + TestBench

**Spec:** `docs/ideas/pxi-hal.md`
**Scope (this plan):** the bottom two layers — capability interfaces, simulated
backend (scriptable), real-adapter skeletons with **6509 + 5412 fully
implemented**, two-tier config + factory, manager lifecycle, and pytest fixtures
proving the stack runs **sim-only on a non-NI machine**.
**Out of scope:** DUT API, actual test cases, electrical validation, reporting/GUI.

---

## 1. Target package layout (Option A — single `pxi_hal/`)

```
pxi_hal/
  __init__.py
  capabilities/          # abstract interfaces — the contract the DUT layer uses
    __init__.py
    resource.py          # Resource lifecycle ABC: open() / close() / is_open
    digital_io.py        # DigitalIO        (static set/get)      -> 6509
    digital_pattern.py   # DigitalPattern   (clocked vectors)     -> 6537
    analog_input.py      # AnalogInput                            -> 6323
    analog_output.py     # AnalogOutput                           -> 6323, 6739
    counter.py           # Counter                                -> 6323
    waveform_generator.py# WaveformGenerator (arbitrary)          -> 5412
    serial_bus.py        # SerialBus (UART/RS-232/RS-485)         -> 8431
  backends/
    __init__.py
    simulated/           # pure-Python scriptable mocks per capability
    real/                # lazy-import driver adapters (DAQmx / FGEN / VISA)
  config.py              # two-tier loader + schema validation
  factory.py             # per-card backend selection (simulated | real)
  testbench.py           # manager: start() / stop() / __getitem__(logical_name)
config/
  bench_example.yaml     # cards: inventory + signals: map
tests/
  conftest.py            # fixtures: started sim bench, per-capability handles
  ...
pyproject.toml
```

**Design rule enforced throughout:** code *above* the backend never imports a
driver. Real adapters lazy-import `nidaqmx` / `nifgen` / `pyvisa` *inside* methods,
so the dev machine needs zero NI packages to run the sim stack.

---

## 2. Dependency graph

```
scaffold (pyproject, pkg dirs)
   │
   ├─> resource.py (lifecycle ABC) ──┐
   │                                 │
   ├─> capability interfaces ────────┤
   │                                 ▼
   ├─> config.py ───────────────> factory.py ───> testbench.py ───> conftest/tests
   │        (cards + signals)        (sim|real)      (start/stop)
   │
   └─> simulated backends ───────────┘            real backends ────┘
                                                   (skeletons → 6509,5412 full)
```

Critical-path order: **scaffold → resource ABC → (one capability interface + its
sim backend) → config → factory → manager → test fixture**. That chain is the
walking skeleton; everything else replicates along it.

---

## 3. Vertical slicing strategy

Work is sliced **vertically** — each task drives one complete path through every
layer, not a horizontal "build all interfaces, then all backends." The first slice
(Phase 1) is a *walking skeleton*: a single capability (`DigitalIO`) wired end to
end through scaffold → interface → sim backend → config → factory → manager →
passing test. This exercises every architectural seam **once** before we replicate
across the other five capabilities, so design flaws surface on task 1, not task 20.

---

## 4. Phases, checkpoints, and tasks

> Each task lists **Acceptance Criteria (AC)** and **Verification (V)**.
> `🛑 CHECKPOINT` = stop for human review before proceeding.

### Phase 0 — Scaffold & contracts

**T0.1 — Project scaffold + tooling**
- AC: `pxi_hal/` package with submodule dirs; `pyproject.toml` declaring deps
  (`pyyaml`, `pytest`; NI drivers as an optional `[real]` extra, never required for
  sim); `pytest` discovers an empty suite.
- V: `pip install -e .` succeeds on this non-NI machine; `python -c "import pxi_hal"`
  works; `pytest -q` runs (0 tests) with no import of any NI package.

**T0.2 — Resource lifecycle ABC + backend protocol**
- AC: `capabilities/resource.py` defines `Resource` (abstract `open()`, `close()`,
  `is_open`, context-manager support) generalizing DAQmx tasks, FGEN sessions, and
  VISA resources. `backends/base.py` defines the factory-facing protocol.
- V: unit test instantiates a trivial concrete `Resource`, asserts open/close state
  transitions and that `__enter__/__exit__` close cleanly on exception.

`🛑 CHECKPOINT 0` — confirm layout, naming, and the lifecycle abstraction shape.

---

### Phase 1 — Walking skeleton: `DigitalIO` end-to-end (sim)

**T1.1 — `DigitalIO` interface**
- AC: abstract `DigitalIO(Resource)` with `set_high()`, `set_low()`,
  `set_state(bool)`, `read() -> int`, and direction awareness.
- V: import + abstractness test (cannot instantiate the ABC directly).

**T1.2 — Simulated `DigitalIO` (scriptable + recording)**
- AC: pure-Python impl with `set_next_read(v)`, a queue/default for reads, and a
  recorded write history exposing `assert_was_pulsed()` / `assert_sequence([...])`.
- V: unit test scripts a read and asserts it; pulses a line and asserts the
  recorded sequence; verifies default-read behavior when nothing scripted.

**T1.3 — Two-tier config loader + validation**
- AC: `config.py` parses `cards:` (resource, backend) and `signals:` (card,
  channel, scale, limits, direction); validates that every signal references a
  known card; raises clear errors on unknown card / missing field / bad backend.
- V: unit tests on a valid YAML (loads), and on three malformed YAMLs (each raises
  a specific, message-bearing error).

**T1.4 — Backend factory**
- AC: `factory.py` returns the correct backend instance per card from
  `backend: simulated|real`; unknown backend → clear error; `real` path imports the
  real adapter lazily (no NI import for `simulated`).
- V: unit test builds a sim `DigitalIO` via the factory from config; asserts that
  selecting `simulated` triggers **no** NI import (monkeypatch/import guard check).

**T1.5 — TestBench manager**
- AC: `testbench.py` `TestBench(config_path)` with `start()` (open all resources in
  order), `stop()` (close all safely, reverse order, tolerant of mid-run failure),
  and `__getitem__("LOGICAL_NAME")` returning the capability bound to that signal.
- V: unit test starts a sim bench, accesses `bench["DUT_RESET"]`, drives it, calls
  `stop()`; a test that forces an exception mid-session still closes all resources.

**T1.6 — pytest fixtures + end-to-end sim test**
- AC: `tests/conftest.py` provides a `bench` fixture (started sim bench from
  `bench_example.yaml`, torn down after). One end-to-end test mirrors the spec's
  example: script `STATUS_LED`, pulse `DUT_RESET`, assert sequence + read.
- V: `pytest -q` passes the full path on this non-NI machine with no NI packages
  installed.

`🛑 CHECKPOINT 1` — **walking skeleton works.** Review the end-to-end ergonomics
(`bench["NAME"].method()`, scriptable reads, write assertions) before replicating.

---

### Phase 2 — Remaining capabilities (sim), each a vertical slice

Each task = interface + simulated backend + unit test + example-config entry. Same
pattern as Phase 1, so each is small and independent.

**T2.1 — `WaveformGenerator`** (`generate_sine/arbitrary`, `stop`, configure
freq/amplitude/offset; sim records last waveform config; scriptable readback).
- V: test configures a sine, asserts recorded params; `5412` example signal added.

**T2.2 — `AnalogInput`** (`read()`, `read_many(n)`, scaling + limits hook; sim
scriptable values). V: scripted read returns scaled value; limit metadata exposed.

**T2.3 — `AnalogOutput`** (`write(v)`, `write_many`; **explicitly verify one
interface fits both 6323 and 6739** — no 6739-specific call leaks in).
- V: test drives an output via sim; config maps both a 6323 and a 6739 AO signal to
  the same interface and both work.

**T2.4 — `Counter`** (`count`, `measure_frequency`, `reset`; sim scriptable).
- V: scripted count/frequency asserted.

**T2.5 — `SerialBus`** (`write(bytes)`, `read(n)`, `query()`, configure
baud/parity/mode RS-232|RS-485; sim implements loopback + scriptable responses).
- V: test writes a command and asserts a scripted response via `query()`.

**T2.6 — `DigitalPattern`** (clocked vectors: `write_pattern(samples, clock_hz)`,
`acquire_pattern(n, clock_hz)`; deliberately **separate** from `DigitalIO`).
- V: test streams a vector pattern and asserts recorded samples/clock.

**T2.7 — Complete `config/bench_example.yaml`** covering all six cards and a
representative signal per capability.
- V: `TestBench("bench_example.yaml").start()` brings up all sim capabilities.

`🛑 CHECKPOINT 2` — **all six capabilities usable sim-only.** Review interface
completeness before touching real drivers.

---

### Phase 3 — Real backend (skeletons + 6509 & 5412 full)

**T3.1 — Real adapter skeletons for all six**
- AC: `backends/real/` modules per capability, each lazy-importing its driver and
  raising `NotImplementedError("requires hardware")` until validated; factory wires
  `backend: real` to them.
- V: with NI packages absent, importing `pxi_hal` and running the **sim** suite
  still works (real modules are import-guarded / lazy). A real-config card raises a
  clear "driver not available / not implemented" error, not an `ImportError` at
  package import time.

**T3.2 — Real `DigitalIO` for PXI-6509 (NI-DAQmx) — full**
- AC: DAQmx-backed `set/read` over digital lines; persistent task created at
  `open()`, closed at `close()`; channel string built from config (`port0/line3`).
- V: code-complete and structurally reviewed on this machine (cannot run without the
  card). Marked **HW-PENDING**: a smoke test to run on the PXI machine when 6509
  lands (set line, read back via loopback).

**T3.3 — Real `WaveformGenerator` for PXI-5412 (NI-FGEN) — full**
- AC: FGEN-backed arbitrary/standard waveform output; session opened at `open()`,
  configured, armed/initiated; closed at `close()`; correct arm/trigger sequence
  isolated inside the adapter.
- V: code-complete + structurally reviewed; **HW-PENDING** smoke test for the PXI
  machine (output a sine, verify on scope/AI).

**T3.4 — Mixed-backend integration test + Python 3.14 wheel check**
- AC: a config marking 6509/5412 `real` and the rest `simulated` builds without
  error on the dev machine (real adapters constructed but not opened, or opened only
  under a `--hw` pytest marker). Document the NI-package/Python-3.14 wheel-support
  finding (pin 3.12/3.13 on the real machine if wheels are missing).
- V: `pytest -q` (sim default) green; `pytest -m hw` documented as PXI-machine-only.

`🛑 CHECKPOINT 3` — **deliverable complete.** Hand off: HAL + TestBench run fully
sim-only today; 6509 + 5412 real adapters are code-complete and await on-bench smoke
tests; the other four are skeletoned for a one-line config flip on arrival.

---

## 4a. Version control — OPEN DECISION (deferred)
Local git is in use (commit per checkpoint). GitHub hosting deferred until the
team decides **dedicated repo vs. company monorepo**. When chosen, `git remote add`
+ `git push` sends the full local history up — no rework. Default recommendation:
a dedicated private repo (pxi_hal is reusable infra consumed by multiple DUT suites).

## 5. Risks & mitigations (carried from spec assumptions)
- **Scriptable mocks validate code, not wiring/scaling** → HW-PENDING smoke tests per
  real adapter gate trust in that adapter.
- **Lifecycle must span DAQmx tasks / FGEN sessions / VISA resources** → proven by
  T0.2 + T3.2 (DAQmx) + T3.3 (FGEN); VISA (8431) validated when that card arrives.
- **NI Python wheels on 3.14.5** → T3.4 check; dev machine unaffected (no NI imports).
- **One `AnalogOutput` for 6323 + 6739** → explicitly tested in T2.3.
```
