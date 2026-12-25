"""The tracker of the solar modes on simulated panels.

The converter is averaged here: the panel charges the bank, and the current loop takes what holds V_IN at the target, with 1 kHz.
test_firmware.py shows that the real one does that. So minutes of sun and shade take a second.
"""
import ctypes as C
import math
import random
import unittest

import test_firmware
from power_stage import battery
from solar_panel import SolarPanel

BANK_F = 1.72e-3
LOOP_s = 1 / (2 * math.pi * 1000)
LOWEST_V, HIGHEST_V = 12.5, 80
SWEEP, NO_SWEEP, CLASSIC = range(3)
FOLLOWS, RISES, FALLS, RETURNS = range(4)
VOLTAGE_IN_MIN = 3


class TrackerInput(C.Structure):
    _fields_ = [("voltage_V", C.c_float), ("current_A", C.c_float), ("lowest_V", C.c_float), ("highest_V", C.c_float),
                ("throttled", C.c_bool), ("time_ms", C.c_uint32)]


class Tracker(C.Structure):
    _fields_ = [("method", C.c_int), ("phase", C.c_int), ("target_V", C.c_float), ("limit_V", C.c_float), ("step_V", C.c_float), ("before_V", C.c_float),
                ("phase_ms", C.c_uint32), ("sinceSweep_ms", C.c_uint32), ("energy_mJ", C.c_float), ("measured_ms", C.c_uint32),
                ("settled", C.c_bool), ("powers_W", C.c_float * 2), ("powers", C.c_uint32), ("sameWay", C.c_bool),
                ("best_W", C.c_float), ("best_V", C.c_float), ("swept_W", C.c_float)]


def setUpModule():
    global control
    test_firmware.setUpModule()
    control = test_firmware.control
    control.TRACKER_Start.argtypes = [C.POINTER(Tracker), C.c_int, C.c_float]
    control.TRACKER_Step.argtypes, control.TRACKER_Step.restype = [C.POINTER(Tracker), C.POINTER(TrackerInput)], C.c_float


class Roof:
    """A panel, the bank and the averaged converter."""

    def __init__(self, method=SWEEP, light=1000, panel=None, most_W=math.inf, noise_V=0.03, noise_A=0.05, seed=1):
        """most_W: what the battery takes."""
        self.panel = panel or SolarPanel()
        self.panel.shine(light)
        self.voltage_V = self.panel.open_V
        self.target_V = self.voltage_V - 2
        self.most_W, self.noise_V, self.noise_A = most_W, noise_V, noise_A
        self.random = random.Random(seed)
        self.tracker = Tracker()
        control.TRACKER_Start(self.tracker, method, self.voltage_V)
        self.phases, self.highest_jump_V = [], -math.inf

    def step(self, time_ms=1, parts=4):
        """Returns the energy of the panel in mJ."""
        part_s = time_ms * 1e-3 / parts
        volts = amps = energy_mJ = 0
        throttled = False
        for _ in range(parts):
            panel_A = self.panel.current_A(self.voltage_V)
            wanted_A = panel_A + BANK_F * (self.voltage_V - self.target_V) * (1 - math.exp(-part_s / LOOP_s)) / part_s
            allowed_A = min(20, self.most_W / max(self.voltage_V, 1))
            throttled = wanted_A > allowed_A
            current_A = min(max(wanted_A, 0), allowed_A)
            before_V = self.voltage_V
            self.voltage_V = min(max(before_V + (panel_A - current_A) * part_s / BANK_F, 0), max(before_V, self.panel.open_V))
            volts += (before_V + self.voltage_V) / 2 / parts
            amps += current_A / parts
            energy_mJ += (before_V + self.voltage_V) / 2 * panel_A * part_s * 1e3
        measured = TrackerInput(volts + self.random.gauss(0, self.noise_V), amps + self.random.gauss(0, self.noise_A), LOWEST_V,
                                HIGHEST_V, throttled, time_ms)
        before_V, self.target_V = self.target_V, control.TRACKER_Step(self.tracker, measured)
        self.highest_jump_V = max(self.highest_jump_V, self.target_V - before_V)
        self.phases.append(self.tracker.phase)
        return energy_mJ

    def run(self, light, duration_ms, every_ms=10):
        """light(ms): W/m2, one value or one per group of cells. Returns the part of the possible energy that the panel gave, in %."""
        last, gave_mJ, possible_mJ = None, 0, 0
        for now_ms in range(duration_ms):
            if now_ms % every_ms == 0 and light(now_ms) != last:
                last = light(now_ms)
                self.panel.shine(last, points=160)
            gave_mJ += self.step()
            possible_mJ += self.panel.best_W
        return 100 * gave_mJ / possible_mJ


def ramps(low, high, slope_per_s, wait_ms=2000):
    """Up, wait, down, wait, as in EN 50530."""
    ramp_ms = int(1000 * (high - low) / slope_per_s)

    def light(now_ms):
        now_ms %= 2 * (ramp_ms + wait_ms)
        if now_ms >= ramp_ms + wait_ms:
            return high + (low - high) * min((now_ms - ramp_ms - wait_ms) / ramp_ms, 1)
        return low + (high - low) * min(now_ms / ramp_ms, 1)
    return light, 2 * (ramp_ms + wait_ms)


def ride(groups, mean_ms, delay_ms, seed, duration_ms):
    """Shadows of trees pass over the groups of cells, one after the other."""
    chance, lights = random.Random(seed), []
    while len(lights) < duration_ms:
        light = 1000 if chance.random() < 0.5 else chance.choice((120, 250, 450))
        lights += [light] * int(20 + chance.expovariate(1 / mean_ms))
    return lambda now_ms: tuple(lights[max(0, now_ms - group * delay_ms)] for group in range(groups))


class Following(unittest.TestCase):
    METHODS = {"sweep": SWEEP, "no sweep": NO_SWEEP, "classic": CLASSIC}

    def test_constant_light(self):
        for name, method in self.METHODS.items():
            for light, least in ((1000, 99.5), (300, 99.2), (100, 97.5)):
                with self.subTest(method=name, light=light):
                    self.assertGreater(Roof(method, light).run(lambda _: light, 10000), least)

    def test_ramps_of_en_50530(self):
        """The slopes of the norm and one ten times as steep, one ramp up and down each instead of up to ten."""
        for name, method in self.METHODS.items():
            for low, high, slope in ((100, 500, 20), (100, 500, 50), (300, 1000, 30), (300, 1000, 100), (300, 1000, 1000)):
                with self.subTest(method=name, low=low, slope=slope):
                    light, duration_ms = ramps(low, high, slope)
                    # The steep one doubles the power twice a second, and each time a sweep looks for another maximum.
                    self.assertGreater(Roof(method, low).run(light, duration_ms), 98 if slope == 1000 else 99)

    def test_light_goes_and_comes_back(self):
        """A bridge. Without light there is nothing to follow, and afterwards it must be back at once."""
        roof = Roof()
        roof.run(lambda _: 1000, 2000)
        roof.run(lambda _: 1, 3000)
        roof.run(lambda _: 1000, 300)
        self.assertGreater(roof.run(lambda _: 1000, 500), 99)


    def test_light_almost_goes_out(self):
        """The panel falls below the target and gives nothing there, at any step up or down."""
        roof = Roof(NO_SWEEP)
        roof.run(lambda _: 1000, 1000)
        roof.run(lambda _: 20, 300)
        self.assertGreater(roof.run(lambda _: 20, 2000), 55)  # of 8 W, most of that is lost in the noise


class Shade(unittest.TestCase):
    PARKED = (1000, 1000, 200)

    def test_parked_with_one_group_in_the_shade(self):
        """The first maximum that the panel meets from its open-circuit voltage gives a third of the power."""
        self.assertGreater(Roof(SWEEP, self.PARKED).run(lambda _: self.PARKED, 15000), 99)
        self.assertLess(Roof(NO_SWEEP, self.PARKED).run(lambda _: self.PARKED, 5000), 50)

    def test_shade_moves_on(self):
        shades = ((1000, 1000, 200), (200, 1000, 1000), (1000, 1000, 1000))
        self.assertGreater(Roof(SWEEP, shades[0]).run(lambda now_ms: shades[now_ms // 5000 % 3], 30000), 98)

    def test_sweep_is_short_and_rare(self):
        roof = Roof()
        roof.run(lambda _: 1000, 30000)
        self.assertEqual(sum(a != RISES and b == RISES for a, b in zip(roof.phases, roof.phases[1:])), 3)
        self.assertLess(sum(phase != FOLLOWS for phase in roof.phases) / 3, 100)

    def test_riding_under_trees(self):
        for seed, mean_ms, delay_ms, least in ((1, 200, 40, 92), (2, 600, 100, 91), (3, 3000, 500, 94)):
            with self.subTest(mean_ms=mean_ms):
                roof = Roof(panel=SolarPanel(open_V=42))
                self.assertGreater(roof.run(ride(3, mean_ms, delay_ms, seed, 20000), 20000), least)


class Limits(unittest.TestCase):
    def test_full_battery_stops_the_search(self):
        """It takes 50 W of 500. The target must not wander off, and a sweep would tell nothing."""
        roof = Roof(most_W=50)
        roof.run(lambda _: 1000, 500)
        roof.phases, before_V = [], roof.target_V
        roof.run(lambda _: 1000, 15000)
        self.assertEqual((set(roof.phases), roof.target_V), ({FOLLOWS}, before_V))
        roof.most_W = math.inf
        roof.run(lambda _: 1000, 1000)
        self.assertGreater(roof.run(lambda _: 1000, 1000), 99)

    def test_stays_inside_the_limits(self):
        for name, panel, light in (("high", SolarPanel(open_V=79.9), 1000), ("low", SolarPanel(open_V=13), 1000), ("dark", SolarPanel(), 0)):
            with self.subTest(name):
                roof = Roof(light=light, panel=panel)
                for _ in range(12000):
                    roof.step()
                    self.assertTrue(LOWEST_V <= roof.target_V <= HIGHEST_V)
                    self.assertTrue(LOWEST_V <= roof.tracker.target_V <= HIGHEST_V)  # else it first has to find the way back

    def test_never_cuts_the_current_at_once(self):
        """When the limit rises by half a volt it takes 5.4 A away, more looks like a broken sensor."""
        for light in (lambda _: 1000, ride(3, 200, 40, 1, 25000)):
            roof = Roof()
            roof.run(light, 25000)
            self.assertLess(roof.highest_jump_V, 0.51)

    def test_late_main_loop(self):
        """Between two calls there can be up to 3 ms, for example while a long message is written."""
        roof, chance, gave_mJ, time_ms = Roof(), random.Random(3), 0, 0
        while time_ms < 15000:
            step_ms = chance.choice((1, 1, 1, 2, 3))
            gave_mJ += roof.step(step_ms, parts=4 * step_ms)
            time_ms += step_ms
        self.assertGreater(100 * gave_mJ / (time_ms * roof.panel.best_W), 99)


class OnThePowerStage(unittest.TestCase):
    """With every switching edge, noise and the checks of the sensors. 12 ms around the moments when the limit moves the most."""

    def track(self, vin_V, vout_V, phase, target_V):
        panel, tracker = SolarPanel(), Tracker()
        control.TRACKER_Start(tracker, SWEEP, vin_V)
        tracker.phase, tracker.target_V, tracker.best_V = phase, target_V, target_V
        limits = test_firmware.PortLimits(tracker.limit_V, HIGHEST_V, 10, vout_V + 6, 20, currentInMin_A=0)
        step = test_firmware.current_controller(limits, lambda _: 20, vout_V / vin_V, noise_counts=3)

        next_ms = 1

        def controller(time_5us, sample):
            nonlocal next_ms
            if time_5us >= 200 * next_ms:
                next_ms += 1
                sensors, loop = step.converter.sensors, step.converter.loop
                current_A = sensors.currentL_A * min(step.converter.running.ratio, 1)
                limits.voltageInMin_V = control.TRACKER_Step(tracker, TrackerInput(sensors.voltageIn_V, current_A, LOWEST_V, HIGHEST_V,
                                                                                   loop.limit != VOLTAGE_IN_MIN, 1))
            return step(time_5us, sample)
        signals = test_firmware.stage.run(controller, panel.spice("vin"), battery("vout", vout_V), vin_V, vout_V, 2400, 2400)
        self.assertIsNone(test_firmware.stage.trip)
        self.assertLess(max(map(abs, signals["vil#branch"])), 27)
        return signals["in"][-1]

    def test_limit_climbs_in_buck_operation(self):
        """0.5 V per ms at the input are the most amperes at the inductor there. The loop must not take its own target for a sensor
        that does not answer: it switches off at 22 A or after 4 steps."""
        limits = test_firmware.PortLimits(42, HIGHEST_V, 10, 57, 20, currentInMin_A=0)
        step = test_firmware.current_controller(limits, lambda _: 20, 14 / 42, noise_counts=3)
        unanswered_A, strayed = [], []

        def controller(time_5us, sample):
            limits.voltageInMin_V = 42 + 0.5 * max(0, time_5us // 200 - 1)
            result = step(time_5us, sample)
            if time_5us > 395:
                loop, measured_A = step.converter.loop, step.converter.sensors.currentL_A
                unanswered_A.append(loop.pushed_A - 20 * abs(measured_A - loop.stillAt_A))
                strayed.append(loop.strayed)
            return result
        test_firmware.stage.run(controller, SolarPanel(short_A=5).spice("vin"), battery("vout", 14), 42, 14, 1000, 1000)
        self.assertIsNone(test_firmware.stage.trip)
        self.assertLess(max(unanswered_A), 15)
        self.assertLess(max(strayed), 3)

    def test_after_a_sweep(self):
        for vin_V, vout_V in ((28, 51.2), (20, 25.6)):
            with self.subTest(vin_V=vin_V):
                self.assertAlmostEqual(self.track(vin_V, vout_V, RETURNS, 43), vin_V + 3.5, delta=1.5)

    def test_begin_of_a_sweep(self):
        self.assertGreater(self.track(43, 51.2, RISES, HIGHEST_V), 45)

    def test_coming_down(self):
        self.assertLess(self.track(47, 51.2, FALLS, 45), 37)


if __name__ == "__main__":
    unittest.main()
