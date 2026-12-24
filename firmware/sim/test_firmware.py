"""python -m unittest discover -s firmware/sim

Needs firmware/requirements.txt and ngspice as a library (Windows: from KiCad 10, Debian/Ubuntu: libngspice0).
"""
import ctypes as C
import math
import pathlib
import subprocess
import sys
import unittest

from power_stage import PERIOD_TICKS, PERIOD_s, PowerStage, average, peak_to_peak

FIRMWARE = pathlib.Path(__file__).resolve().parents[1]
MIN_PULSE_TICKS = 1088
REFRESH_PERIODS = 64
REFRESH_PULSE_TICKS = 2176
LOWEST_RATIO = MIN_PULSE_TICKS / (PERIOD_TICKS - REFRESH_PULSE_TICKS)


class PwmCompare(C.Structure):
    _fields_ = [("highOffA_ticks", C.c_uint16), ("highOnB_ticks", C.c_uint16)]


def build_control():
    library = FIRMWARE / "build" / ("control.dll" if sys.platform == "win32" else "control.so")
    library.parent.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-shared", "-fPIC", "-std=c11", "-O2", "-Wall", "-Wextra", "-Wconversion",
                    "-Werror", "-o", str(library), *map(str, sorted((FIRMWARE / "control").glob("*.c")))], check=True)
    control = C.CDLL(str(library))
    control.MODULATOR_Compute.argtypes = [C.c_float, C.c_uint32, C.POINTER(PwmCompare)]
    control.MODULATOR_Compute.restype = C.c_bool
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
        def compare(period):
            refresh = period % 16 == 15  # as in the LTspice runs
            if high_off_a_s:  # buck
                return ticks(high_off_a_s), ticks(200e-9) if refresh else 0
            return ticks(4.9e-6) if refresh else PERIOD_TICKS, ticks(high_on_b_s)
        signals = stage.run(compare, vin_V, vout_V, vout_V / iout_A, il0_A, iin0_A, periods=800, record_periods=32)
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
            vin_V, rload_ohm = 40.0, 40.0 * ratio / 5
            with self.subTest(ratio=ratio):
                signals = stage.run(lambda period: modulate(ratio, period), vin_V, vin_V * ratio, rload_ohm, 5 * max(ratio, 1), 5 * ratio,
                                    periods=384, record_periods=64)
                self.assertAlmostEqual(average(signals, "vout_plug") / (vin_V * ratio), 1, delta=0.05)


if __name__ == "__main__":
    unittest.main()
