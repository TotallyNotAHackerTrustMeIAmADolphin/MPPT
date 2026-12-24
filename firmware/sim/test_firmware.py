"""python -m unittest discover -s firmware/sim

Needs firmware/requirements.txt and ngspice as a library (Windows: from KiCad 10, Debian/Ubuntu: libngspice0).
"""
import ctypes as C
import math
import pathlib
import random
import subprocess
import sys
import unittest

from power_stage import (PERIOD_TICKS, PERIOD_s, PowerStage, average, battery, peak_to_peak, resistor, supply,
                         supply_without_sink)

FIRMWARE = pathlib.Path(__file__).resolve().parents[1]
MIN_PULSE_TICKS = 1088
REFRESH_PERIODS = 64
REFRESH_PULSE_TICKS = 2176
LOWEST_RATIO = MIN_PULSE_TICKS / (PERIOD_TICKS - REFRESH_PULSE_TICKS)


class PwmCompare(C.Structure):
    _fields_ = [("highOffA_ticks", C.c_uint16), ("highOnB_ticks", C.c_uint16)]


class TripCodes(C.Structure):
    _fields_ = [(name, C.c_uint16) for name in ("currentForward", "currentReverse", "voltageOut", "voltageIn")]


def build_control():
    library = FIRMWARE / "build" / ("control.dll" if sys.platform == "win32" else "control.so")
    library.parent.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-shared", "-fPIC", "-std=c11", "-O2", "-Wall", "-Wextra", "-Wconversion",
                    "-Werror", "-o", str(library), *map(str, sorted((FIRMWARE / "control").glob("*.c")))], check=True)
    control = C.CDLL(str(library))
    control.MODULATOR_Compute.argtypes = [C.c_float, C.c_uint32, C.POINTER(PwmCompare)]
    control.MODULATOR_Compute.restype = C.c_bool
    control.TRIPS_Compute.argtypes = [C.c_uint32, C.c_uint32]
    control.TRIPS_Compute.restype = TripCodes
    return control


def setUpModule():
    global control, stage
    control, stage = build_control(), PowerStage()


def modulate(ratio, period):
    compare = PwmCompare()
    if not control.MODULATOR_Compute(ratio, period, compare):
        raise ValueError(f"ratio {ratio} refused")
    return compare.highOffA_ticks, compare.highOnB_ticks


class Modulator(unittest.TestCase):
    def test_every_ratio_keeps_ratio_and_pulse_lengths(self):
        ratio = 0.01
        while ratio < 8.0:
            for period in (0, 1):
                high_a, low_b = modulate(ratio, period)
                self.assertAlmostEqual(high_a / (PERIOD_TICKS - low_b) / max(ratio, LOWEST_RATIO), 1, delta=2e-3, msg=f"ratio {ratio}")
                for high in (high_a, PERIOD_TICKS - low_b):
                    self.assertGreaterEqual(high, MIN_PULSE_TICKS)
                    self.assertLessEqual(high, PERIOD_TICKS)
                    self.assertTrue(high == PERIOD_TICKS or PERIOD_TICKS - high >= MIN_PULSE_TICKS, f"ratio {ratio}: short low pulse")
            ratio *= 1.001

    def test_both_bootstraps_are_refreshed(self):
        for ratio in (0.3, 0.97, 1.0, 1.03, 3.0):
            pulses = [modulate(ratio, period) for period in range(REFRESH_PERIODS)]
            for leg, low_ticks in (("A", [PERIOD_TICKS - high_a for high_a, _ in pulses]), ("B", [low_b for _, low_b in pulses])):
                self.assertGreaterEqual(sum(low_ticks), REFRESH_PULSE_TICKS, f"leg {leg}, ratio {ratio}")

    def test_standing_leg_pulses_only_once_per_refresh(self):
        for ratio, standing_low in ((0.6, lambda c: c[1]), (2.0, lambda c: PERIOD_TICKS - c[0])):
            pulses = [standing_low(modulate(ratio, period)) for period in range(2 * REFRESH_PERIODS)]
            self.assertEqual([p for p in pulses if p], [REFRESH_PULSE_TICKS] * 2, f"ratio {ratio}")

    def test_out_of_range_is_clamped_and_nan_is_refused(self):
        self.assertEqual(modulate(-math.inf, 1), modulate(0.0, 1))
        self.assertEqual(modulate(math.inf, 1), modulate(8.0, 1))
        with self.assertRaises(ValueError):
            modulate(math.nan, 1)


class AgainstLtspice(unittest.TestCase):
    """The four operating points of hardware/sim/main_runs.py, same gate timing and load.
    Reference: results of LTspice 26.1.1, 3.84 to 4 ms (hardware/docs/HARDWARE_v1.4.typ, "Operating points")."""

    def check(self, vin_V, vout_V, iout_A, il0_A, iin0_A, il_A, ripple_A, vout_ref_V, high_off_a_s=None, high_on_b_s=None):
        ticks = lambda time_s: round(time_s / PERIOD_s * PERIOD_TICKS)
        def compare(period, _):
            refresh = period % 16 == 15  # as in the LTspice runs
            if high_off_a_s:  # buck
                return ticks(high_off_a_s), ticks(200e-9) if refresh else 0
            return ticks(4.9e-6) if refresh else PERIOD_TICKS, ticks(high_on_b_s)
        signals = stage.run(compare, supply(vin_V, iin0_A), resistor(vout_V / iout_A, iout_A), vin_V, vout_V,
                            periods=800, record_periods=32, il_A=il0_A)
        self.assertAlmostEqual(average(signals, "vil#branch") / il_A, 1, delta=0.05)
        self.assertAlmostEqual(average(signals, "vout_plug") / vout_ref_V, 1, delta=0.05)
        self.assertAlmostEqual(peak_to_peak(signals, "vil#branch") / ripple_A, 1, delta=0.10)
        self.assertAlmostEqual((1.66 - average(signals, "isense_l")) / 0.05, average(signals, "vil#branch"), delta=0.05)

    def test_buck_80_to_48(self):
        self.check(80, 48, 20, 20.1, 12.36, il_A=19.99, ripple_A=7.80, vout_ref_V=47.97, high_off_a_s=3.1158e-6)

    def test_boost_24_to_48(self):
        self.check(24, 48, 10, 20.7, 20.5, il_A=20.51, ripple_A=5.06, vout_ref_V=47.75, high_on_b_s=2.65103e-6)

    def test_buck_80_to_13(self):
        self.check(80, 13, 20, 20.1, 3.3475, il_A=20.52, ripple_A=4.54, vout_ref_V=13.41, high_off_a_s=9.5053e-7)

    def test_boost_40_to_80(self):
        self.check(40, 80, 10, 20.7, 20.5, il_A=20.33, ripple_A=8.41, vout_ref_V=79.58, high_on_b_s=2.62489e-6)


class ModulatorOnPowerStage(unittest.TestCase):
    def test_output_follows_ratio_through_all_modes(self):
        for ratio in (0.5, 0.95, 0.97, 1.0, 1.03, 1.05, 1.5):
            vin_V, iout_A = 40.0, 5
            with self.subTest(ratio=ratio):
                signals = stage.run(lambda period, _: modulate(ratio, period), supply(vin_V, iout_A * ratio),
                                    resistor(vin_V * ratio / iout_A, iout_A), vin_V, vin_V * ratio,
                                    periods=384, record_periods=64, il_A=iout_A * max(ratio, 1))
                self.assertAlmostEqual(average(signals, "vout_plug") / (vin_V * ratio), 1, delta=0.05)


class TripThresholds(unittest.TestCase):
    def test_voltage_trips_follow_the_limits_up_to_86_V(self):
        volt = lambda code: code * 3.32 / 4096 * 204.7 / 4.7
        for limit_mV, trip_V in ((14400, 16.4), (57000, 59.0), (80000, 82.0), (84000, 86.0), (90000, 86.0), (2**32 - 1, 86.0)):
            codes = control.TRIPS_Compute(limit_mV, 0)
            self.assertAlmostEqual(volt(codes.voltageIn), trip_V, delta=0.05)
            self.assertAlmostEqual(volt(codes.voltageOut), 2.0, delta=0.05)
            self.assertEqual(control.TRIPS_Compute(0, limit_mV).voltageOut, codes.voltageIn)


# Controllers that are wrong on purpose: (V_OUT / V_IN at the start) -> compare(period, sample)
def stuck(ratio):
    return lambda start: lambda period, _: modulate(ratio, period)


def random_ratio(start):
    dice = random.Random(1)
    return lambda period, _: modulate(dice.choice((0.04, 1, 8, dice.uniform(0.04, 8))), period)


def drifting(per_period):
    return lambda start: lambda period, _: modulate(start * (1 + per_period * period), period)


def flipped_current_loop(start):
    state = [start]
    def compare(period, sample):
        if sample:
            state[0] = min(max(state[0] - 2e-4 * (5 - sample["vil#branch"]), 0.04), 8)
        return modulate(state[0], period)
    return compare


def reverse_bug_of_v13(start):
    """Commit e34be04: at too much reverse current (1 A) or input voltage (62 V) the duty goes down instead of up.
    1 ms task with the gains of v1.3: 20 ticks per A and 10 ticks per V, of 3840."""
    state = {"ratio": 0.97 * start, "sum_A": 0.0}
    def compare(period, sample):
        if sample:
            state["sum_A"] += sample["vil#branch"]
        if period % 200 == 199:
            current_A, state["sum_A"] = state["sum_A"] / 200, 0.0
            state["ratio"] -= (20 * max(-1 - current_A, 0) + 10 * max(sample["in"] - 62, 0)) / 3840
        return modulate(max(state["ratio"], 0.04), period)
    return compare


class TripsSurviveWrongController(unittest.TestCase):
    """The trips are all that is left, and they must be enough."""

    #         source, load, V_IN, V_OUT, V_IN limit, V_OUT limit, inductor current at the start
    SETUPS = {
        "60 V supply that cannot sink, 48 V battery": (supply_without_sink(60), battery("vout", 48), 60, 48, 62, 57, 0),
        "79 V supply that cannot sink, 12.8 V battery": (supply_without_sink(79), battery("vout", 12.8), 79, 12.8, 80, 14.4, 0),
        "24 V battery is unplugged, 48 V battery": (battery("vin", 25.6, 5e-4), battery("vout", 51.2), 25.6, 51.2, 29, 57, 0),
        "40 V battery, 78 V load": (battery("vin", 40), resistor(8, 9.7), 40, 78, 42, 80, 19),
    }

    def run_wrong(self, setup, controller, periods, trips=True):
        source, load, vin_V, vout_V, vin_max_V, vout_max_V, il_A = setup
        codes = control.TRIPS_Compute(round(vin_max_V * 1000), round(vout_max_V * 1000)) if trips else None
        signals = stage.run(controller(vout_V / vin_V), source, load, vin_V, vout_V, periods, periods, il_A, codes)
        if trips:
            self.assertLess(max(signals["in"]), vin_max_V + 3)
            self.assertLess(max(signals["out"]), vout_max_V + 3)
            self.assertLess(max(signals["vil#branch"]), 30)
            self.assertGreater(min(signals["vil#branch"]), -30)
        if stage.trip:
            self.assertAlmostEqual(signals["vil#branch"][-1], 0, delta=0.5, msg="current still flows after the trip")
        return signals

    def test_every_wrong_controller(self):
        controllers = {"lowest ratio": stuck(0.04), "ratio 1": stuck(1), "highest ratio": stuck(8), "random": random_ratio,
                       "flipped sign": flipped_current_loop}
        for setup_name, setup in self.SETUPS.items():
            for name, controller in controllers.items():
                with self.subTest(setup=setup_name, controller=name):
                    self.run_wrong(setup, controller, periods=300)
                    self.assertEqual(name == "flipped sign" or stage.trip is not None, True, "nothing tripped")

    def test_v13_bug_pumps_up_the_input_without_trips(self):
        signals = self.run_wrong(self.SETUPS["60 V supply that cannot sink, 48 V battery"], reverse_bug_of_v13, 4000, trips=False)
        self.assertGreater(max(signals["in"]), 100)

    def test_v13_bug_is_stopped_by_the_input_voltage_trip(self):
        self.run_wrong(self.SETUPS["60 V supply that cannot sink, 48 V battery"], reverse_bug_of_v13, 1000)
        self.assertEqual(stage.trip[0], "voltageIn")

    def test_rising_duty_after_the_battery_is_pulled(self):
        setup = (supply_without_sink(79), battery("vout", 12.8, 1e-4), 79, 12.8, 80, 14.4, 0)
        self.run_wrong(setup, drifting(4e-4), 1500)
        self.assertEqual(stage.trip[0], "voltageOut")


if __name__ == "__main__":
    unittest.main()
