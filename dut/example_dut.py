"""EXAMPLE DUT — a template, not a real device. Copy this and replace.

It shows the intended pattern: methods that read like the product datasheet,
delegating to *logical* signal names (defined in the bench config) via self[...].
Notice there is not a single card name, channel, or driver call here — that's the
whole point. The same code runs against the simulated bench today and the real
bench later, unchanged.

The logical names used here match config/bench_example.yaml.
"""

from __future__ import annotations

from dut.base import DUT


class BatteryOutOfRange(AssertionError):
    """Raised when the measured battery voltage is outside its configured limits."""


class ExampleDUT(DUT):
    # Logical signal names (defined in bench config). Renaming a signal or
    # rewiring a channel is a config edit — these constants and the methods
    # below don't change.
    RESET = "DUT_RESET"
    ALIVE = "STATUS_LED"
    SUPPLY = "DAC_OUT"
    BATTERY = "VBAT_SENSE"
    STIMULUS = "STIMULUS"
    UART = "DUT_UART"

    NOMINAL_SUPPLY_V = 3.3

    def power_on(self) -> None:
        """Bring the DUT up: hold reset, apply supply, release reset."""
        self[self.RESET].set_low()
        self[self.SUPPLY].write(self.NOMINAL_SUPPLY_V)
        self[self.RESET].set_high()

    def power_off(self) -> None:
        self[self.SUPPLY].write(0.0)

    def reset(self) -> None:
        """Issue an active-low reset pulse (low, then released high)."""
        self.pulse(self.RESET, active_high=False)

    def is_alive(self) -> bool:
        """True if the DUT is asserting its status/alive line."""
        return self[self.ALIVE].read() == 1

    def read_battery(self) -> float:
        """Read battery voltage; raise if outside the configured limits."""
        ai = self[self.BATTERY]
        value = ai.read()
        if not ai.in_limits(value):
            raise BatteryOutOfRange(
                f"battery {value} V outside [{ai.limits.min}, {ai.limits.max}]"
            )
        return value

    def apply_stimulus(self, frequency: float = 1000.0, amplitude: float = 1.0) -> None:
        """Drive the stimulus input with a sine wave."""
        self[self.STIMULUS].generate_sine(frequency, amplitude)

    def ping(self, command: bytes = b"PING\n", expected: bytes = b"PONG\n") -> bool:
        """Send a command over UART and check the response."""
        return self[self.UART].query(command) == expected
