# Card behaviour: measured, not assumed

Safety-relevant behaviour of each output card **as measured on this hardware**:
what a pin does after a normal close, after a killed process and after a chassis
power cycle, plus how long one write takes. Driver documentation is a starting
point, never evidence. The bridge safety design (`docs/bridge-protocol.md`,
*Faults*) cites this table for the cases software can't cover.

> **Status 2026-11-23: nothing here has been measured yet.** Every row is
> UNMEASURED. Until a row has a value, a date and a method, assume the worst:
> after close, kill or power cycle, a pin may hold its last value.

## Behaviour table

Chassis `desktop-13aeuh7` (cards `PXI2Slot2_2` = PXIe-6739, `PXI2Slot4` = PXIe-6537 (was `PXI2Slot9` until 2026-12-01), `PXI2Slot2_3` = PXI-6509).

| Card | Behaviour | Result | How measured | Date |
|------|-----------|--------|--------------|------|
| PXIe-6739 | ao0 after a normal close (bench.stop() after writing 2.5 V, safe 0 V) | UNMEASURED | | |
| PXIe-6739 | ao0 after a write, then a normal close **without** safe-drive (raw task close) | UNMEASURED | | |
| PXIe-6739 | ao0 after the process is killed while at 2.5 V (`taskkill /F`) | UNMEASURED | | |
| PXIe-6739 | ao0 at power-up / after a chassis power cycle | UNMEASURED | | |
| PXIe-6739 | single on-demand write time (median / p99 / max, n ≥ 1000) | UNMEASURED | | |
| PXIe-6739 | hardware watchdog / programmable power-up or expiry states | UNKNOWN (see below) | | |
| PXIe-6537 | port0/line0 after a normal close (held high, safe low) | UNMEASURED | | |
| PXIe-6537 | port0/line0 after a raw task close (no safe-drive): holds or tri-states? | UNMEASURED | | |
| PXIe-6537 | port0/line0 after the process is killed while high | UNMEASURED | | |
| PXIe-6537 | port0/line0 at power-up / after a chassis power cycle | UNMEASURED | | |
| PXIe-6537 | port lines after a finite `DigitalPattern` ends (hold last word or tri-state) | UNMEASURED | | |
| PXIe-6537 | held level stays put for ≥ 10 min with the task open | UNMEASURED | | |
| PXIe-6537 | single static-line write time (median / p99 / max, n ≥ 1000) | UNMEASURED | | |
| PXIe-6537 | hardware watchdog / programmable power-up states | UNKNOWN (see below) | | |

## Bridge per-request timing

| Date | Backend | Python | Path | Round trip (median / p99 / max) | Controller `t_done−t_rx` | Driver write `t_signal−t_rx` |
|------|---------|--------|------|------------------------------|---------------------------|------------------------------|
| 2026-11-23 | **simulated** (`--simulate`), AO_00 | 3.12.10 (scratch venv) | localhost on the controller | 119.5 / 183.2 / 375.4 µs | 17.6 / 31.6 / 54.5 µs | 10.8 / 20.1 / 46.7 µs |
| 2026-11-23 | **simulated** (`--simulate`), DIO_OUT_00 | 3.12.10 (scratch venv) | localhost on the controller | 117.0 / 175.8 / 365.8 µs | 16.8 / 28.0 / 61.9 µs | 10.3 / 18.0 / 46.0 µs |
| | real 6739 / 6537 | 3.13 | localhost, then laptop over the private link | TODO | TODO | TODO |

The simulated rows measure only the service overhead (JSON, asyncio, TCP on
loopback), with n = 2000 each. Real driver write times add to the controller
column.

## How to measure (procedure for whoever runs it)

Rules: wire outputs only to a meter, a scope or an input on the same card.
Never wire an output to another output. Nothing connects to the OBC.

1. **After normal close.** Start the bridge (or a `TestBench`), arm, `set`
   AO_00 = 2.5 V and DIO_OUT_00 = 1, then stop the service with Ctrl+C. Read the
   pin with a meter. Expect the safe value. This proves the safe-drive, not the card.
2. **After raw close.** In Python, open a bare `nidaqmx.Task`, write 2.5 V / high,
   `task.close()` with no safe-drive. Read the pin. This is the card's own
   behaviour after close.
3. **After kill.** Start the bridge, arm, set 2.5 V / high, then
   `taskkill /F /IM python.exe` (or end it in Task Manager). Read the pin. This
   is the case software can't cover.
4. **Power cycle.** Power the chassis off and on with the meter attached. Note
   the pin from power-on until the first `TestBench.start()` drives it safe.
5. **Write timing.** Time ≥ 1000 single writes on the card (e.g.
   `python -m pxi_hal.bridge.latency --selftest config/chassis/desktop-13aeuh7.yaml --signal AO_00 --values 0 1 -n 1000`;
   the "driver write" line). Record median, p99 and max.
6. Fill in the row: result, how measured (instrument, wiring), date.

## Hardware watchdog / power-up states: leads to check

Software alone can't make a pin safe if the service hangs or is killed (row
"after kill"). NI-DAQmx has two mechanisms that could. **Whether the 6739 and
6537 support either is not yet established on this hardware.**

- **Watchdog timer tasks** (`nidaqmx.system.WatchdogTask`,
  `DAQmxCreateWatchdogTimerTaskEx`): if software stops resetting the watchdog
  within the timeout, the device drives configured *expiration states* on its
  lines. Check whether creating one on `PXI2Slot2_2` / `PXI2Slot4` succeeds, which
  channel types it accepts (digital lines only, or AO too), and measure the
  expiry with a scope.
- **Power-up states** (`DAQmxSetAnalogPowerUpStatesWithOutputType`,
  `DAQmxSetDigitalPowerUpStates`; also the device's *Power-Up States* page in NI
  MAX, if it has one): the value a pin takes at power-on before any software runs.
  Check support on each card, set it to the safe value, and confirm with a power cycle.

If either works, wire it into the bridge: reset the watchdog from the
service's lease watchdog loop, and set expiry and power-up states equal to each
signal's configured `safe` value.
