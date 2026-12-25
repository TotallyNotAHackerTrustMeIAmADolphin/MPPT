"""Two points per sensor, taken with a multimeter, and what may come of them."""
import ctypes as C
import random
import unittest

import test_firmware
from test_firmware import Calibration

CHANNELS = ("currentL", "currentOut", "voltageIn", "voltageOut")
COUNTS_PER_V, COUNTS_PER_A = 8 * 4096 / 3.32 * 4.7 / 204.7, -4096 / 3.32 * 0.05


class Mean(C.Structure):
    _fields_ = [(name, C.c_float) for name in CHANNELS]


class Point(C.Structure):
    _fields_ = [("counts", Mean), ("actual", C.c_float), ("taken", C.c_bool)]


def setUpModule():
    global control
    control = test_firmware.build_control()
    control.CALIBRATION_Compute.argtypes = [C.POINTER(Calibration), Point * 4]
    control.CALIBRATION_Compute.restype = C.c_bool
    control.CALIBRATION_IsPlausible.argtypes = [C.POINTER(Calibration)]
    control.CALIBRATION_IsPlausible.restype = C.c_bool


class Board:
    """The errors of its parts: gain, and zero in V or A."""

    def __init__(self, voltage_in=(1, 0), voltage_out=(1, 0), current_l=(1, 0), current_out=(1, 0)):
        self.errors = dict(zip(CHANNELS, (current_l, current_out, voltage_in, voltage_out)))

    @classmethod
    def random(cls, chance):
        rail = 1 + chance.uniform(-0.036, 0.036)
        volt = lambda: (rail * (1 + chance.uniform(-0.02, 0.02)), chance.uniform(-0.07, 0.07))
        ampere = lambda: (rail * (1 + chance.uniform(-0.01, 0.01)), chance.uniform(-0.05, 0.05))
        return cls(volt(), volt(), ampere(), ampere())

    def counts(self, channel, value):
        gain, zero = self.errors[channel]
        nominal = value * gain + zero
        return nominal * COUNTS_PER_V if "voltage" in channel else 2048 + nominal * COUNTS_PER_A

    def point(self, volt=0.0, ampere=0.0, actual=None):
        """actual: what the multimeter showed, if not the truth."""
        counts = Mean(*(self.counts(name, volt if "voltage" in name else ampere) for name in CHANNELS))
        return Point(counts, (volt or ampere) if actual is None else actual, True)


def calibrate(voltages=None, currents=None):
    """-> is it complete, is it plausible, the calibration"""
    calibration = Calibration.from_buffer_copy(control.nominal)
    points = (Point * 4)(*(voltages or (Point(), Point())), *(currents or (Point(), Point())))
    complete = control.CALIBRATION_Compute(calibration, points)
    return complete, control.CALIBRATION_IsPlausible(calibration), calibration


def reading(calibration, channel, counts):
    scale = getattr(calibration, channel)
    return scale.perCount * counts + scale.atZero


class Plausible(unittest.TestCase):
    def test_every_board_within_the_tolerances_reads_right_afterwards(self):
        chance = random.Random(1)
        for _ in range(300):
            board = Board.random(chance)
            complete, plausible, calibration = calibrate((board.point(volt=15), board.point(volt=24)), (board.point(ampere=1), board.point(ampere=5)))
            self.assertTrue(complete and plausible, board.errors)
            for channel, value in (("voltageIn", 80), ("voltageOut", 80), ("currentL", 20), ("currentL", -20), ("currentOut", 20)):
                self.assertAlmostEqual(reading(calibration, channel, board.counts(channel, value)), value, delta=0.01)

    def test_only_what_was_measured_changes(self):
        board = Board((1.03, 0), (0.98, 0), (1.02, 0), (1.01, 0))
        _, _, voltages = calibrate(voltages=(board.point(volt=15), board.point(volt=24)))
        _, _, currents = calibrate(currents=(board.point(ampere=1), board.point(ampere=5)))
        self.assertEqual((bytes(voltages)[:16], bytes(currents)[16:]), (bytes(control.nominal)[:16], bytes(control.nominal)[16:]))
        self.assertNotEqual((bytes(voltages)[16:], bytes(currents)[:16]), (bytes(control.nominal)[16:], bytes(control.nominal)[:16]))

    def test_half_a_calibration(self):
        low = Board().point(volt=15), Point()
        for voltages, currents in ((None, None), (low, None), (low[::-1], None), (None, low), ((Board().point(volt=15), Board().point(volt=24)), low)):
            self.assertFalse(calibrate(voltages, currents)[0])

    def test_nonsense_is_refused(self):
        board, volt, ampere = Board(), lambda *a, **k: Board().point(*a, **k), lambda value, actual=None: Board().point(ampere=value, actual=actual)
        for name, voltages, currents in (
                ("supply never changed", (volt(15), volt(15, actual=24)), None),
                ("same point twice", (volt(15), volt(15)), None),
                ("high and low swapped", (volt(24), volt(15)), None),
                ("one digit wrong", (volt(15), volt(24, actual=34)), None),
                ("10 % typed too high", (volt(15, actual=16.5), volt(24, actual=26.4)), None),
                ("volts typed as millivolts", (volt(15, actual=0.015), volt(24, actual=0.024)), None),
                ("1 V added to both", (volt(15, actual=16), volt(24, actual=25)), None),
                ("points too close", (volt(20), volt(24)), None),
                ("not a number", (volt(15), volt(24, actual=float("nan"))), None),
                ("output not connected", (Board(voltage_out=(0, 0)).point(volt=15), Board(voltage_out=(0, 0)).point(volt=24)), None),
                ("no current flowed", None, (ampere(0, 1), ampere(0, 5))),
                ("multimeter in the wrong place", None, (ampere(1, 0.5), ampere(5, 2.5))),
                ("1 A added to both", None, (ampere(1, 2), ampere(5, 6))),
                ("currents too close", None, (ampere(1), ampere(1.5))),
                ("sensor backwards", None, (Board(current_l=(-1, 0)).point(ampere=1), Board(current_l=(-1, 0)).point(ampere=5)))):
            with self.subTest(name):
                complete, plausible, _ = calibrate(voltages, currents)
                self.assertEqual((complete, plausible), (True, False))


class Trips(unittest.TestCase):
    def test_come_at_the_true_values(self):
        chance = random.Random(2)
        for _ in range(300):
            board = Board.random(chance)
            *_, calibration = calibrate((board.point(volt=15), board.point(volt=24)), (board.point(ampere=1), board.point(ampere=5)))
            codes = control.TRIPS_Compute(calibration, 57000, 28800)
            self.assertAlmostEqual(codes.voltageIn, board.counts("voltageIn", 59) / 8, delta=1.01)
            self.assertAlmostEqual(codes.voltageOut, board.counts("voltageOut", 30.8) / 8, delta=1.01)
            self.assertAlmostEqual(codes.currentForward, board.counts("currentL", 27), delta=1.01)
            self.assertAlmostEqual(codes.currentReverse, board.counts("currentL", -27), delta=1.01)

    def test_no_calibration_lifts_the_highest_voltage_trip(self):
        highest = control.TRIPS_Compute(control.nominal, 84000, 84000)
        for gain in (0.945, 1, 1.055):
            board = Board((gain, 0), (gain, 0))
            *_, calibration = calibrate((board.point(volt=15), board.point(volt=24)))
            codes = control.TRIPS_Compute(calibration, 84000, 84000)
            self.assertLessEqual((codes.voltageIn, codes.voltageOut), (highest.voltageIn, highest.voltageOut))
            self.assertGreater(codes.voltageIn, board.counts("voltageIn", 81) / 8)

    def test_accepted_nonsense_moves_them_only_a_little(self):
        """The worst that passes as plausible, on a board without any error of its own."""
        def scaled(gain, zero):
            calibration = Calibration.from_buffer_copy(control.nominal)
            for name in CHANNELS:
                scale = getattr(calibration, name)
                scale.perCount, scale.atZero = scale.perCount * gain, scale.atZero * gain + zero
            self.assertTrue(control.CALIBRATION_IsPlausible(calibration))
            return control.TRIPS_Compute(calibration, 80000, 80000)
        for gain in (0.9401, 1.0599):
            for zero in (-0.399, 0.399):
                codes = scaled(gain, zero)
                self.assertLess(codes.voltageOut * 8 / COUNTS_PER_V, 86.05)
                self.assertLess((codes.currentForward - 2048) / COUNTS_PER_A, 29.3)
                self.assertGreater((codes.currentReverse - 2048) / COUNTS_PER_A, -29.3)
                self.assertGreater(codes.currentForward / 4096 * 3.32, 0.15)  # inside what the amplifier can put out
                self.assertLess(codes.currentReverse / 4096 * 3.32, 3.12)


if __name__ == "__main__":
    unittest.main()
