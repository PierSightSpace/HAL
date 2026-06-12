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
        self["DUT_RESET"].set_low()
        self["VDD"].write(3.3)
        self["DUT_RESET"].set_high()

    def temperature(self):
        return self["TEMP_SENSE"].read()   # scaled, in engineering units
```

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
