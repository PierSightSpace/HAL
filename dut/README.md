# DUT layer

Your product-level device APIs, built on the HAL/TestBench. This is the layer you
own and grow.

## Pattern

Subclass `DUT` and write methods that read like your product datasheet, each
delegating to **logical signal names** (defined in the bench config) via
`self[name]`. No card names, channels, or driver calls belong here.

```python
from dut.base import DUT

class MyBoard(DUT):
    def power_on(self):
        self["DUT_RESET"].set_low()                  # hold in reset
        self["VDD"].write(3.3)
        # verify the rail before releasing reset (don't release into a bad rail)
        if not self["VDD_SENSE"].in_limits(self["VDD_SENSE"].read()):
            raise PowerNotGood(...)
        self["DUT_RESET"].set_high()                 # release reset

    def temperature(self):
        return self["TEMP_SENSE"].read()   # scaled, in engineering units
```

## The one rule that makes this work

**DUT methods may call only the capability *interface*** — `set_high`/`set_low`/
`set_state`/`read`/`write`/`generate_*`/`stop`/`query`/`in_limits`/`limits`. They must
**never** call the simulator's test-only helpers (`set_next_read`,
`set_next_response`, `assert_sequence`, `assert_wrote`, `.last`, `.writes`,
`.history`). Those exist only on the *simulated* backend; calling them from DUT
code raises `AttributeError` on real hardware. Scripting and assertions live in
**tests**, not in the DUT layer. This boundary is what lets the same DUT code run
unchanged against sim and real.

## Sim vs. real — handle these when you go to hardware

The simulator is instantaneous and ideal; real hardware is not. The example flags
these with "on real hardware" comments:
- **Timing/settle:** writes and pulses are instant in sim. Real supplies ramp and
  reset lines need a minimum pulse width — add settle delays (`DUT.pulse(...,
  settle=...)`, `time.sleep`) and verify-before-proceed.
- **Serial framing:** `query()` does one write+read; a real UART read can be
  partial or include echo bytes. Read until a terminator or use a timeout/retry.
- **Power-good:** verify a rail is in-limits before releasing reset (the example
  `power_on` does this); don't assume `write(3.3)` means the rail is up.

## To create your real DUT

1. Add your signals to a bench config (copy `config/bench_example.yaml`), mapping
   logical names → card + channel.
2. Copy `example_dut.py` to e.g. `my_board.py`, rename the class, and replace the
   methods/constants with your product's behavior.
3. Write tests under `tests/dut/` using the `dut` fixture pattern in
   `tests/dut/conftest.py`. Script the simulated sensors (`set_next_read`,
   `set_next_response`, ...) and assert on outputs (`assert_sequence`,
   `assert_wrote`, ...). Everything runs sim-only until hardware arrives.

`base.py` is intentionally thin (binds the bench + a `pulse` helper).
`example_dut.py` is a **template to replace**, not production code.
