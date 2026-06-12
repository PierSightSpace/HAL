# PXI Hardware Abstraction Layer + TestBench

## Problem Statement
**How might we** structure a PXI HAL + TestBench so the entire test stack is
buildable and fully `pytest`-able on a machine with zero NI hardware, then absorb
six cards arriving one at a time — each via a one-line config flip, with no edits
above the driver adapter?

## Context
- Development happens on a **non-PXI machine** with **no NI runtime installed**.
- Hardware arrives piecemeal. **Currently available: PXI-6509 (DAQmx) and
  PXI-5412 (FGEN)** — not yet on the dev machine.
- The user will build the **DUT API and pytest test cases**; this deliverable is
  the **HAL + TestBench** (the bottom two layers).

## Recommended Direction
A **capability-based HAL** with a **dual backend** (`simulated` | `real`) selected
per-card by a factory, orchestrated by a **manager-owned resource lifecycle**,
driven by a **two-tier YAML config** (hardware inventory + logical-signal map).

Capabilities are defined by *what the DUT needs*, not by which card provides it:

| Capability (abstract interface)          | Real backend | Card(s)   |
|------------------------------------------|--------------|-----------|
| `DigitalIO` (static set/get)             | NI-DAQmx     | PXI-6509  |
| `DigitalPattern` (clocked vectors)       | NI-DAQmx     | PXI-6537  |
| `AnalogInput` / `AnalogOutput` / `Counter` | NI-DAQmx   | PXI-6323  |
| `AnalogOutput` (high channel count)      | NI-DAQmx     | PXI-6739  |
| `WaveformGenerator` (arbitrary)          | NI-FGEN      | PXI-5412  |
| `SerialBus` (UART/RS-232/RS-485)         | NI-VISA      | PXI-8431  |

The **simulated backend** implements every interface in pure Python with
**scriptable reads + write-recording** (`set_next_read`, `assert_was_pulsed`), so
the DUT API and test cases are fully verifiable today. The **real backend**
lazy-imports its driver *inside* the adapter, so the dev machine needs no NI
packages installed at all. The **TestBench manager** opens/configures every
resource at `start()` and tears down safely at `stop()` — even on mid-test crash.

## Decisions Locked
- **Sim fidelity:** scriptable responses + write-recording (not minimal stubs, not
  stateful wiring model).
- **Resource lifecycle:** persistent, manager-owned `open()/close()` generalized
  across DAQmx tasks, FGEN sessions, and VISA resources (not task-per-operation).
- **Config shape:** two-tier — `cards:` inventory (resource + backend) and
  `signals:` map (card + channel + scale + limits + direction).
- **Project layout:** single installable package `pxi_hal/` with distinct
  submodules (capabilities / backends / config / testbench). Not a split
  `hal/` + `testbench/` — no independent external consumer justifies the wall.
- **First real adapters:** PXI-6509 (`DigitalIO`/DAQmx) and PXI-5412
  (`WaveformGenerator`/FGEN) fully implemented; the other four skeletoned.

## Key Assumptions to Validate
- [ ] **Scriptable mocks are enough to trust DUT logic** — they validate *code*,
      not *wiring/scaling*. Test: a thin "smoke suite" exercises each real adapter
      against its live card before the card is trusted.
- [ ] **The generic resource lifecycle cleanly covers DAQmx tasks, FGEN sessions,
      AND VISA resources** — Test: stub all three adapters' `open()/close()` early
      and confirm the manager never special-cases a driver.
- [ ] **NI's Python packages (`nidaqmx`, `nimi-python`/`nifgen`, `pyvisa`) support
      Python 3.14.5** — 3.14 is very new. Test: check wheels before committing the
      version on the real machine; be ready to pin 3.12/3.13. (The sim-only dev
      machine is unaffected — it imports no NI packages.)
- [ ] **One `AnalogOutput` interface fits both 6323 and 6739** despite different
      channel counts — Test: confirm no 6739-specific call leaks into the interface.

## MVP Scope
**In:** capability interfaces; simulated backend for all six (scriptable); real
adapter *skeletons* (lazy-import, raise `NotImplementedError` until validated) with
6509 + 5412 fully implemented; two-tier config loader + factory; manager lifecycle
(`start`/`stop`/`__getitem__` by logical name); pytest fixtures proving the full
stack runs sim-only.
**Out:** the DUT API and actual test cases (user-owned); electrical/physical
validation (needs hardware); GUI/reporting (downstream).

## Not Doing (and Why)
- **Stateful bench-wiring simulation** — scriptable chosen over stateful; modeling
  wiring risks modeling it wrong, and that's what the real bench is for.
- **Task-per-operation lifecycle** — rejected for the manager-owned model; matches
  real NI usage and avoids per-call setup cost.
- **One unified `Digital` interface** — splitting `DigitalIO` (6509) from
  `DigitalPattern` (6537) prevents a leaky abstraction.
- **Forcing FGEN/VISA into a "task" model** — generalized to a resource lifecycle.

## Open Questions (resolved)
- ~~Which 2 cards now?~~ → 6509 + 5412 (sequence these real adapters first).
- ~~Layout?~~ → single `pxi_hal/` package.
