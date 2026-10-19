# Per-chassis configs

One file per physical PXI chassis/controller, all living in this one repo. The
**code never changes per machine** — only the resource names (NI MAX slot names)
differ between these files, and each controller just points itself at its own.

## Adding a new chassis

1. Copy `config/bench_example.yaml` (all six cards, all `backend: simulated`) to
   `config/chassis/<name>.yaml`. Pick `<name>` for the chassis itself (e.g. a lab
   id or hostname), not for a card or test — this file may grow to cover every
   card that chassis ever gets.
2. For each card physically present on that chassis, set `backend: real` and
   `resource:` to the exact name shown in NI MAX. Leave cards not yet connected
   on `backend: simulated` — a chassis can be partially brought up and still run
   end-to-end.
3. Commit it. All three (or more) chassis configs live side by side here, so
   `git pull` on any controller brings every chassis's config, but each
   controller only ever loads its own.

## Selecting a chassis on its controller

Each controller sets one environment variable to its own file, once, and never
touches code:

```powershell
# PowerShell, e.g. in that machine's profile
$env:PXI_HAL_BENCH_CONFIG = "config/chassis/controller-1.yaml"
```

```bash
# bash
export PXI_HAL_BENCH_CONFIG="config/chassis/controller-1.yaml"
```

Code reads it via `pxi_hal.config.load_config_from_env()`:

```python
from pxi_hal.testbench import TestBench
from pxi_hal.config import load_config_from_env

bench = TestBench(load_config_from_env())
```

`tests/hw/test_hardware_smoke.py` resolves its resource names the same way, so
the identical test file runs unmodified against any chassis — just re-run it
with a different `PXI_HAL_BENCH_CONFIG` pointed at a different controller.

## Why not one shared file edited per machine

A single tracked `config/bench_controller.yaml` edited differently on each of 3
controllers would conflict on every `git pull`/`git push` — whoever synced last
would overwrite another chassis's slot mapping. Separate, chassis-named files
avoid that entirely: each controller only ever writes to its own file (if it
writes to one at all — bringing a new card online is normally the only reason
to touch it).
