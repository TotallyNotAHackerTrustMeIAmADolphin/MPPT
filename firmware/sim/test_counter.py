"""Coulomb counting: the counted currents against the true ones of the simulated power stage."""
import ctypes as C
import unittest

import test_firmware
from power_stage import battery
from test_firmware import PERIOD_s, PERIOD_TICKS, PortLimits, average, current_controller

mAh_nC, mWh_uJ = 3.6e9, 3.6e6


class PortCurrents(C.Structure):
    _fields_ = [("in_A", C.c_float), ("out_A", C.c_float)]


class Counter(C.Structure):
    _fields_ = [("zero_A", C.c_float)] + [(name, C.c_int64) for name in ("chargeIn_nC", "chargeOut_nC", "energyIn_uJ", "energyOut_uJ")]


def setUpModule():
    global control, stage
    test_firmware.setUpModule()
    control, stage = test_firmware.control, test_firmware.stage
    control.COUNTER_PortCurrents.argtypes, control.COUNTER_PortCurrents.restype = [C.c_float, C.c_float, C.c_uint16], PortCurrents
    control.COUNTER_Rest.argtypes = [C.POINTER(Counter), C.c_float, C.c_uint32]
    control.COUNTER_Add.argtypes = [C.POINTER(Counter), PortCurrents, C.c_float, C.c_float, C.c_uint32]
    control.COUNTER_Reset.argtypes = [C.POINTER(Counter)]


class AgainstThePowerStage(unittest.TestCase):
    def test_counted_currents_are_the_true_ones(self):
        periods, late = 1400, 400
        for vin_V, vout_V, request_A in ((51.2, 25.6, 10), (51.2, 25.6, 1), (51.2, 25.6, -10), (25.6, 51.2, 5), (25.6, 51.2, -5), (51.2, 50, 10),
                                         (51.2, 50, -10), (48, 52, 10), (78, 13, 10), (13, 40, 3)):
            with self.subTest(vin_V=vin_V, vout_V=vout_V, request_A=request_A):
                controller = current_controller(PortLimits(12.5, 80, 12.5, 80, 20), lambda _: request_A, vout_V / vin_V, noise_counts=2)
                converter, counted = controller.converter, []
                def step(period, sample):
                    compare = controller(period, sample)
                    if period >= periods - late:
                        counted.append(control.COUNTER_PortCurrents(converter.sensors.currentL_A, converter.running.ratio, converter.running.period_ticks))
                    return compare
                signals = stage.run(step, battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, periods, periods)
                part = {name: values[-sum(time > (periods - late) * PERIOD_s for time in signals["time"]):] for name, values in signals.items()}
                part["in_A"] = [(plug_V - port_V) / 2e-3 for plug_V, port_V in zip(part["vin_plug"], part["in"])]  # over the fuse
                part["out_A"] = [(port_V - plug_V) / 0.5e-3 for plug_V, port_V in zip(part["vout_plug"], part["out"])]  # and the shunt
                for name in ("in_A", "out_A"):
                    true_A, counted_A = average(part, name), sum(getattr(currents, name) for currents in counted) / len(counted)
                    self.assertAlmostEqual(counted_A, true_A, delta=0.03 + 0.01 * abs(true_A), msg=name)

    def test_no_current_while_it_is_off(self):
        for ratio in (0, float("nan"), -1):
            currents = control.COUNTER_PortCurrents(5, ratio, PERIOD_TICKS)
            self.assertEqual((currents.in_A, currents.out_A), (0, 0))


class Counting(unittest.TestCase):
    def test_small_steps_count_beside_a_large_sum(self):
        """100 kAh have gone through, then one hour with 20 mA, ms by ms (here: every 10 ms, 1/10 of the hour)."""
        counter = Counter(chargeOut_nC=int(1e8 * mAh_nC), energyOut_uJ=int(5e9 * mWh_uJ))
        for _ in range(36000):
            control.COUNTER_Add(counter, PortCurrents(0.01, 0.02), 50, 25, 10)
        self.assertAlmostEqual(counter.chargeOut_nC / mAh_nC - 1e8, 2, delta=1e-3)
        self.assertAlmostEqual(counter.energyOut_uJ / mWh_uJ - 5e9, 50, delta=0.1)
        self.assertAlmostEqual(counter.chargeIn_nC / mAh_nC, 1, delta=1e-3)
        self.assertAlmostEqual(counter.energyIn_uJ / mWh_uJ, 50, delta=0.1)

    def test_what_comes_back_is_taken_off(self):
        counter = Counter()
        for current_A in (5, -5):
            for _ in range(10):
                control.COUNTER_Add(counter, PortCurrents(current_A, 2 * current_A), 50, 25, 100)
            self.assertAlmostEqual(counter.chargeIn_nC / mAh_nC, 5 / 3.6 if current_A > 0 else 0, delta=1e-3)
        self.assertAlmostEqual(counter.energyOut_uJ, 0, delta=100)

    def test_zero_of_the_sensor(self):
        counter = Counter()
        for _ in range(2000):
            control.COUNTER_Rest(counter, 0.05, 1)
        self.assertAlmostEqual(counter.zero_A, 0.05, delta=1e-3)
        control.COUNTER_Rest(counter, 20, 1)  # the last sample before it was switched off
        self.assertAlmostEqual(counter.zero_A, 0.05, delta=1e-3)
        control.COUNTER_Rest(counter, 0.1, 5000)  # the main loop was busy
        self.assertAlmostEqual(counter.zero_A, 0.1, delta=1e-3)

    def test_reset_keeps_the_zero(self):
        counter = Counter(zero_A=0.05, chargeIn_nC=1, chargeOut_nC=2, energyIn_uJ=3, energyOut_uJ=4)
        control.COUNTER_Reset(counter)
        self.assertEqual([getattr(counter, name) for name, _ in Counter._fields_[1:]], [0, 0, 0, 0])
        self.assertAlmostEqual(counter.zero_A, 0.05)


if __name__ == "__main__":
    unittest.main()
