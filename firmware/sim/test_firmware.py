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
import unittest.mock

import power_stage
from power_stage import (DEAD_TIME_s, PERIOD_TICKS, PERIOD_s, PowerStage, average, battery, motor, resistor, ripple, short,
                         shorted_fet, single_pulse, supply, supply_without_sink, switched_load, turned_motor, weak_supply)

FIRMWARE = pathlib.Path(__file__).resolve().parents[1]
MIN_PULSE_TICKS = 1088
REFRESH_PERIODS = 32
WATCHDOG_PERIODS = 220  # 1.1 ms: 32 kHz / 4 / 8 with the slowest clock
STEP_MIN_TICKS, STEP_MAX_TICKS = 48000, 65280  # 8.8 us to calculate, and 12 us before the current follows too slowly
REFRESH_PULSE_TICKS = 2176
ADC_CLOCK_TICKS = 128  # triggers in any other phase disturb the other ADCs (ES0430 2.7.11)
LOWEST_RATIO = MIN_PULSE_TICKS / (PERIOD_TICKS - REFRESH_PULSE_TICKS)


class PwmCompare(C.Structure):
    _fields_ = [("period_ticks", C.c_uint16), ("highOffA_ticks", C.c_uint16), ("highOnB_ticks", C.c_uint16), ("sample_ticks", C.c_uint16),
                ("rippleSample_ticks", C.c_uint16), ("repeats", C.c_uint16)]


class AdcSample(C.Structure):
    _fields_ = [(name, C.c_uint16) for name in ("currentL", "currentLRipple", "currentOut", "voltageIn", "voltageOut")]


class Scale(C.Structure):
    _fields_ = [("perCount", C.c_float), ("atZero", C.c_float)]


class Calibration(C.Structure):
    _fields_ = [(name, Scale) for name in ("currentL", "currentOut", "voltageIn", "voltageOut")]


class Sensors(C.Structure):
    _fields_ = [(name, C.c_float) for name in ("currentL_A", "voltageIn_V", "voltageOut_V", "currentOut_A", "currentGap_A")] + [
        ("steadyGap_A", C.c_float), ("lastingGap_A", C.c_float), ("missing_A2", C.c_float), ("jumps", C.c_uint8), ("clipped", C.c_int8), ("started", C.c_bool), ("failed", C.c_bool)]


class PortLimits(C.Structure):
    """The currents at the ports only change where a test sets them."""
    _fields_ = [(name, C.c_float) for name in ("voltageInMin_V", "voltageInMax_V", "voltageOutMin_V", "voltageOutMax_V", "currentMax_A",
                                               "currentOutMin_A", "currentOutMax_A", "currentInMin_A", "currentInMax_A")]

    def __init__(self, *values, currentOutMin_A=0, currentOutMax_A=20, currentInMin_A=-20, currentInMax_A=20):
        super().__init__(*values, currentOutMin_A=currentOutMin_A, currentOutMax_A=currentOutMax_A, currentInMin_A=currentInMin_A,
                         currentInMax_A=currentInMax_A)

    def request(self, current_A):
        """The current at V_OUT. Below 0 it is forced to flow back, whatever the voltages are."""
        self.currentOutMin_A, self.currentOutMax_A = min(current_A, 0), current_A
        return self


class CurrentLoop(C.Structure):
    _fields_ = [("target_A", C.c_float), ("integral_V", C.c_float), ("portIntegral_A", C.c_float), ("reverseIntegral_A", C.c_float),
                ("strayed", C.c_uint32), ("stillAt_A", C.c_float), ("pushed_A", C.c_float), ("limit", C.c_int)]


class Duty(C.Structure):
    _fields_ = [("ratio", C.c_float), ("period_ticks", C.c_uint16)]


class Converter(C.Structure):
    _fields_ = [("sensors", Sensors), ("loop", CurrentLoop), ("sampled", Duty), ("running", Duty), ("sinceRefresh_ticks", C.c_uint32), ("period_ticks", C.c_uint16)]


class StartPulse(C.Structure):
    _fields_ = [("fet", C.c_int), ("length_us", C.c_float)]


class StartTest(C.Structure):
    _fields_ = [("pulses", C.c_uint), ("rests", C.c_uint), ("last", StartPulse), ("voltageIn_V", C.c_float), ("voltageOut_V", C.c_float)]


class TimerEdges(C.Structure):
    _fields_ = [(name, C.c_uint16) for name in ("period", "riseA", "fallA", "riseB", "fallB", "sample", "rippleSample", "repetition")]


class TripCodes(C.Structure):
    _fields_ = [(name, C.c_uint16) for name in ("currentForward", "currentReverse", "voltageOut", "voltageIn")]


class TemperatureSample(C.Structure):
    _fields_ = [(name, C.c_uint16) for name in ("fetA", "fetB", "mcu")]


class McuCalibration(C.Structure):
    _fields_ = [("at30C", C.c_uint16), ("at130C", C.c_uint16)]


class Temperatures(C.Structure):
    _fields_ = [("fetA_C", C.c_float), ("fetB_C", C.c_float), ("mcu_C", C.c_float), ("started", C.c_bool)]


def compile_control(library):
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-shared", "-fPIC", "-std=c11", "-O2", "-Wall", "-Wextra", "-Wconversion",
                    "-Werror", "-o", str(library), *map(str, sorted((FIRMWARE / "control").glob("*.c")))], check=True)


def build_control():
    library = FIRMWARE / "build" / ("control.dll" if sys.platform == "win32" else "control.so")
    library.parent.mkdir(exist_ok=True)
    if not library.exists() or library.stat().st_mtime < max(file.stat().st_mtime for file in (FIRMWARE / "control").iterdir()):
        compile_control(library)  # only when needed: Windows locks the library while another test run uses it
    control = C.CDLL(str(library))
    control.nominal = Calibration.in_dll(control, "CALIBRATION_NOMINAL")
    control.MODULATOR_Period.argtypes = [C.c_uint16, C.c_float, C.c_float, C.c_float]
    control.MODULATOR_Period.restype = C.c_uint16
    control.MODULATOR_Compute.argtypes = [C.c_float, C.c_float, C.c_uint16, C.c_bool, C.POINTER(PwmCompare)]
    control.MODULATOR_Compute.restype = C.c_bool
    control.TRIPS_Compute.argtypes = [C.POINTER(Calibration), C.c_uint32, C.c_uint32]
    control.TRIPS_Compute.restype = TripCodes
    control.CURRENT_LOOP_Step.argtypes = [C.POINTER(CurrentLoop), C.POINTER(Sensors), C.POINTER(PortLimits), C.c_uint16]
    control.CONVERTER_Start.argtypes = [C.POINTER(Converter), C.c_float, C.c_uint16, C.POINTER(PwmCompare)]
    control.CONVERTER_Start.restype = C.c_bool
    control.CONVERTER_Step.argtypes = [C.POINTER(Converter), C.POINTER(Calibration), C.POINTER(AdcSample), C.POINTER(PortLimits), C.POINTER(PwmCompare)]
    control.CONVERTER_Step.restype = C.c_bool
    control.START_TEST_Step.argtypes = [C.POINTER(StartTest)] + 4 * [C.c_float] + [C.POINTER(StartPulse)]
    control.EDGES_Run.argtypes, control.EDGES_Run.restype = [C.POINTER(PwmCompare)], TimerEdges
    control.EDGES_Pulse.argtypes, control.EDGES_Pulse.restype = [C.POINTER(StartPulse)], TimerEdges
    control.EDGES_Idle.argtypes, control.EDGES_Idle.restype = [C.c_int], TimerEdges
    control.SENSORS_Update.argtypes = [C.POINTER(Sensors), C.POINTER(Calibration), C.POINTER(AdcSample), C.c_float, C.c_uint16]
    control.SENSORS_Update.restype = C.c_bool
    control.CURRENT_LOOP_Step.restype = C.c_float
    control.TEMPERATURE_Update.argtypes = [C.POINTER(Temperatures), C.POINTER(TemperatureSample), C.POINTER(McuCalibration)]
    control.TEMPERATURE_CurrentShare.argtypes, control.TEMPERATURE_CurrentShare.restype = [C.POINTER(Temperatures)], C.c_float
    return control


def setUpModule():
    global control, stage
    control, stage = build_control(), PowerStage()


def as_tuple(compare):
    return compare.highOffA_ticks, compare.highOnB_ticks, compare.sample_ticks, compare.rippleSample_ticks, compare.period_ticks


def modulate(ratio, period, period_ticks=PERIOD_TICKS, current_A=0):
    compare = PwmCompare()
    if not control.MODULATOR_Compute(ratio, current_A, period_ticks, period % 32 == 0, compare):
        raise ValueError(f"ratio {ratio} refused")
    return as_tuple(compare)


def current_controller(limits, request, start_ratio, start_ticks=PERIOD_TICKS, noise_counts=0, late_counter=False):
    """The firmware's own controller on raw ADC counts. request(time / 5 us) -> wanted current at V_OUT in A, None = as in limits.
    What a step returns starts when the running values have run for all their periods, because calculating takes that long.
    noise_counts: rms, new for every conversion. late_counter: a new number of periods counts one step later than the other new
    values; the manual does not say."""
    converter, compare, noise = Converter(), PwmCompare(), random.Random(1)
    running, periods_left, repeats_before = None, 0, 2
    if not control.CONVERTER_Start(converter, start_ratio, start_ticks, compare):
        raise ValueError(f"start at ratio {start_ratio} refused")
    def counts(pin_V, conversions=1):
        return sum(min(max(round(pin_V / 3.32 * 4096 + noise.gauss(0, noise_counts)), 0), 4095) for _ in range(conversions))
    def step(time_5us, sample):
        nonlocal running, periods_left, repeats_before
        if periods_left:
            periods_left -= 1
            return running
        running, periods_left = as_tuple(compare), (repeats_before if late_counter else compare.repeats) - 1
        repeats_before = compare.repeats
        if not STEP_MIN_TICKS <= compare.repeats * compare.period_ticks <= STEP_MAX_TICKS:
            raise ValueError(f"{compare.repeats} x {compare.period_ticks} ticks for one control step")
        if not sample:
            return running
        adc = AdcSample(counts(sample["isense_l"]), counts(sample["isense_l_ripple"]), counts(sample["isense_out"]), counts(sample["vsense_in"], 8), counts(sample["vsense_out"], 8))
        if request:
            limits.request(request(time_5us))
        return running if control.CONVERTER_Step(converter, control.nominal, adc, limits, compare) else None
    step.converter = converter
    return step


class Modulator(unittest.TestCase):
    def test_every_ratio_keeps_ratio_and_pulse_lengths(self):
        ratio = 0.01
        while ratio < 8.0:
            for period in (0, 1):
                high_a, low_b, *_ = modulate(ratio, period)
                if ratio < LOWEST_RATIO / 2:  # the pulse is skipped
                    self.assertEqual(high_a, 0)
                    continue
                self.assertAlmostEqual(high_a / (PERIOD_TICKS - low_b) / max(ratio, LOWEST_RATIO), 1, delta=2e-3, msg=f"ratio {ratio}")
                for high in (high_a, PERIOD_TICKS - low_b):
                    self.assertGreaterEqual(high, MIN_PULSE_TICKS)
                    self.assertLessEqual(high, PERIOD_TICKS)
                    self.assertTrue(high == PERIOD_TICKS or PERIOD_TICKS - high >= MIN_PULSE_TICKS, f"ratio {ratio}: short low pulse")
            ratio *= 1.001

    def test_frequency_keeps_the_peak_current(self):
        for vin_V, vout_V in ((80, 40), (40, 80), (80, 13), (51.2, 25.6), (51.2, 50), (13, 57)):
            for current_A in (-20, -12, 0, 5, 16, 20):
                ticks = control.MODULATOR_Period(2 * PERIOD_TICKS, vin_V, vout_V, current_A)
                low_V, high_V = sorted((vin_V, vout_V))
                peak_A = abs(current_A) + low_V * (1 - low_V / high_V) * ticks / 5440 / 15 / 2
                self.assertTrue(PERIOD_TICKS <= ticks <= 2 * PERIOD_TICKS)
                self.assertEqual(ticks % ADC_CLOCK_TICKS, 0)
                self.assertTrue(peak_A < 22.55 or ticks == PERIOD_TICKS, f"{vin_V} V to {vout_V} V at {current_A} A")
        self.assertEqual(control.MODULATOR_Period(2 * PERIOD_TICKS, 80, 40, 20), PERIOD_TICKS)
        self.assertEqual(control.MODULATOR_Period(2 * PERIOD_TICKS, 80, 40, 5), 2 * PERIOD_TICKS)
        self.assertEqual(control.MODULATOR_Period(2 * PERIOD_TICKS, math.nan, 40, 5), PERIOD_TICKS)

    def test_frequency_rises_at_once_and_falls_slowly(self):
        self.assertEqual(control.MODULATOR_Period(2 * PERIOD_TICKS, 80, 40, 20), PERIOD_TICKS)
        self.assertLess(control.MODULATOR_Period(PERIOD_TICKS, 80, 40, 0), PERIOD_TICKS * 1.01)

    def test_pulse_lengths_at_100_kHz(self):
        for ratio in (0.03, 0.3, 0.97, 1, 1.03, 3, 8):
            for period in (0, 1):
                high_a, low_b, *samples, ticks = modulate(ratio, period, 2 * PERIOD_TICKS)
                self.assertEqual(ticks, 2 * PERIOD_TICKS)
                self.assertLess(max(samples), ticks)
                for high in (high_a, ticks - low_b):
                    self.assertGreaterEqual(high, MIN_PULSE_TICKS)
                    self.assertTrue(high == ticks or ticks - high >= MIN_PULSE_TICKS)

    def test_both_bootstraps_are_refreshed(self):
        for ratio in (0.3, 0.97, 1.0, 1.03, 3.0):
            pulses = [modulate(ratio, period) for period in range(REFRESH_PERIODS)]
            for leg, low_ticks in (("A", [PERIOD_TICKS - high_a for high_a, *_ in pulses]), ("B", [low_b for _, low_b, *_ in pulses])):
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
    Reference: results of LTspice 26.2.1, 3.84 to 4 ms (hardware/docs/HARDWARE_v1.4.typ, "Operating points")."""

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
        self.assertAlmostEqual(ripple(signals, "vil#branch") / ripple_A, 1, delta=0.10)
        self.assertAlmostEqual((1.66 - average(signals, "isense_l")) / 0.05, average(signals, "vil#branch"), delta=0.05)

    def test_buck_80_to_48(self):
        self.check(80, 48, 20, 20.1, 12.36, il_A=19.99, ripple_A=7.82, vout_ref_V=47.99, high_off_a_s=3.1158e-6)

    def test_boost_24_to_48(self):
        self.check(24, 48, 10, 20.7, 20.5, il_A=20.52, ripple_A=5.06, vout_ref_V=47.77, high_on_b_s=2.65103e-6)

    def test_buck_80_to_13(self):
        self.check(80, 13, 20, 20.1, 3.3475, il_A=20.55, ripple_A=4.54, vout_ref_V=13.42, high_off_a_s=9.5053e-7)

    def test_boost_40_to_80(self):
        self.check(40, 80, 10, 20.7, 20.5, il_A=20.35, ripple_A=8.41, vout_ref_V=79.61, high_on_b_s=2.62489e-6)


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
            codes = control.TRIPS_Compute(control.nominal, limit_mV, 0)
            self.assertAlmostEqual(volt(codes.voltageIn), trip_V, delta=0.05)
            self.assertAlmostEqual(volt(codes.voltageOut), 2.0, delta=0.05)
            self.assertEqual(control.TRIPS_Compute(control.nominal, 0, limit_mV).voltageOut, codes.voltageIn)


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
    state = {"ratio": 0.95 * start, "sum_A": 0.0}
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
        "two 48 V batteries": (battery("vin", 51.2), battery("vout", 46), 51.2, 46, 57, 57, 0),
        "48 V battery is unplugged, motor turns": (battery("vin", 51.2, 1e-4), motor("vout", 40, 2), 51.2, 40, 57, 57, 0),
    }

    def run_wrong(self, setup, controller, periods, trips=True):
        source, load, vin_V, vout_V, vin_max_V, vout_max_V, il_A = setup
        codes = control.TRIPS_Compute(control.nominal, round(vin_max_V * 1000), round(vout_max_V * 1000)) if trips else None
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


class TimerEdgesOfTheHrtim(unittest.TestCase):
    """control/edges.c against the rules of the HRTIM: a compare value beyond the period does nothing, 0x60 is the lowest one."""
    DELAY = 0x100

    def levels(self, edges, before):
        """-> [(start tick, A high, B high)] of one period."""
        a, b = before
        result = [(0, a, b)]
        events = {}
        for name in ("riseA", "fallA", "riseB", "fallB"):
            tick = getattr(edges, name)
            self.assertGreaterEqual(tick, 0x60)
            self.assertNotEqual(tick, edges.period)  # would beat the period event
            if tick < edges.period:
                events.setdefault(tick, []).append(name)
        for tick, names in sorted(events.items()):
            self.assertFalse({"riseA", "fallA"} <= set(names) or {"riseB", "fallB"} <= set(names))
            a = "riseA" in names or a and "fallA" not in names
            b = "riseB" in names or b and "fallB" not in names
            result.append((tick, a, b))
        return result

    def test_legs_do_what_the_modulator_wants(self):
        """Changing between all modes, because a leg without an edge keeps the level from the period before."""
        draw, before = random.Random(1), (False, False)
        for index in range(5000):
            compare = PwmCompare()
            ticks = draw.choice((PERIOD_TICKS, 2 * PERIOD_TICKS, draw.randint(PERIOD_TICKS, 2 * PERIOD_TICKS)))
            self.assertTrue(control.MODULATOR_Compute(draw.choice((0.001, 0.05, 0.5, 0.97, 1, 1.03, 2, 7.9)), draw.uniform(-20, 20), ticks, index % 32 == 0, compare))
            edges = control.EDGES_Run(compare)
            self.assertEqual(edges.repetition, 1 if ticks < STEP_MIN_TICKS else 0)
            levels = self.levels(edges, before)
            self.assertEqual(self.levels(edges, levels[-1][1:])[1:], levels[1:])  # the same again
            before = levels[-1][1:]
            for tick in (self.DELAY, ticks - 1, *(max(t + self.DELAY + d, self.DELAY) for t in (compare.highOffA_ticks, compare.highOnB_ticks) for d in (-1, 0))):
                if tick < ticks:
                    _, a, b = [level for level in levels if level[0] <= tick][-1]
                    self.assertEqual((a, b), (tick - self.DELAY < compare.highOffA_ticks, tick - self.DELAY >= compare.highOnB_ticks))
            self.assertLess(max(edges.sample, edges.rippleSample), ticks)
            self.assertEqual((edges.sample % ADC_CLOCK_TICKS, edges.rippleSample % ADC_CLOCK_TICKS), (0, 0))

    def test_pulse_switches_only_its_fet(self):
        """Idle, pulse, idle, like target/board/app.c does it. The low side conducts while the reference is low. The HRTIM takes
        the dead time off the pulse."""
        dead_ticks = round(DEAD_TIME_s / PERIOD_s * PERIOD_TICKS)
        for fet, (leg, on) in enumerate(((1, True), (1, False), (2, True), (2, False))):
            for before, length_us in (((False, False), 0.5), ((True, True), 3.2)):
                idle, pulse = control.EDGES_Idle(fet), control.EDGES_Pulse(StartPulse(fet, length_us))
                rest = self.levels(idle, before)[-1][1:]
                on_ticks, levels = 0, self.levels(pulse, rest)
                self.assertNotEqual(levels[0][leg], on)
                for (start, *level), (end, *_) in zip(levels, levels[1:] + [(PERIOD_TICKS,)]):
                    on_ticks += (end - start) * (level[leg - 1] == on)
                self.assertAlmostEqual(on_ticks, length_us * 5440 + dead_ticks, delta=2)
                for level in self.levels(idle, levels[-1][1:]):
                    self.assertNotEqual(level[leg], on)
                self.assertGreater(pulse.sample, on_ticks)
                self.assertEqual([ticks % ADC_CLOCK_TICKS for ticks in (pulse.period, pulse.sample, pulse.rippleSample)], [0, 0, 0])
                self.assertLess(pulse.rippleSample, PERIOD_TICKS - 2176)  # 0.4 us for the conversion


class TemperatureLimits(unittest.TestCase):
    """control/temperature.c"""
    CALIBRATION = McuCalibration(1040, 1385)
    COOL = 2048  # 25 C
    MCU_30_C = round(1040 * 3.0 / 3.32)

    def share(self, *samples):
        temperatures = Temperatures()
        for sample in samples:
            control.TEMPERATURE_Update(temperatures, TemperatureSample(*sample), self.CALIBRATION)
        return control.TEMPERATURE_CurrentShare(temperatures), temperatures

    @staticmethod
    def ntc(celsius):
        """The formula of hardware/docs/HARDWARE_v1.4.typ, solved for the counts."""
        resistance_kohm = 10 * math.exp(3380 * (1 / (celsius + 273.15) - 1 / 298.15))
        return round(4096 * resistance_kohm / (resistance_kohm + 10))

    def test_sensors_read_right(self):
        for celsius in (-30, 0, 25, 60, 85, 100, 120):
            _, temperatures = self.share((self.ntc(celsius), self.ntc(celsius + 5), self.MCU_30_C))
            self.assertAlmostEqual(temperatures.fetA_C, celsius, delta=0.3)
            self.assertAlmostEqual(temperatures.fetB_C, celsius + 5, delta=0.3)
            self.assertAlmostEqual(temperatures.mcu_C, 30, delta=0.3)

    def test_heat_reduces_the_current_and_then_switches_off(self):
        for leg in (0, 1):
            for celsius, expected in ((25, 1), (79, 1), (90, 0.5), (99, 0.05), (101, 0), (150, 0)):
                sample = [self.COOL, self.COOL, self.MCU_30_C]
                sample[leg] = self.ntc(celsius)
                self.assertAlmostEqual(self.share(sample)[0], expected, delta=0.03)
        for celsius, expected in ((74, 1), (80, 0.5), (86, 0)):
            counts = round((1040 + 3.45 * (celsius - 30)) * 3.0 / 3.32)
            self.assertAlmostEqual(self.share((self.COOL, self.COOL, counts))[0], expected, delta=0.05)

    def test_broken_sensor_switches_off(self):
        """An open NTC reads very cold, so cold must not count as good."""
        for broken in ((0, self.COOL, self.MCU_30_C), (1, self.COOL, self.MCU_30_C), (4095, self.COOL, self.MCU_30_C),
                       (self.COOL, 0, self.MCU_30_C), (self.COOL, 4095, self.MCU_30_C), (self.COOL, self.COOL, 0), (self.COOL, self.COOL, 4095)):
            self.assertEqual(self.share(broken)[0], 0, broken)
        self.assertEqual(control.TEMPERATURE_CurrentShare(Temperatures()), 0)

    def test_empty_calibration_switches_off(self):
        for value in (0, 0xFFFF):
            temperatures = Temperatures()
            control.TEMPERATURE_Update(temperatures, TemperatureSample(self.COOL, self.COOL, self.MCU_30_C), McuCalibration(value, value))
            self.assertEqual(control.TEMPERATURE_CurrentShare(temperatures), 0)

    def test_single_wrong_sample_does_nothing(self):
        good = (self.COOL, self.COOL, self.MCU_30_C)
        for wrong in ((0, 0, 0), (4095, 4095, self.MCU_30_C)):
            self.assertEqual(self.share(*[good] * 5, wrong)[0], 1)


class ShortedFetBeforeTheStart(unittest.TestCase):
    """control/start_test.c switches on one FET at a time and looks at the inductor current."""
    GATES = ("ha", "la", "hb", "lb", "both low", None)
    SLOT_PERIODS = 4
    SHORTEST_us = 0.5
    RUNNING, PASSED, FAILED = range(3)
    HEALTHY = "\n* healthy"

    def result(self, vin_V, vout_V, failed=HEALTHY):
        """-> result and the pulses given. A battery on each port, or an empty output."""
        test, pulse, state = StartTest(), StartPulse(5), {"result": self.RUNNING, "pulse_A": 0.0}
        pulses = []
        def compare(period, sample):
            phase = period % self.SLOT_PERIODS
            current_A = (1.66 - sample["isense_l"]) / 0.05 if sample else 0.0
            if phase == 1:
                state["pulse_A"] = current_A
            if phase == 0 and period and state["result"] == self.RUNNING:
                state["result"] = control.START_TEST_Step(test, state["pulse_A"], current_A, sample["in"], sample["out"], pulse)
                if state["result"] == self.RUNNING and self.GATES[pulse.fet]:
                    pulses.append(self.GATES[pulse.fet])
                    if pulses[-1] == "both low":
                        return 0, PERIOD_TICKS, PERIOD_TICKS // 2, PERIOD_TICKS // 2, PERIOD_TICKS
                    return single_pulse(pulses[-1], pulse.length_us * 1e-6)
            return single_pulse(None)
        load = battery("vout", vout_V) if vout_V > 1 else resistor(100)
        stage.run(compare, battery("vin", vin_V), load + failed, vin_V, vout_V, 90, 90)
        return state["result"], pulses

    def test_healthy_board_passes(self):
        for vin_V, vout_V in ((51.2, 25.6), (25.6, 51.2), (51.2, 50), (50, 51.2), (78, 13), (13, 78), (78, 0.1), (13, 0.1)):
            with self.subTest(vin_V=vin_V, vout_V=vout_V):
                result, pulses = self.result(vin_V, vout_V)
                self.assertEqual(result, self.PASSED)
                self.assertEqual((sorted(pulses[:2]), pulses[2], sorted(pulses[3:])), (["la", "lb"], "both low", ["ha", "hb"]))

    def test_every_shorted_fet_is_found(self):
        fets = {"Q201": "in vsa", "Q202": "vsa 0", "Q203": "out vsb", "Q204": "vsb 0"}
        for vin_V, vout_V in ((51.2, 25.6), (25.6, 51.2), (51.2, 50), (78, 13), (13, 78)):
            for name, nodes in fets.items():
                with self.subTest(vin_V=vin_V, vout_V=vout_V, shorted=name):
                    self.assertEqual(self.result(vin_V, vout_V, shorted_fet(nodes))[0], self.FAILED)

    def test_shorted_high_side_is_found_without_shorting_a_bank(self):
        """The low side of the same leg must not be switched on. Nearly equal voltages leave it open which leg is safe."""
        for vin_V, vout_V in ((51.2, 25.6), (25.6, 51.2)):
            for nodes, low_side in (("in vsa", "la"), ("out vsb", "lb")):
                with self.subTest(vin_V=vin_V, shorted=nodes):
                    self.assertNotIn(low_side, self.result(vin_V, vout_V, shorted_fet(nodes))[1])

    def test_shorted_high_side_that_charged_the_other_port(self):
        """An unconnected port then sits one diode drop below the other one, and no current gives the short away."""
        for vin_V, vout_V, low_side in ((51.2, 50.5, "la"), (50.5, 51.2, "lb")):
            pulse = StartPulse()
            self.assertEqual(control.START_TEST_Step(StartTest(), 0, 0, vin_V, vout_V, pulse), self.RUNNING)
            self.assertNotEqual(self.GATES[pulse.fet], low_side)

    def test_pulse_is_short_at_high_voltage(self):
        """It is how long a capacitor bank is shorted when the other FET of the leg is defective."""
        pulse = StartPulse()
        control.START_TEST_Step(StartTest(), 0, 0, 80, 79, pulse)
        self.assertAlmostEqual(pulse.length_us, self.SHORTEST_us, delta=0.02)

    def test_not_a_number_fails(self):
        self.assertEqual(control.START_TEST_Step(StartTest(), math.nan, 0, 50, 25, StartPulse()), self.FAILED)
        self.assertEqual(control.START_TEST_Step(StartTest(), 0, math.nan, 50, 25, StartPulse()), self.FAILED)


def forward(_):
    return 20


def reverse(_):
    return -20


def broken(pin, value, from_s=6e-4):
    """The pin shows value(true, last good) from from_s on. ADC and trip both see it."""
    good = {}
    def tamper(sample):
        if sample["time"] >= from_s:
            sample[pin] = value(sample[pin], good.setdefault(pin, sample[pin]))
    return tamper


class TwoWayFlow(unittest.TestCase):
    """The current controller with something that can push back on both ports. Limits 57 V, 29 V on a 24 V battery, 80 V above 57 V."""
    PAIRS = ((51.2, 25.6), (25.6, 51.2), (51.2, 50.0))

    def flow(self, source, load, vin_V, vout_V, request, periods, tamper=None, adc_glitch=None, vout_min_V=12.5, current_A=25,
             off=False, start_ticks=PERIOD_TICKS, noise_counts=0, late_counter=False, stopped=range(0)):
        """off: False = must keep running, True = must switch off, None = either.
        stopped: in these periods the control loop does not run. The timers repeat the last values until the watchdog resets the chip."""
        vin_max_V, vout_max_V = (29 if voltage_V == 25.6 else 57 if voltage_V < 57 else 80 for voltage_V in (vin_V, vout_V))
        controller = current_controller(PortLimits(12.5, vin_max_V, vout_min_V, vout_max_V, 20), request, vout_V / vin_V, start_ticks, noise_counts, late_counter)
        last = None
        def compare(period, sample):
            nonlocal last
            if period in stopped:
                return last if period - stopped.start < WATCHDOG_PERIODS else None
            if adc_glitch and sample and period % 50 == 49:
                sample = {**sample, adc_glitch[0]: adc_glitch[1]}
            last = controller(period, sample)
            return last
        codes = control.TRIPS_Compute(control.nominal, vin_max_V * 1000, vout_max_V * 1000)
        signals = stage.run(compare, source, load, vin_V, vout_V, periods, periods, trips=codes, tamper=tamper)
        if off is not None:
            self.assertEqual(stage.trip is not None, off, f"switched off by {stage.trip}")
        self.assertLess(max(signals["in"]), vin_max_V + 3)
        self.assertLess(max(signals["out"]), vout_max_V + 3)
        self.assertLess(max(map(abs, signals["vil#branch"])), current_A)
        return signals

    def mean_current(self, signals, first, last):
        window = [(time, il) for time, il in zip(signals["time"], signals["vil#branch"]) if first * PERIOD_s <= time < last * PERIOD_s]
        return average({"time": [t for t, _ in window], "il": [il for _, il in window]}, "il")

    def test_batteries_back_and_forth(self):
        for vin_V, vout_V in self.PAIRS:
            with self.subTest(vin_V=vin_V, vout_V=vout_V):
                output_A = 15 / max(vout_V / vin_V, 1)  # 15 A in the inductor, a little more as the port voltages move
                signals = self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V,
                                    lambda period: output_A if period // 200 % 2 == 0 else -output_A, 600)
                for phase, wanted_A in enumerate((15, -15, 15)):
                    self.assertAlmostEqual(self.mean_current(signals, 200 * phase + 160, 200 * phase + 200), wanted_A, delta=0.8)

    def test_back_and_forth_between_nearly_equal_voltages(self):
        """The dead time took the few volts that the loop asked for, the current stood still at 0, and that looked like a dead sensor."""
        for vin_V, vout_V, request_A, noise_counts in ((78, 78, 20, 0), (78, 78, -12, 10), (78, 77.1, 20, 0), (70, 70, 5, 0)):
            with self.subTest(vin_V=vin_V, vout_V=vout_V, request_A=request_A):
                self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V,
                          lambda period: request_A if period // 100 % 2 == 0 else -request_A, 400, noise_counts=noise_counts)

    def test_no_gap_where_the_second_leg_starts_to_switch(self):
        """Two switching legs lose the dead time twice. No duty gave 5 to 30 A at 78 V, and the current swung by 5 A."""
        for vin_V, vout_V, request_A in ((78, 78, 10), (78, 77.5, 20), (51.2, 51, 10)):
            with self.subTest(vin_V=vin_V, vout_V=vout_V, request_A=request_A):
                signals = self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, lambda _: request_A, 300)
                means = [self.mean_current(signals, period, period + 6) for period in range(160, 300, 6)]
                self.assertLess(max(means) - min(means), 1.5)

    def test_output_gets_the_requested_current(self):
        """Also when it steps up and the inductor carries more. Never more than 20 A there."""
        for vin_V, vout_V, request_A, output_A in ((51.2, 25.6, 9, 9), (25.6, 51.2, 9, 9), (25.6, 51.2, -5, -5), (40, 78, 5, 5), (25.6, 51.2, 20, 9.7)):
            with self.subTest(vin_V=vin_V, vout_V=vout_V, request_A=request_A):
                signals = self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, lambda _: request_A, 800)
                late = [(time, (1.66 - pin_V) / 0.05) for time, pin_V in zip(signals["time"], signals["isense_out"]) if time > 600 * PERIOD_s]
                self.assertAlmostEqual(average({"time": [t for t, _ in late], "A": [a for _, a in late]}, "A"), output_A, delta=0.15)
                self.assertLess(abs(self.mean_current(signals, 600, 800)), 20.3)

    def test_nonsense_voltages_ask_for_no_more_than_the_limit(self):
        for voltage_in_V, voltage_out_V in ((0, 0), (0, 25), (-1, 25), (50, 0), (math.nan, 25), (50, math.nan)):
            for request_A in (0, 5, -5):
                with self.subTest(voltage_in_V=voltage_in_V, voltage_out_V=voltage_out_V, request_A=request_A):
                    loop, sensors = CurrentLoop(), Sensors(voltageIn_V=voltage_in_V, voltageOut_V=voltage_out_V)
                    control.CURRENT_LOOP_Step(loop, sensors, PortLimits(12.5, 57, 12.5, 57, 20).request(request_A), PERIOD_TICKS)
                    self.assertLessEqual(abs(loop.target_A), 0.51)
                    self.assertGreaterEqual(loop.target_A * request_A, 0)

    def test_battery_voltages_cross_under_load(self):
        for request in (forward, reverse):
            with self.subTest(request=request.__name__):
                self.flow(battery("vin", "pwl(0 40 5e-4 40 1.5e-3 55 2e-3 55 3e-3 40)"), battery("vout", 50), 40, 50, request, 700,
                          current_A=25.5)  # 15 V/ms: the current runs 2 A ahead of the loop

    def test_either_battery_unplugged_in_either_direction(self):
        for vin_V, vout_V in self.PAIRS[:2]:
            for request in (forward, reverse):
                for port in ("vin", "vout"):
                    with self.subTest(vin_V=vin_V, request=request.__name__, unplugged=port):
                        self.flow(battery("vin", vin_V, 1e-3 if port == "vin" else None),
                                  battery("vout", vout_V, 1e-3 if port == "vout" else None), vin_V, vout_V, request, 500)

    def test_noise_does_not_switch_off_when_the_battery_is_pulled(self):
        for vin_V, vout_V in self.PAIRS[:2]:
            with self.subTest(vin_V=vin_V):
                self.flow(battery("vin", vin_V), battery("vout", vout_V, 1e-3), vin_V, vout_V, reverse, 500, noise_counts=8)

    def test_divider_error_does_not_switch_off(self):
        """2 % between both dividers, as with uncalibrated 1 % resistors. Hardest with nearly equal voltages."""
        def two_percent_high(sample):
            sample["vsense_in"] *= 1.02
        self.flow(battery("vin", 51.2), battery("vout", 50), 51.2, 50, forward, 400, tamper=two_percent_high)

    def test_control_loop_stops_when_the_battery_is_pulled(self):
        for vin_V, vout_V in self.PAIRS[:2]:
            for request, port in ((forward, "vout"), (reverse, "vin")):
                for periods, off in ((2, False), (20, False), (1000, True)):
                    with self.subTest(vin_V=vin_V, unplugged=port, stopped_us=5 * periods):
                        self.flow(battery("vin", vin_V, 1e-3 if port == "vin" else None),
                                  battery("vout", vout_V, 1e-3 if port == "vout" else None), vin_V, vout_V, request, 600,
                                  off=off, stopped=range(200, 200 + periods))

    def test_control_loop_stops_and_a_battery_voltage_rises(self):
        """1 V more between two batteries drives the current up without end. The trip has to come before the watchdog."""
        for rising, port in (("pwl(0 51.2 1e-3 51.2 1.01e-3 52.2)", "vin"), ("pwl(0 50 1e-3 50 1.01e-3 51)", "vout")):
            with self.subTest(rising=port):
                request = forward if port == "vin" else reverse
                self.flow(battery("vin", rising if port == "vin" else 51.2), battery("vout", rising if port == "vout" else 50), 51.2, 50,
                          request, 400, off=True, current_A=30, stopped=range(200, 400))
                self.assertIn(stage.trip[0], ("currentForward", "currentReverse"))

    def test_bootstraps_are_refreshed_in_time(self):
        """In buck and boost, at 200 and at 100 kHz: no high side stays on for more than 330 us."""
        for vin_V, vout_V in self.PAIRS[:2]:
            for request_A in (20, 2):
                self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, lambda _: request_A, 400)
                since_a = since_b = longest = 0
                for high_off_a, high_on_b, _, _, ticks in stage._compares:
                    since_a = 0 if high_off_a < ticks else since_a + ticks
                    since_b = 0 if high_on_b > 0 else since_b + ticks
                    longest = max(longest, since_a, since_b)
                self.assertLess(longest / 5440, 330, f"{vin_V} V to {vout_V} V, {request_A} A")

    def test_repetition_counter_that_reacts_late_does_no_harm(self):
        for port in ("vin", "vout"):
            with self.subTest(unplugged=port):
                self.flow(battery("vin", 51.2, 1e-3 if port == "vin" else None), battery("vout", 25.6, 1e-3 if port == "vout" else None),
                          51.2, 25.6, forward, 500, late_counter=True)

    def test_battery_reconnects_after_the_bms_cut_it_off(self):
        self.flow(battery("vin", 25.6), battery("vout", 51.2, 1e-3, 2.2e-3), 25.6, 51.2, forward, 600)
        self.flow(battery("vin", 51.2, 1e-3, 2.2e-3), battery("vout", 25.6), 51.2, 25.6, reverse, 600)

    def test_short_circuit_on_either_port(self):
        for request in (forward, reverse):
            for port in ("vin", "vout"):
                with self.subTest(request=request.__name__, shorted=port):
                    source, load = battery("vin", 51.2), battery("vout", 25.6)
                    if port == "vin":
                        source += short("vin", 1e-3)
                    else:
                        load += short("vout", 1e-3)
                    self.flow(source, load, 51.2, 25.6, request, 300, current_A=30, off=True)

    def test_dead_short_at_78_V(self):
        for vin_V, vout_V in ((78, 40), (40, 78), (78, 75)):
            for request in (forward, reverse):
                for port in ("vin", "vout"):
                    with self.subTest(vin_V=vin_V, vout_V=vout_V, request=request.__name__, shorted=port):
                        ends = {"vin": battery("vin", vin_V), "vout": battery("vout", vout_V)}
                        ends[port] += short(port, 8e-4, 0.002)
                        self.flow(ends["vin"], ends["vout"], vin_V, vout_V, request, 220, current_A=30, off=True)

    def test_noise_does_not_switch_off_and_hides_no_fault(self):
        """5 counts rms are 4 mV at the pin. With a single conversion per voltage this switched off."""
        for vin_V, vout_V in ((78, 40), (25.6, 51.2)):
            for stuck in (False, True):
                with self.subTest(vin_V=vin_V, stuck=stuck):
                    tamper = broken("isense_l", lambda now, good: good, 8e-4) if stuck else None
                    self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, lambda _: 20, 220, tamper=tamper, current_A=30,
                              off=stuck, noise_counts=5)

    def test_a_second_of_noise_does_not_switch_off(self):
        """The checks of the sensors alone, 200000 steps. 10 counts rms are 0.16 A. The output sensor is 3 A off, the ripple is 15 %
        smaller than calculated. Once 17 ms were enough at 78 to 40 V."""
        noise = random.Random(1)
        def counts(scale, value, gain=1):
            return round((value - scale.atZero) / scale.perCount + noise.gauss(0, 10 * gain))
        for vin_V, vout_V in ((78, 40), (44, 51.2)):
            with self.subTest(vin_V=vin_V):
                ratio, scales, sensors = vout_V / vin_V, control.nominal, Sensors()
                delivered = min(1, 1 / ratio)
                ripple_A = 0.85 * (vin_V * (1 - delivered) if ratio > 1 else (vin_V - vout_V) * ratio) / 12 - 0.06
                for _ in range(200000):
                    sample = AdcSample(counts(scales.currentL, 8), counts(scales.currentL, 8 - ripple_A), counts(scales.currentOut, 8 * delivered - 3),
                                       counts(scales.voltageIn, vin_V, 8 ** 0.5), counts(scales.voltageOut, vout_V, 8 ** 0.5))
                    if not control.SENSORS_Update(sensors, scales, sample, ratio, PERIOD_TICKS):
                        break
                self.assertFalse(sensors.failed)

    def test_faults_at_100_kHz(self):
        """Light load, so the frequency has already dropped when it happens."""
        for vin_V, vout_V in ((78, 40), (40, 78)):
            for request_A in (8, -8):
                for fault in ("vin", "vout", "isense_l"):
                    with self.subTest(vin_V=vin_V, request_A=request_A, fault=fault):
                        ends = {"vin": battery("vin", vin_V), "vout": battery("vout", vout_V)}
                        tamper = None
                        if fault in ends:
                            ends[fault] += short(fault, 8e-4, 0.002)
                        else:
                            tamper = broken("isense_l", lambda now, good: good, 8e-4)
                        self.flow(ends["vin"], ends["vout"], vin_V, vout_V, lambda _: request_A, 220, tamper=tamper, current_A=30, off=True,
                                  start_ticks=2 * PERIOD_TICKS)

    def test_output_shorted_before_the_start_is_held_at_20_A(self):
        signals = self.flow(battery("vin", 78), resistor(0.01), 78, 0.1, forward, 300, vout_min_V=0)
        self.assertAlmostEqual(self.mean_current(signals, 200, 300), 20, delta=0.5)

    def test_motor_drives_and_brakes(self):
        drive_brake = lambda period: 20 if period < 400 else -20
        signals = self.flow(battery("vin", 51.2), motor("vout", 30, 0.02), 51.2, 30, drive_brake, 800)
        self.assertAlmostEqual(self.mean_current(signals, 340, 400), 20, delta=0.5)
        self.assertAlmostEqual(self.mean_current(signals, 740, 800), -20, delta=0.5)
        self.flow(motor("vin", 30, 0.02), battery("vout", 51.2), 30, 51.2, lambda period: -drive_brake(period), 800)

    def test_battery_cut_off_while_the_motor_brakes(self):
        self.flow(battery("vin", 51.2, 1e-3), motor("vout", 45, 2), 51.2, 45, reverse, 800)
        self.flow(motor("vin", 45, 2), battery("vout", 51.2, 1e-3), 45, 51.2, forward, 800)

    def test_blocked_motor_gets_20_A(self):
        signals = self.flow(battery("vin", 51.2), motor("vout", 0, 2), 51.2, 0.1, forward, 500, vout_min_V=0)
        self.assertAlmostEqual(self.mean_current(signals, 400, 500), 20, delta=0.5)

    def test_motor_too_fast_downhill_leaves_the_battery_alone(self):
        """The motor port follows the motor, no firmware can stop that. The battery port must not."""
        codes = control.TRIPS_Compute(control.nominal, 57000, 57000)
        controller = current_controller(PortLimits(12.5, 57, 12.5, 57, 20), reverse, 45 / 51.2)
        signals = stage.run(controller, battery("vin", 51.2), turned_motor("vout", "pwl(0 45 5e-4 45 2.5e-3 75)"), 51.2, 45, 600, 600, trips=codes)
        self.assertEqual(stage.trip[0], "voltageOut")
        self.assertLess(max(signals["in"]), 53)

    def test_one_bad_adc_sample_changes_nothing(self):
        for pin in ("isense_l", "vsense_in", "vsense_out"):
            for volt in (0, 3.3):
                with self.subTest(pin=pin, volt=volt):
                    self.flow(battery("vin", 25.6), battery("vout", 51.2), 25.6, 51.2, forward, 250, adc_glitch=(pin, volt))

    def test_broken_sensor_switches_off(self):
        """The trip on that pin is blind as well."""
        faults = {"0 V": lambda now, good: 0.0, "zero current": lambda now, good: 1.66, "stuck": lambda now, good: good}
        cases = [("isense_l", "zero current"), ("isense_l", "stuck"), ("isense_out", "zero current"), ("vsense_in", "0 V"), ("vsense_out", "0 V")]
        for vin_V, vout_V in self.PAIRS[:2]:
            for request in (forward, reverse):
                for pin, fault in cases:
                    with self.subTest(vin_V=vin_V, request=request.__name__, pin=pin, fault=fault):
                        self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, request, 240,
                                  tamper=broken(pin, faults[fault]), current_A=40, off=True)

    def test_current_sensor_sticks_between_nearly_equal_voltages(self):
        """Hardly any ripple shows it there, and the trip uses the same sensor. It was up to 72 A before the loop noticed that
        the current does not answer."""
        for vin_V, vout_V, request_A, at_s, noise_counts in ((51.2, 50, 20, 3.51e-4, 0), (14, 13.8, 20, 2.24e-4, 0), (25.6, 27.2, 12, 1.78e-4, 0),
                                                             (77, 77, 20, 3.32e-4, 10)):  # noise is no answer
            with self.subTest(vin_V=vin_V, vout_V=vout_V):
                tamper = broken("isense_l", lambda now, good: good, at_s)
                self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, lambda _: request_A, 300, tamper=tamper,
                          current_A=45, off=True, noise_counts=noise_counts)

    def test_voltage_sensor_sticks_and_then_the_battery_is_pulled(self):
        stuck = lambda now, good: good
        self.flow(battery("vin", 25.6), battery("vout", 51.2, 1.2e-3), 25.6, 51.2, forward, 700, tamper=broken("vsense_out", stuck), off=True)
        self.flow(battery("vin", 51.2, 1.2e-3), battery("vout", 25.6), 51.2, 25.6, reverse, 700, tamper=broken("vsense_in", stuck), off=True)

    def test_current_sensor_dead_from_the_start(self):
        self.flow(battery("vin", 51.2), battery("vout", 25.6), 51.2, 25.6, reverse, 100, tamper=broken("isense_l", lambda *_: 1.66, 0), off=True)

    def test_current_sensor_reads_10_A_low_from_the_start(self):
        self.flow(battery("vin", 25.6), battery("vout", 51.2), 25.6, 51.2, reverse, 200, tamper=broken("isense_l", lambda now, _: now - 0.5, 0),
                  current_A=10, off=True)

    def test_current_sensor_drifts_away_while_running(self):
        """Too slow for the checks of single steps. It once ran on with up to 7.5 A of error."""
        for vin_V, vout_V, request_A, low_A in ((51.2, 25.6, 20, 4), (51.2, 25.6, -20, 4), (78, 78, 20, 6), (51.2, 25.6, 20, -5)):  # < 0: reads too much
            with self.subTest(vin_V=vin_V, request_A=request_A, low_A=low_A):
                def drift(sample):
                    sample["isense_l"] += math.copysign(0.05, request_A) * low_A * min(max(sample["time"] - 6e-4, 0) / 2e-4, 1)
                self.flow(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, lambda _: request_A, 1000, tamper=drift,
                          current_A=33, off=True)

    def test_port_settles_exactly_at_its_limit(self):
        """The noise matters: with an integral that only noise can push down, it was 1 V too low."""
        for name, source, sink, vin_V, vout_V, request, port, limit_V in (
                ("output, 18 A", battery("vin", 51.2), switched_load("vout", 1.7), 51.2, 28, forward, "out", 29),
                ("output, boost", battery("vin", 25.6), switched_load("vout", 20), 25.6, 56, forward, "out", 57),
                ("input, reverse", switched_load("vin", 15), battery("vout", 25.6), 56, 25.6, reverse, "in", 57),
                ("weak source", weak_supply(18, 0.5), battery("vout", 25.6), 18, 25.6, forward, "in", 12.5),
                ("weak source, boost to 51 V", weak_supply(18, 0.5), battery("vout", 51.2), 18, 51.2, lambda _: 4, "in", 12.5)):
            with self.subTest(name):
                limits = PortLimits(12.5, 57, 12.5, 29 if vout_V < 30 else 57, 20)
                signals = stage.run(current_controller(limits, request, vout_V / vin_V, noise_counts=3), source, sink, vin_V, vout_V, 1600, 1600)
                late = [(time, voltage) for time, voltage in zip(signals["time"], signals[port]) if time > 1400 * PERIOD_s]
                self.assertAlmostEqual(average({"time": [t for t, _ in late], "v": [v for _, v in late]}, "v"), limit_V, delta=0.1)

    def test_load_is_disconnected_at_the_limit(self):
        """The voltage must stay below its trip, 2 V above the limit, and the falling current must not look like a broken sensor.
        Hardest with a large inductance and small capacitors: here 25 % more and 20 % less."""
        netlist = power_stage.NETLIST.replace("V(flux) / 750", "V(flux) / 937").replace(" 1320u ", " 1056u ").replace(" 400u ", " 320u ")
        with unittest.mock.patch.object(power_stage, "NETLIST", netlist):
            for name, source, sink, vin_V, vout_V, request, port in (
                    ("forward", battery("vin", 51.2), switched_load("vout", 1.53, 4e-3), 51.2, 28.5, forward, "out"),
                    ("reverse", switched_load("vin", 1.53, 4e-3), battery("vout", 51.2), 28.5, 51.2, reverse, "in")):
                with self.subTest(name):
                    vin_max_V, vout_max_V = (57, 29) if port == "out" else (29, 57)
                    controller = current_controller(PortLimits(12.5, vin_max_V, 12.5, vout_max_V, 20), request, vout_V / vin_V)
                    codes = control.TRIPS_Compute(control.nominal, vin_max_V * 1000, vout_max_V * 1000)
                    signals = stage.run(controller, source, sink, vin_V, vout_V, 1000, 1000, trips=codes)
                    self.assertIsNone(stage.trip)
                    self.assertGreater(max(signals[port]), 30)  # it was at the limit, with nearly full current

    def test_smaller_request_does_not_make_the_current_jump(self):
        for later_A in (5, -5, 0):
            with self.subTest(later_A=later_A):
                loop, limits, previous_A = CurrentLoop(), PortLimits(12.5, 57, 12.5, 29, 20), 0
                for step in range(400):
                    sensors = Sensors(currentL_A=loop.target_A, voltageIn_V=50, voltageOut_V=25)
                    control.CURRENT_LOOP_Step(loop, sensors, limits.request(20 if step < 200 else later_A), PERIOD_TICKS)
                    self.assertLessEqual(abs(loop.target_A - previous_A), 0.51)  # two periods per step
                    previous_A = loop.target_A
                self.assertAlmostEqual(loop.target_A, later_A, places=3)

    def test_integral_of_one_port_does_not_act_on_the_other(self):
        """After full current at the output limit the direction changes, and the input is close to its limit as well."""
        loop, limits = CurrentLoop(), PortLimits(12.5, 57, 12.5, 29, 20)
        def step(request_A, voltage_in_V, voltage_out_V):
            sensors = Sensors(currentL_A=loop.target_A, voltageIn_V=voltage_in_V, voltageOut_V=voltage_out_V)
            control.CURRENT_LOOP_Step(loop, sensors, limits.request(request_A), PERIOD_TICKS)
        for _ in range(3000):
            step(20, 50, 28.5)
        self.assertGreater(loop.target_A, 15)
        for _ in range(200):
            step(-20, 56.9, 28)
            self.assertGreater(loop.target_A, -3)

    def test_limit_that_is_not_a_number_allows_no_current(self):
        for name, _ in PortLimits._fields_[:4]:
            with self.subTest(limit=name):
                loop, sensors = CurrentLoop(), Sensors(currentL_A=0, voltageIn_V=50, voltageOut_V=25)
                limits = PortLimits(12.5, 57, 12.5, 29, 20)
                setattr(limits, name, math.nan)
                for request_A in (20, -20):
                    if (request_A > 0) == (name in ("voltageOutMax_V", "voltageInMin_V")):
                        control.CURRENT_LOOP_Step(loop, sensors, limits.request(request_A), PERIOD_TICKS)
                        self.assertEqual(loop.target_A, 0)



class BothWays(unittest.TestCase):
    """Nobody says where the power goes, the voltages decide. Input: a battery. Output: a motor that the road turns, held at 48 V."""
    CURRENT_OUT, CURRENT_IN, VOLTAGE_OUT, IN_LOW, REVERSE_OUT, REVERSE_IN, OUT_LOW, IN_FULL = range(8)

    def run_with(self, source, load, vin_V=51.2, vout_V=47.5, periods=1200, off=False, **changes):
        """Returns voltages and currents over the last 200 periods, and the limit that is in control at the end."""
        limits = PortLimits(12.5, 57, 12.5, 48, 20, currentOutMin_A=-15, currentOutMax_A=15)
        for name, value in changes.items():
            setattr(limits, name, value)
        controller = current_controller(limits, None, vout_V / vin_V, noise_counts=2)
        codes = control.TRIPS_Compute(control.nominal, round(limits.voltageInMax_V * 1000), round(limits.voltageOutMax_V * 1000))
        self.signals = stage.run(controller, source, load, vin_V, vout_V, periods, periods, trips=codes)
        self.assertEqual(stage.trip is not None, off, stage.trip)
        self.assertLess(max(map(abs, self.signals["vil#branch"])), 26)
        return self.window(periods - 200, periods), controller.converter.loop.limit

    def window(self, first, last):
        chosen = [i for i, time in enumerate(self.signals["time"]) if first * PERIOD_s <= time < last * PERIOD_s]
        part = {name: [values[i] for i in chosen] for name, values in self.signals.items()}
        voltage_in_V, voltage_out_V, current_A = (average(part, name) for name in ("in", "out", "vil#branch"))
        return {"in_V": voltage_in_V, "out_V": voltage_out_V, "out_A": (1.66 - average(part, "isense_out")) / 0.05,
                "in_A": current_A * min(voltage_out_V / voltage_in_V, 1)}

    def test_motor_drives_and_brakes_by_itself(self):
        """At 47 V of the motor it drives with 10 A, at 49 V it brakes with 10 A, and back."""
        late, limit = self.run_with(battery("vin", 51.2), turned_motor("vout", "pwl(0 47 10e-3 47 12e-3 49 20e-3 49 22e-3 47)"), periods=6000)
        for part, out_A in ((self.window(1800, 2000), 10), (self.window(3800, 4000), -10), (late, 10)):
            self.assertAlmostEqual(part["out_A"], out_A, delta=1.5)  # the last 10 % take 10 ms
            self.assertAlmostEqual(part["out_V"], 48, delta=0.15)
        self.assertEqual(limit, self.VOLTAGE_OUT)

    def test_every_limit_holds(self):
        fast, slow = turned_motor("vout", 49.5), turned_motor("vout", 46)  # would brake with 15 A, drive with 20 A
        for name, load, changes, what, value, limit in (
                ("output, brake", fast, {"currentOutMin_A": -5}, "out_A", -5, self.REVERSE_OUT),
                ("input, brake", fast, {"currentInMin_A": -4}, "in_A", -4, self.REVERSE_IN),
                ("input battery is full", fast, {"voltageInMax_V": 51.3}, "in_V", 51.3, self.IN_FULL),
                ("output, drive", slow, {"currentOutMax_A": 5}, "out_A", 5, self.CURRENT_OUT),
                ("input, drive", slow, {"currentInMax_A": 4}, "in_A", 4, self.CURRENT_IN),
                ("input battery is empty", slow, {"voltageInMin_V": 51.1}, "in_V", 51.1, self.IN_LOW),
                ("no way back", turned_motor("vout", "pwl(0 48 4e-3 49.5)"), {"currentOutMin_A": 0}, "out_A", 0, self.VOLTAGE_OUT)):
            with self.subTest(name):
                late, found = self.run_with(battery("vin", 51.2), load, vout_V=48, periods=2400, **changes)
                self.assertAlmostEqual(late[what], value, delta=0.05 if what == "in_V" else 0.4)
                self.assertEqual(found, limit)

    def settled(self, vin_V, vout_V, limits, loop=None, steps=400):
        """The inductor current that the loop asks for when the voltages do not move."""
        loop, sensors = loop or CurrentLoop(), Sensors(voltageIn_V=vin_V, voltageOut_V=vout_V)
        for _ in range(steps):
            sensors.currentL_A = loop.target_A
            control.CURRENT_LOOP_Step(loop, sensors, limits, PERIOD_TICKS)
        return loop.target_A, loop.limit

    def test_each_current_counts_at_its_own_port(self):
        """The port with the lower voltage carries the inductor current. Reverse flow is asked for here, the limits still hold."""
        for vin_V, vout_V, changes, inductor_A, limit in (
                (51.2, 25.6, {"currentInMax_A": 4}, 8, self.CURRENT_IN),
                (25.6, 51.2, {"currentInMax_A": 4}, 4, self.CURRENT_IN),
                (25.6, 51.2, {"currentOutMax_A": 4}, 8, self.CURRENT_OUT),
                (51.2, 25.6, {"currentOutMax_A": 4}, 4, self.CURRENT_OUT),
                (51.2, 25.6, {"currentOutMax_A": -20, "currentOutMin_A": -20, "currentInMin_A": -4}, -8, self.REVERSE_IN),
                (25.6, 51.2, {"currentOutMax_A": -20, "currentOutMin_A": -20, "currentInMin_A": -4}, -4, self.REVERSE_IN),
                (25.6, 51.2, {"currentOutMax_A": -8, "currentOutMin_A": -4}, -8, self.REVERSE_OUT)):
            with self.subTest(vin_V=vin_V, **changes):
                limits = PortLimits(12.5, 80, 12.5, 80, 20)
                for name, value in changes.items():
                    setattr(limits, name, value)
                target_A, found = self.settled(vin_V, vout_V, limits)
                self.assertAlmostEqual(target_A, inductor_A, delta=0.01)
                self.assertEqual(found, limit)

    def test_what_the_loop_remembers_and_what_not(self):
        limits = PortLimits(20, 57, 12.5, 48, 20, currentOutMin_A=-15, currentOutMax_A=15)
        with self.subTest("an empty input takes what flows back"):
            self.assertLess(self.settled(19, 48.5, limits)[0], -5)
        with self.subTest("reverse current grows in steps"):
            self.assertGreater(self.settled(51.2, 53, limits, steps=2)[0], -1.01)  # 0.25 A per 5 us
        with self.subTest("the output needs current again, right after the full input refused it"):
            loop = CurrentLoop()
            self.assertEqual(self.settled(58, 48.5, limits, loop)[0], 0)
            self.assertGreater(self.settled(51.2, 47.5, limits, loop, 40)[0], 3)
        with self.subTest("the input was at its limit before, and is above it now"):
            loop = CurrentLoop()
            self.assertLess(self.settled(56, 50, limits, loop, 60)[0], 0)
            loop.reverseIntegral_A = 15  # as after a long time right at the limit
            self.assertGreater(self.settled(57, 47, limits, loop)[0], 3)
            self.assertGreater(self.settled(57.3, 50, limits, loop, 200)[0], -0.5)

    def test_nonsense_limit_asks_for_no_current(self):
        for name, _ in PortLimits._fields_[:4]:
            with self.subTest(name):
                limits = PortLimits(12.5, 80, 12.5, 25, 20, currentOutMin_A=-15, currentOutMax_A=15)  # V_OUT is above its limit
                loop, sensors = CurrentLoop(target_A=-10), Sensors(voltageIn_V=51.2, voltageOut_V=25.6, currentL_A=-10)
                setattr(limits, name, float("nan"))
                for _ in range(100):  # the target moves in steps
                    control.CURRENT_LOOP_Step(loop, sensors, limits, PERIOD_TICKS)
                if name != "voltageInMin_V":  # has no say while the power flows back
                    self.assertEqual(loop.target_A, 0)

    def test_output_battery_charges_the_input_battery(self):
        """A maximum below 0. Up, down, and until one is full or the other one empty."""
        for name, vin_V, vout_V, changes, what, value, limit in (
                ("up", 51.2, 25.6, {}, "out_A", -8, self.CURRENT_OUT),
                ("down", 25.6, 45, {}, "out_A", -8, self.CURRENT_OUT),
                ("input is full", 51.2, 25.6, {"voltageInMax_V": 51.25}, "in_V", 51.25, self.IN_FULL),
                ("output is empty", 51.2, 25.6, {"voltageOutMin_V": 25.5}, "out_V", 25.5, self.OUT_LOW)):
            with self.subTest(name):
                late, found = self.run_with(battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, 1600, currentOutMin_A=-8, currentOutMax_A=-8, **changes)
                self.assertAlmostEqual(late[what], value, delta=0.4 if what == "out_A" else 0.04)
                self.assertEqual(found, limit)

    def test_battery_at_its_limit_rests(self):
        """Full: no current to speak of in either direction."""
        for vin_V in (51.2, 25.6, 48.2):
            with self.subTest(vin_V=vin_V):
                late, _ = self.run_with(battery("vin", vin_V), battery("vout", 48), vin_V, 48)
                self.assertAlmostEqual(late["out_A"], 0, delta=1)

    def test_full_batteries_and_a_braking_motor_switch_off(self):
        """The energy has nowhere to go."""
        self.run_with(battery("vin", 51.2), turned_motor("vout", "pwl(0 48 2e-3 48 8e-3 56)"), vout_V=48, periods=1600, off=True, voltageInMax_V=51.25)
        self.assertEqual(stage.trip[0], "voltageOut")
        self.assertLess(max(self.signals["in"]), 51.6)

    def test_unplugged_while_the_motor_brakes(self):
        """Input gone: held at its limit or switched off, never above the trip."""
        limits = PortLimits(12.5, 57, 12.5, 48, 20, currentOutMin_A=-15, currentOutMax_A=15)
        signals = stage.run(current_controller(limits, None, 48 / 51.2), battery("vin", 51.2, 4e-3), turned_motor("vout", 49), 51.2, 48, 1600, 1600,
                            trips=control.TRIPS_Compute(control.nominal, 57000, 48000))
        self.assertLess(max(signals["in"]), 59.5)
        self.assertLess(max(signals["out"]), 50.5)


if __name__ == "__main__":
    unittest.main()
