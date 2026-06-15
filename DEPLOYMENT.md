# Deployment — moving pxi_hal to the PXI chassis controller

This project is developed on a non-NI machine against the simulated backend. To
run against real hardware it must be transferred to the PXI chassis controller and
set up there. The `.venv/` and the NI drivers are **per-machine** — you rebuild
them on the controller, you do not copy them.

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
All simulated tests should pass (121 at time of writing; 3 `hw` tests skip
automatically when run without the cards/driver). A green run here proves the code
and install are intact **before** you touch hardware.

## 5. Bring up real hardware

1. In your bench config, set the cards you have to `backend: real` and give each
   the NI MAX `resource` name. Cards not yet present stay `backend: simulated` —
   you can run a mixed bench.
2. Edit `tests/hw/test_hardware_smoke.py`:
   - set the `*_RESOURCE` constants to your NI MAX resource names;
   - for AnalogInput, set `terminal_config` to match your wiring (`rse` for
     single-ended, `differential` for differential) and the input voltage range.
3. Run the hardware gate:
   ```
   pytest -m hw
   ```
   These exercise the fully-implemented real adapters against the live cards.
   **Until a card's `hw` smoke test passes, treat its real adapter as unverified.**

## Status of real adapters

| Capability | Card | Real adapter |
|------------|------|--------------|
| DigitalIO | PXI-6509 | implemented (HW-PENDING) |
| WaveformGenerator | PXI-5412 | implemented (HW-PENDING) |
| AnalogInput | PXI-6323 | implemented (HW-PENDING) |
| AnalogOutput | PXI-6323 / 6739 | skeleton (raises until implemented) |
| Counter | PXI-6323 | skeleton |
| SerialBus | PXI-8431 | skeleton |
| DigitalPattern | PXI-6537 | skeleton |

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
