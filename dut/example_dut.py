"""EXAMPLE DUT — a template, not a real device. Copy this and replace.

It shows the intended pattern: methods that read like the product datasheet,
delegating to *logical* signal names (defined in the bench config) via self[...].
Notice there is not a single card name, channel, or driver call here — that's the
whole point. The same code runs against the simulated bench today and the real
bench later, unchanged.

The logical names used here match config/bench_example.yaml. Comments marked
"on real hardware" flag where sim and real legitimately differ (timing, settling,
serial framing) so you handle them when you adapt this to your device.
"""

from __future__ import annotations

from dut.base import DUT, DUTError


class PowerNotGood(DUTError):
    """The supply rail did not reach its valid range after power-on."""


class BatteryOutOfRange(DUTError):
    """Measured battery voltage is outside its configured limits."""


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
        """Bring the DUT up: hold reset, apply supply, verify the rail is good,
        then release reset. Verifying before releasing reset is the point — never
        release a DUT into an invalid rail."""
        self[self.RESET].set_low()
        self[self.SUPPLY].write(self.NOMINAL_SUPPLY_V)
        # On real hardware, add a settle delay here for the supply to ramp before
        # reading the rail (e.g. time.sleep(...)).
        rail = self[self.BATTERY]
        voltage = rail.read()
        if not rail.in_limits(voltage):
            self[self.SUPPLY].write(0.0)  # back off; don't release reset into a bad rail
            raise PowerNotGood(f"rail {voltage} V not within {rail.limits} after power-on")
        self[self.RESET].set_high()  # release reset

    def power_off(self) -> None:
        """Safe shutdown order: stop stimulus, hold reset, then drop the supply."""
        self[self.STIMULUS].stop()
        self[self.RESET].set_low()
        self[self.SUPPLY].write(0.0)

    def reset(self) -> None:
        """Issue an active-low reset pulse (low, then released high)."""
        self.pulse(self.RESET, active_high=False)

    def is_alive(self) -> bool:
        """True if the DUT is asserting its status/alive line."""
        return bool(self[self.ALIVE].read())

    def read_battery(self) -> float:
        """Read battery voltage; raise if outside the configured limits."""
        ai = self[self.BATTERY]
        voltage = ai.read()
        if not ai.in_limits(voltage):
            raise BatteryOutOfRange(f"battery {voltage} V outside limits {ai.limits}")
        return voltage

    def apply_stimulus(self, frequency: float = 1000.0, amplitude: float = 1.0) -> None:
        """Drive the stimulus input with a sine wave (call stop_stimulus to end)."""
        self[self.STIMULUS].generate_sine(frequency, amplitude)

    def stop_stimulus(self) -> None:
        self[self.STIMULUS].stop()

    def ping(self, command: bytes = b"PING\n", expected: bytes = b"PONG\n") -> bool:
        """Send a command over UART and check the response.

        NOTE for real hardware: query() does a single write-then-read. A real UART
        read may return a partial response, or include echo/framing bytes; a real
        implementation should read until a terminator or use a timeout/retry. The
        lenient .strip() compare here tolerates trailing framing but is not a
        substitute for proper framed reads on the bench.
        """
        response = self[self.UART].query(command)
        return response.strip() == expected.strip()
