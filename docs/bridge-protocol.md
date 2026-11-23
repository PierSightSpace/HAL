# Bridge protocol (version 1)

The contract between the `pxi_hal` bridge service (this repo, on the PXI
controller) and the HIL API client (`hil` repo, on the laptop). Implemented in
`pxi_hal/bridge/`. Any incompatible change bumps `PROTOCOL_VERSION`
(`pxi_hal/bridge/protocol.py`) and must be told to the `hil` client owners.
Adding a reply field is not an incompatible change.

This is the protocol from the HAL–HIL bridge brief (section 4), unchanged. The
only additions are extra reply fields, listed under [Additions](#additions-to-the-brief-no-version-bump).

## Transport

- TCP. The laptop always connects.
- The service binds one address (`--bind`, e.g. the private link
  `192.168.50.2`) and port (`--port`, default `50100`) and accepts only peers
  in `--allow` (addresses or CIDR; default `127.0.0.1`). Other peers are
  closed at once and logged as `reject`.
- One request = one UTF-8 JSON object on one line (`\n`). One reply = one JSON
  object on one line, in request order. Lines over 64 KiB get `bad_request` and
  the connection is closed. `NaN`/`Infinity` are rejected.
- No authentication beyond the private link and the allowlist (a known limit).

## Requests

Every request has `"op"` and a client-chosen `"id"` (any JSON value), echoed in
the reply.

| op | Fields | Effect and reply |
|----|--------|------------------|
| `hello` | | `{protocol, chassis, service_version, lease_default_s, lease_max_s, signals, timing}`. `signals` is `{NAME: {capability, direction, units, limits, safe, card, channel}}` for exactly what this chassis config exposes. |
| `arm` | `lease_s` (optional, `0 < lease_s <= lease_max_s`), `tag` (optional string, up to 256 chars) | Takes control. Only one armed session at a time, including for the same connection. Re-drives every output safe first. Returns `{session, lease_s}`. Outputs stay safe until set. |
| `renew` | `session` | Restarts the lease. Returns `{lease_expires_in_s}`. |
| `set` | `session`, `values: {NAME: value, ...}` | Writes one or more outputs in the given order. **All values are checked before any is written**; a rejected request writes nothing. Returns `{results: {NAME: {value, t_signal_ns}}, lease_expires_in_s}`. |
| `get` | `names: [...]` (optional; default all) | `{values: {NAME: {value, source, t_ns?}}}`. `source` is `"measured"` for inputs (read from hardware now, with `t_ns`) or `"commanded"` for outputs (the last value written or the safe value). Needs no session. |
| `status` | | `{armed, tag, owned_by_you, lease_s, lease_remaining_s, last_lapse, signals, counters}`. `last_lapse` is `{cause, session, tag, t_ns, safe_failures}` or null. Input values in `signals` are the last measured value, not a fresh read. |
| `disarm` | `session` | Drives every output safe and ends the session. |

### Signal types

| capability | direction | units | values accepted by `set` | `safe` |
|------------|-----------|-------|--------------------------|--------|
| `AnalogOutput` | output | `V` | a JSON number (not a boolean), finite, within `limits` | number |
| `DigitalIO` | output or input | `logic` | `true`/`false` or `0`/`1` | `0`/`1` (outputs) |
| `AnalogInput` | input | `V`, or `scaled` if the config applies a scale | n/a | null |

Other capabilities in a chassis config (`WaveformGenerator`, `DigitalPattern`,
`Counter`, `SerialBus`) are not exposed. The service still drives them to their
safe state.

## Replies

Success: `{"id", "ok": true, ...}`. Failure:
`{"id", "ok": false, "error": "<reason>", "detail": "...", ...}`.

| error | When |
|-------|------|
| `bad_request` | Invalid JSON or UTF-8, a non-object request, unknown/missing `op`, a missing or wrongly typed field, a wrong value type for a signal, an over-long line |
| `not_armed` | A session op while no session is armed (and the id is not a recently lapsed one), or the service is shutting down |
| `wrong_session` | The `session` doesn't match the armed one, **or** it is sent from a connection other than the one that armed it |
| `busy` | `arm` while a session is armed |
| `unknown_signal` | A name not exposed by this chassis |
| `not_output` | `set` on an input |
| `limit` | A value outside the signal's `limits` |
| `hardware` | A driver call failed (see [Faults](#faults)) |
| `lease_expired` | A session op using a session that lapsed (lease, disconnect, hardware, exit) |

Set-related failures add `"signal": NAME`. A `hardware` failure during `set`
adds `"results"` for the signals already written before the fault.

## Timing

Every reply carries `t_rx_ns` (request line fully received) and `t_done_ns`
(reply ready, after the last driver call returned). Each written signal carries
`t_signal_ns` (its driver call returned). All three come from one monotonic
clock on the controller, `time.perf_counter_ns()`, which is QueryPerformanceCounter
on Windows. The laptop never compares these with its own clock. It uses them for
the controller-side breakdown and its own round trip for the total.

`t_signal_ns` is a **commanded** time, the moment the driver returned. It is not a
hardware timestamp of the pin edge. `hello.timing.t_signal` says `"commanded"`
until edge timing on a card's own clock exists (brief item 7).

## Lease

- `arm` starts the lease (default 0.5 s; the client renews about every 0.1 s).
  Each `renew` or `set` from the armed session restarts it, including a `set`
  that is then rejected for its values.
- If the lease runs out, or the arming connection drops, the service at once
  drives **every output safe**, ends the session, records `last_lapse` and logs
  a `lapse` event. After that, `set`/`renew`/`disarm` with that session id get
  `lease_expired`; any other id gets `not_armed` or `wrong_session`.
- Output never resumes on reconnect. A fresh `arm` is required.
- Every request is checked against the lease when it arrives, so a `set` that
  arrives after the deadline is refused even if the watchdog hasn't fired yet.
  The watchdog itself wakes at the deadline (on Windows, timers have about
  15.6 ms granularity).

## Faults

| Event | Action | `last_lapse.cause` |
|-------|--------|--------------------|
| Lease runs out | All outputs safe; session ended | `lease_expired` |
| Arming connection closes or resets | All outputs safe; session ended | `disconnect` |
| A driver write fails during `set` | Reply `hardware`; all outputs safe; session ended | `hardware` |
| `disarm` | All outputs safe; session ended | (not a lapse) |
| Service exits (Ctrl+C, Ctrl+Break, SIGTERM, error) | All outputs safe; session ended; then cards released | `exit` |
| Process killed or hung, power loss | **Not covered by software.** See `docs/card-behaviour.md` | n/a |

If an output fails to go safe, the failure is reported and logged (`safe`
event `failures`, `error` events), and that output's commanded value becomes
`null` (unknown). `arm` refuses (`hardware`) while outputs cannot be driven safe.

## Event log

Each state change appends one JSON line to the event log (`--event-log`,
default `logs/bridge-events-<UTC>.jsonl`). Every line has `event`, `t_ns` (same
clock as the replies) and `wall` (UTC ISO time, for people).

| event | Extra fields |
|-------|--------------|
| `start` | `chassis, protocol, service_version, lease_default_s, lease_max_s, signals` |
| `listen` | `host, port, allowed` |
| `connect` / `disconnect` | `conn` (`ip:port#n`), `peer` |
| `reject` | `peer` |
| `arm` | `session, tag, conn, lease_s` |
| `set` | `session, values, t_signal_ns` |
| `lapse` | `cause, session, tag, conn` |
| `safe` | `reason` (`start`, `arm`, `disarm`, or a lapse cause), `failures` |
| `disarm` | `session, tag` |
| `error` | `where, signal?, detail` |
| `exit` | `cause, counters` |

`renew`, `get`, `status` and `hello` are not logged; they change no state.

## Additions to the brief (no version bump)

- `hello.lease_max_s` and `hello.timing` (`{clock: "perf_counter_ns", t_signal: "commanded"}`).
- `set` reply `lease_expires_in_s`; failure replies may carry `signal`,
  `results` and `failures`.
- `status.owned_by_you` and `status.lease_s`. `status` reports the session `tag`
  but never the session id, so another connection can't learn it.
- Clarification: session ops must come from the connection that armed.

## Example

```text
> {"op":"hello","id":1}
< {"id":1,"ok":true,"protocol":1,"chassis":"desktop-13aeuh7",...,"t_rx_ns":...,"t_done_ns":...}
> {"op":"arm","id":2,"lease_s":0.5,"tag":"run-2026-11-23-a"}
< {"id":2,"ok":true,"session":"9f2c...","lease_s":0.5,...}
> {"op":"set","id":3,"session":"9f2c...","values":{"DIO_OUT_00":1,"AO_00":2.5}}
< {"id":3,"ok":true,"results":{"DIO_OUT_00":{"value":1,"t_signal_ns":...},"AO_00":{"value":2.5,"t_signal_ns":...}},...}
> {"op":"set","id":4,"session":"9f2c...","values":{"AO_00":7.0}}
< {"id":4,"ok":false,"error":"limit","detail":"signal 'AO_00': 7.0 outside limits [0.0, 5.0]","signal":"AO_00",...}
```

## Reference client and timing tool

- `pxi_hal/bridge/client.py`: a minimal blocking client.
- `python -m pxi_hal.bridge.latency --port 50100 --signal AO_00 --values 0 1 -n 1000`
  prints the round-trip, controller and driver-write median, p99 and maximum.
  `--selftest <config> --simulate` runs it in-process with no hardware.
