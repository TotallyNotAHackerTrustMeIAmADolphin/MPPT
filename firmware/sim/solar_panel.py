"""Solar panels in series, each with three groups of cells and a bypass diode across each group.

A group in the shade delivers less current. When the others push more through the string, its bypass diode takes it, and the
power curve gets a second maximum. All groups are alike, and there is no temperature.
"""
import bisect
import math

GROUPS_PER_PANEL = 3
FULL_LIGHT_W_m2 = 1000
BYPASS_DROP_V = 0.45


class SolarPanel:
    """One string. light_W_m2 is one value, or one per group."""

    def __init__(self, open_V=50.0, short_A=13.0, panels=1, thermal=0.037, resistive=0.056):
        """Both as parts of the open-circuit voltage: the thermal voltage of the string, and what is lost in its resistance at the
        short-circuit current. Medians of the 17411 monocrystalline panels in NREL's list (github.com/NREL/SAM, CEC Modules.csv)."""
        self.groups = panels * GROUPS_PER_PANEL
        self.short_A = short_A
        self.group_V = open_V / self.groups
        self.thermal_V = self.group_V * thermal
        self.resistance_ohm = self.group_V * resistive / short_A
        self.shine(FULL_LIGHT_W_m2)

    def _group_V(self, current_A, light):
        """Voltage of one group at this current."""
        left_A = self.short_A * light - current_A
        if left_A <= 0:
            return -BYPASS_DROP_V
        dark_A = self.short_A / math.expm1(self.group_V / self.thermal_V)
        return max(self.thermal_V * math.log1p(left_A / dark_A) - current_A * self.resistance_ohm, -BYPASS_DROP_V)

    def shine(self, light_W_m2, points=400):
        """Calculates the curve for this light."""
        lights = [light_W_m2] * self.groups if isinstance(light_W_m2, (int, float)) else list(light_W_m2)
        lights = [max(light / FULL_LIGHT_W_m2, 1e-6) for light in lights]
        most_A = self.short_A * max(lights)
        # Dense where a group runs out of current, because the voltage falls steeply there.
        currents_A = sorted({most_A * n / points for n in range(points + 1)} |
                            {self.short_A * light * (1 - 0.5 ** n) for light in lights for n in range(1, 24)}, reverse=True)
        self._volts, self._amps = [], []
        for current_A in currents_A:
            volt = sum(self._group_V(current_A, light) for light in lights)
            if not self._volts or volt > self._volts[-1]:
                self._volts.append(volt)
                self._amps.append(current_A)
        self.best_V, self.best_W = max(((v, v * a) for v, a in zip(self._volts, self._amps)), key=lambda point: point[1])

    @property
    def open_V(self):
        return self._volts[-1]

    def current_A(self, voltage_V):
        after = bisect.bisect_right(self._volts, voltage_V)
        if after == 0:
            return self._amps[0]
        if after == len(self._volts):
            return 0.0
        share = (voltage_V - self._volts[after - 1]) / (self._volts[after] - self._volts[after - 1])
        return self._amps[after - 1] + share * (self._amps[after] - self._amps[after - 1])

    def maxima(self):
        """(voltage, power) of all maxima, from low to high voltage."""
        powers = [v * a for v, a in zip(self._volts, self._amps)]
        return [(self._volts[n], powers[n]) for n in range(1, len(powers) - 1) if powers[n - 1] < powers[n] >= powers[n + 1]]

    def spice(self, port, points=40):
        """The curve as a source for power_stage.py."""
        table = [(self.open_V * n / points, self.current_A(self.open_V * n / points)) for n in range(points + 1)]
        table += [(self.open_V + 100, 0)]
        return f"Bpanel 0 {port}_plug I = pwl(V({port}_plug), " + ", ".join(f"{volts:.4g}, {amps:.4g}" for volts, amps in table) + ")"
