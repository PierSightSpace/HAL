# Plan — HAL ↔ HIL bridge (PXI drives real signals for the HIL API)

**Source:** `2026-11-20-hal-hil-bridge-brief.md` (HIL-side brief, kept untracked at the repo root).
**Started:** 2026-11-23, on controller `DESKTOP-13AEUH7`.
**Decisions taken with the user (2026-11-23):**
- This controller is a **separate chassis** from controller-1, so it gets a new file, `config/chassis/desktop-13aeuh7.yaml`.
- Python: the user installs **3.13** on the controller. Until then only a scratch 3.12 venv was used, to run simulated tests.
- **Software only this round.** No meter, scope, kill or power-cycle measurements. Items 3, 4 (hardware part), 6 and 7 stay documented TODOs.
- Signals: **generic placeholders** (`AO_00..03`, `DIO_OUT_00..03`, `DIO_IN_00..01`), renamed after the Electrical/FSW pin sign-off.

## Design choices (mine; reviewable)

| Topic | Choice | Why |
|-------|--------|-----|
| Missing safe value | `ConfigError` at load for every `AnalogOutput` and output `DigitalIO` | No universally safe default exists (e.g. an active-low reset). The brief allows "refuse". |
| Safe per capability | DIO = configured level; AO = configured value, which must be within limits; FGEN = stopped and disabled; DigitalPattern = idle (no-op, documented); inputs/buses = no-op | `Resource.drive_safe()`, overridden per capability |
| TestBench | Safe right after each open; at stop, all safe first, then all close; failures logged, not fatal | Brief item 2 |
| Sim observability | `writes` = caller writes only; `history` also has `("safe", v)`; `level`/`value` = current output | Keeps DUT tests' write sequences unchanged |
| Held 6537 levels | Static `DigitalIO` lines; the task stays open for the bench's lifetime. No `DigitalPattern` on this chassis | Brief item 4. A pattern task on the same lines would conflict. |
| Bridge structure | `protocol` (pure) / `core` (state machine, no sockets) / `server` (asyncio) / `cli` | Whole behaviour testable without hardware |
| Concurrency | One event-loop thread does all I/O, driver calls and the lease watchdog | Serializes hardware. A hung driver delays the watchdog, so a card watchdog is needed for that. |
| Session ownership | Session ops must come from the arming connection | Disconnect then means lapse, with no session hijack across connections |
| Hardware error in `set` | Reply `hardware`, drive all safe, end session | When safety and speed conflict, safety wins |
| Exposed capabilities | AO, DIO, AI only (scalar). Others still go safe | Protocol is scalar `set`/`get` |
| Protocol | v1, unchanged; additive fields only (`timing`, `lease_max_s`, `owned_by_you`, …) | Section 4 is a contract |

## Status per brief item

| # | Item | State |
|---|------|-------|
| 1 | Inventory + chassis config | **Done.** 6739 = `PXI2Slot2_2`, 6537 = `PXI2Slot9` (DAQmx C API, 26.8). Cross-check in NI MAX. |
| 2 | Safe values in the HAL | **Done** (`tests/test_safe_values.py`) |
| 3 | Card behaviour measured | **TODO.** Table and procedure in `docs/card-behaviour.md`, all UNMEASURED; watchdog / power-up leads listed |
| 4 | Held levels on the 6537 | Software **done** (config-only); hardware proof **TODO** |
| 5 | Bridge service | **Done** (`tests/test_bridge.py`, 36 tests over localhost TCP). Per-request timing measured on this controller, simulated backend |
| 6 | `pytest -m hw` for 6739 output and held 6537 line | **TODO** (needs 3.13 + nidaqmx + meter) |
| 7 | Edge timing on a card clock | **TODO.** Service reports `t_signal: "commanded"` |
| 8 | Docs | **Done:** `docs/bridge-protocol.md`, `docs/card-behaviour.md`, `DEPLOYMENT.md` §6 |

## Next steps (in order)

1. Install Python 3.13; `python -m venv .venv`; `pip install -e .[dev,real]`; `pytest` (expect all to pass).
2. Cross-check the chassis file against NI MAX.
3. Write `pytest -m hw` tests: 6739 ao0 write (meter on the breakout); 6537 held line + safe on stop (meter); loopback port0→port1 on the 6537 once the breakout is wired.
4. Fill in `docs/card-behaviour.md` (close / kill / power cycle / write timing); try the DAQmx watchdog and power-up states on both cards. If they work, set expiry and power-up states to each signal's `safe` value and reset the watchdog from the service.
5. Bridge on the real cards: localhost latency, then from the laptop over the private link (firewall rule in `DEPLOYMENT.md`).
6. Edge timing (item 7) once a loopback-wired, hardware-clocked input is available.
