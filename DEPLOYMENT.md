# Deployment — moving pxi_hal to a PXI chassis controller

This project is developed on a non-NI machine against the simulated backend. To
run against real hardware it must be transferred to a PXI chassis controller and
set up there. The `.venv/` and the NI drivers are **per-machine** — you rebuild
them on the controller, you do not copy them.

This repo is shared by multiple controllers (one per chassis). The code and
tests are identical on every controller; only the active chassis config differs
— see **Step 5** and `config/chassis/README.md`. Clone the same repo on each
controller; do not fork or re-author the HAL per chassis.

## 1. Transfer

**Recommended (git bundle — one file, full history, excludes venv/caches):**

On the dev machine:
```
git bundle create pxi_hal.bundle --all
```
Copy `pxi_hal.bundle` to the controller, then:
```
git clone pxi_hal.bundle pxi_hal
```

**Alternative (no git on the controller) — copy the folder but exclude the
machine-specific items:**
```
robocopy "<source>\HAL" "<dest>\pxi_hal" /E /XD .venv .pytest_cache pxi_hal.egg-info .git
```

Never copy `.venv/` — it is built for the dev machine's Python and has absolute
paths baked in; it will not work on the controller.

## 2. Prerequisites on the controller

- **Python 3.13.** Not 3.14: `nifgen` (NI-FGEN) is not yet classified for 3.14.
  See `docs/ni-driver-support.md`. (nidaqmx and pyvisa do support 3.14, but the
  bench needs all three, so 3.13 is the common version.)
- **NI runtimes** — separate NI installers from ni.com, NOT pip packages. Install
  the ones for the cards present:
  - **NI-DAQmx** → PXI-6509, 6537, 6323, 6739
  - **NI-FGEN** → PXI-5412
  - **NI-VISA** → PXI-8431
- Confirm the cards enumerate in **NI MAX**, and note each card's **resource name**
  (e.g. `PXI1Slot2`) — you'll need these for config and the hardware tests.

## 3. Install

```
cd pxi_hal
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev,real]
```
`[real]` pulls the NI Python packages (nidaqmx, nifgen, pyvisa); `[dev]` pulls
pytest. (The NI *runtimes* from step 2 are still required — the pip packages are
thin wrappers over them.)

## 4. Verify the transfer (no hardware needed)

```
pytest
```
All simulated tests should pass (196 at time of writing, including the bridge
service tests over localhost TCP; the `hw` tests skip automatically when run
without the cards/driver). A green run here proves the code
and install are intact **before** you touch hardware.

## 5. Bring up real hardware

This step is **config-only — never edit code or tests** to bring up a chassis;
everything machine-specific lives in one YAML file per chassis under
`config/chassis/` (full convention in `config/chassis/README.md`).

1. Create (or edit) `config/chassis/<name>.yaml` for this chassis — copy
   `config/bench_example.yaml` if it's new. Set the cards you have to
   `backend: real` and give each the NI MAX `resource` name. Every output
   signal needs a `safe:` value (e.g. `safe: 0.0`, `safe: low`); a config with an
   output lacking one is rejected at load. Cards not yet
   present stay `backend: simulated` — you can run a mixed bench. For
   AnalogInput, also set `terminal_config` to match your wiring (`rse` for
   single-ended, `differential` for differential) and the input voltage range.
2. Point this controller at that file, once, e.g. in its shell/PowerShell profile:
   ```powershell
   $env:PXI_HAL_BENCH_CONFIG = "config/chassis/<name>.yaml"
   ```
3. Run the hardware gate:
   ```
   pytest -m hw
   ```
   `tests/hw/test_hardware_smoke.py` reads resource names from
   `PXI_HAL_BENCH_CONFIG` — it's identical on every controller. A test for a
   card this chassis doesn't have (absent, or still `backend: simulated`) skips
   with a reason instead of failing. These exercise the fully-implemented real
   adapters against the live cards. **Until a card's `hw` smoke test passes,
   treat its real adapter as unverified.**

## Status of real adapters

| Capability | Card | Real adapter |
|------------|------|--------------|
| DigitalIO | PXI-6509 | implemented (HW-PENDING) |
| DigitalIO (static held lines) | PXIe-6537 | same adapter, configured on `desktop-13aeuh7` (HW-PENDING; no hw test yet) |
| WaveformGenerator | PXI-5412 | implemented (HW-PENDING) |
| AnalogInput | PXI-6323 | implemented (HW-PENDING) |
| AnalogOutput | PXI-6323 / 6739 | implemented (HW-PENDING; no 6739 hw test yet) |
| DigitalPattern | PXI-6537 | implemented (HW-PENDING) |
| Counter | PXI-6323 | skeleton (raises until implemented) |
| SerialBus | PXI-8431 | skeleton |

"HW-PENDING" = code-complete, never executed on hardware; the `pytest -m hw`
smoke test is the gate that verifies it. Skeletons construct (so a mixed bench
builds) but raise `NotImplementedError` on open until implemented against the card.

## Troubleshooting

- `ModuleNotFoundError: nidaqmx/nifgen/pyvisa` on `open()` → the `[real]` extra or
  the NI runtime isn't installed. Sim tests still work without it by design.
- `NotImplementedError: real <X> adapter is not implemented yet` → that capability
  is still a skeleton (see table); implement it or keep that card simulated.
- A real signal fails to bring up at `start()` → the error names the offending
  logical signal (capability + channel). Check the resource name and wiring.
- AnalogInput reads look wrong/clipped → check `terminal_config` matches wiring and
  `input_min`/`input_max` cover your signal (default is the 6323's full ±10 V).
- `ConfigError: PXI_HAL_BENCH_CONFIG is not set` → this controller hasn't been
  pointed at its chassis config yet; see Step 5.2.
- A `pytest -m hw` test skips with "is not backend:real in the active chassis
  config" → that card is either not in `config/chassis/<name>.yaml` yet, or
  still `backend: simulated` there — not a code problem.

## 6. Bridge service (HIL API → this chassis)

The bridge exposes this chassis's signals to the HIL API client on the laptop
over TCP. Protocol: [`docs/bridge-protocol.md`](docs/bridge-protocol.md). What
the pins do when software can't help (kill, power loss):
[`docs/card-behaviour.md`](docs/card-behaviour.md). Nothing here connects to the
OBC.

### Network

A dedicated private link (direct cable or isolated switch) between laptop and
controller, static addresses. Suggested:

| Host | Address |
|------|---------|
| PXI controller (bridge binds here) | `192.168.50.2/24` |
| Laptop (only allowed peer) | `192.168.50.1/24` |

Set the controller's address on the link's NIC (Settings → Network → the
adapter → IP assignment: Manual), no gateway. Do not bind the bridge to
`0.0.0.0`.

### Windows Firewall

Allow inbound TCP on the bridge port **only** from the laptop's address, and
only on the private link (run in an elevated PowerShell):

```powershell
New-NetFirewallRule -DisplayName "pxi_hal bridge (HIL laptop)" `
  -Direction Inbound -Protocol TCP -LocalPort 50100 `
  -LocalAddress 192.168.50.2 -RemoteAddress 192.168.50.1 `
  -Action Allow -Profile Any
```

The bridge also enforces its own `--allow` list, so either layer alone refuses
other peers. To remove the rule: `Remove-NetFirewallRule -DisplayName "pxi_hal bridge (HIL laptop)"`.

### Run

```powershell
.venv\Scripts\activate
python -m pxi_hal.bridge --config config/chassis/desktop-13aeuh7.yaml `
  --bind 192.168.50.2 --port 50100 --allow 192.168.50.1 `
  --lease-default 0.5 --lease-max 5.0
```

(`--config` defaults to `$env:PXI_HAL_BENCH_CONFIG`. `pxi-hal-bridge` is the
same command once installed with `pip install -e .`.)

- Start-up opens every configured signal and drives each output to its `safe`
  value before listening.
- Stop with **Ctrl+C** (or Ctrl+Break). Every output is driven safe, then the
  cards are released. Closing the console window also takes this path.
- The event log (the controller half of a run's evidence) goes to
  `logs/bridge-events-<UTC>.jsonl` (`--event-log` to override; `logs/` is
  git-ignored).
- `--simulate` forces every card simulated: no hardware is touched. Use it to
  try the service or the laptop client without the bench.

### Check it

From the laptop (or locally with `--bind 127.0.0.1`):

```powershell
python -m pxi_hal.bridge.latency --host 192.168.50.2 --port 50100 --signal AO_00 --values 0 1 -n 1000
```

This prints round-trip, controller-side and driver-write timing (median / p99 / max).

### Verified vs not (2026-11-23)

| Item | State |
|------|-------|
| Protocol, lease, disconnect, limits, busy, exit, event log | Verified by tests over localhost TCP, **simulated backend** |
| Service overhead on this controller | Measured, simulated backend (`docs/card-behaviour.md`) |
| 6739 / 6537 driven through the bridge | **Not run.** Needs Python 3.13 + `nidaqmx` here, then `pytest -m hw` |
| Pin behaviour after close / kill / power cycle; watchdog | **Not measured** (`docs/card-behaviour.md`) |
| Over the private link from the laptop | **Not run** |
