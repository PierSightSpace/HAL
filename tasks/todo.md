# TODO — PXI HAL + TestBench

Full detail, acceptance criteria, and verification steps live in `tasks/plan.md`.
`🛑` = checkpoint: stop for human review before continuing.

## Phase 0 — Scaffold & contracts
- [x] **T0.1** Project scaffold + tooling (`pyproject.toml`, package dirs, NI as optional `[real]` extra)
- [x] **T0.2** `Resource` lifecycle ABC (open/close/context mgr) + backend protocol
- [ ] 🛑 **CHECKPOINT 0** — review layout, naming, lifecycle abstraction  *(awaiting review)*

## Phase 1 — Walking skeleton: DigitalIO end-to-end (sim)
- [x] **T1.1** `DigitalIO` interface
- [x] **T1.2** Simulated `DigitalIO` (scriptable reads + write recording / assert_sequence)
- [x] **T1.3** Two-tier config loader + validation (cards + signals)
- [x] **T1.4** Backend factory (simulated|real, lazy real import)
- [x] **T1.5** TestBench manager (start/stop/`__getitem__`, safe teardown)
- [x] **T1.6** pytest `conftest` fixtures + end-to-end sim test
- [ ] 🛑 **CHECKPOINT 1** — walking skeleton works; review ergonomics  *(awaiting review; 41 tests pass sim-only)*

## Phase 2 — Remaining capabilities (sim), each a vertical slice
- [x] **T2.1** `WaveformGenerator` (interface + sim + test)
- [x] **T2.2** `AnalogInput` (interface + sim + test)
- [x] **T2.3** `AnalogOutput` (+ verify one interface fits 6323 **and** 6739)
- [x] **T2.4** `Counter` (interface + sim + test)
- [x] **T2.5** `SerialBus` (UART/RS-232/RS-485, sim loopback + test)
- [x] **T2.6** `DigitalPattern` (clocked vectors — separate from DigitalIO)
- [x] **T2.7** Complete `config/bench_example.yaml` (all 6 cards)
- [ ] 🛑 **CHECKPOINT 2** — all six capabilities usable sim-only  *(awaiting review; 70 tests pass sim-only)*

## Phase 3 — Real backend (skeletons + 6509 & 5412 full)
- [x] **T3.1** Real adapter skeletons for all 6 (lazy import, NotImplementedError)
- [x] **T3.2** Real `DigitalIO` for PXI-6509 (NI-DAQmx) — full *(HW-PENDING: tests/hw/)*
- [x] **T3.3** Real `WaveformGenerator` for PXI-5412 (NI-FGEN) — full *(HW-PENDING: tests/hw/)*
- [x] **T3.4** Mixed-backend integration test + Python wheel check (docs/ni-driver-support.md)
- [ ] 🛑 **CHECKPOINT 3** — deliverable complete; hand off  *(awaiting review; 97 pass, 2 hw skipped)*

## Bridge — HAL ↔ HIL (brief 2026-11-20; plan in `tasks/plan-bridge.md`)
- [x] **B1** Chassis inventory → `config/chassis/desktop-13aeuh7.yaml` (6739 `PXI2Slot2_2`, 6537 `PXI2Slot9`)
- [x] **B2** Safe values: mandatory `safe:` for outputs; TestBench safe at start/stop; `drive_all_safe()`
- [ ] **B3** Card behaviour measured (close / kill / power cycle / write timing / watchdog) → `docs/card-behaviour.md`  *(not started: software-only round)*
- [x] **B4a** Held 6537 levels via static `DigitalIO` (config-only)
- [ ] **B4b** Show on the card that the level holds and goes safe  *(needs meter)*
- [x] **B5** Bridge service + localhost TCP tests + simulated per-request timing
- [ ] **B6** `pytest -m hw` for 6739 AO and held 6537 line  *(needs Python 3.13 + nidaqmx + meter)*
- [ ] **B7** Edge timing on a card clock  *(needs a loopback-wired, hardware-clocked input)*
- [x] **B8** Docs: `docs/bridge-protocol.md`, `docs/card-behaviour.md`, `DEPLOYMENT.md` §6
- [ ] 🛑 **CHECKPOINT B** — user review of safe-value rule, protocol additions, chassis file
