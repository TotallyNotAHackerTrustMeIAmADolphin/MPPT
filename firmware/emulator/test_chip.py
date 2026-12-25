"""The finished firmware on an emulated chip. Build it first: pio run -d firmware -e board"""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "sim"))
import power_stage
from power_stage import PERIOD_s, average, battery, resistor, shorted_fet

import chip as chip_module
from chip import (CMP1, CMP2, CMP3, CMP4, COMMON, COMP1, COMP2, COMP5, COMP6, CR2, DAC3, EOC, ADC1, FAULTS, FLTINR3, FLTINR4, GPIOA, IWDG, ODISR, PERIOD,
                  TIMER_A, TIMER_E, TIMISR, REPETITION, Chip)

NO_EDGE, FIRST_EDGE, DEAD_TICKS = 0xFFDF, 0xC0, 435  # control/edges.h and .c
LIMITS = (12.5, 80, 0, 80, 20)
stage = power_stage.PowerStage()


def waveform(outputs, before, rise_a, fall_a, rise_b, fall_b, sample, ripple, period):
    """For power_stage: the gates that follow from the edges and the outputs that are on. An output that is switched on takes
    over the running signal at once, somewhere in the period (RM0440 28.3.13): nothing may be going on then."""
    new = outputs - before
    if len(outputs) == 4:
        high_off_a = 0 if rise_a == NO_EDGE else period if fall_a == NO_EDGE else fall_a - FIRST_EDGE
        high_on_b = 0 if fall_b == NO_EDGE else period if rise_b == NO_EDGE else rise_b - FIRST_EDGE
        if new and (high_off_a, high_on_b) != (0, period):
            raise AssertionError("switched on in the middle of a pulse")
        return high_off_a, high_on_b, sample, ripple, period
    if len(outputs) > 1:
        raise AssertionError(f"only {outputs} are on")
    gate = next(iter(outputs), None)
    start, end = {"ha": (rise_a, fall_a), "la": (fall_a, rise_a), "hb": (rise_b, fall_b), "lb": (fall_b, rise_b), None: (0, 0)}[gate]
    if start == NO_EDGE:
        gate = None
    elif new:
        raise AssertionError("switched on in the middle of a pulse")
    return start + DEAD_TICKS, end, sample, ripple, period, gate


def closed_loop(chip, source, load, vin_V, vout_V, periods, each_period=lambda period: None, il_A=0.0):
    """The firmware drives the simulated power stage. What the interrupt writes takes effect with the next interrupt."""
    def compare(time_5us, sample):
        before = chip.outputs
        if sample:
            chip.pins_V.update(currentL=sample["isense_l"], currentRipple=sample["isense_l_ripple"], currentOut=sample["isense_out"],
                               voltageIn=sample["vsense_in"], voltageOut=sample["vsense_out"])
            chip.measure()
            each_period(time_5us)
            instructions = chip.period()
            if instructions and chip.state != "off":
                cycles = chip.edges[-1] / 32 * (chip.repetition + 1)
                closed_loop.load = max(closed_loop.load, (instructions / cycles, instructions, cycles))
        return waveform(chip.outputs, before, *chip.edges)
    closed_loop.load = (0, 0, 0)
    signals = stage.run(compare, source, load, vin_V, vout_V, periods, periods, il_A)  # samples exist only while it records
    first = next(i for i, time_s in enumerate(signals["time"]) if time_s > (periods - 40) * PERIOD_s)
    return {name: values[first:] for name, values in signals.items()}


def checked_registers(chip):
    """The table of registers.c: address, mask, expected."""
    with chip_module.ELF.open("rb") as file:
        symbol = chip_module.ELFFile(file).get_section_by_name(".symtab").get_symbol_by_name("settings")[0]
    return list(struct.iter_unpack("<3I", bytes(chip._cpu.mem_read(symbol["st_value"], symbol["st_size"]))))


class Start(unittest.TestCase):
    def test_nothing_switches_on_by_itself(self):
        chip = Chip()
        for _ in range(100):
            chip.measure()
            chip.period()
            self.assertEqual((chip.state, chip.outputs), ("off", set()))

    def test_healthy_chip_starts(self):
        chip = Chip()
        self.assertTrue(chip.legs_in_phase)
        self.assertTrue(chip.start())
        self.assertEqual((chip.state, chip.last_stop), ("testing FETs", "none"))

    def test_every_wrong_bit_in_a_checked_register_refuses_the_start(self):
        chip = Chip()
        settings = checked_registers(chip)
        self.assertGreater(len(settings), 90)
        healthy = dict(chip.registers)
        for address, mask, expected in settings:
            for bit in range(32):
                if mask >> bit & 1:
                    chip.registers = {**healthy, address: healthy.get(address, 0) ^ 1 << bit}
                    if chip.start():  # only where the start itself puts it right: the pin that the trip test lifts
                        self.assertIn(address, (GPIOA, GPIOA + 0x0C))
                        self.assertEqual(chip.get(address) & mask, expected)
                        chip.call("APP_Stop")
                    self.assertEqual(chip.outputs, set())

    def test_blanking_from_cubemx_refuses_the_start(self):
        """The generated code switches it on, and then a trip is deaf for a part of every period."""
        chip = Chip(ignore_write=lambda address, value: address in (COMMON + FLTINR3, COMMON + FLTINR4) and value == 0)
        self.assertNotEqual(chip.get(COMMON + FLTINR3), 0)
        self.assertFalse(chip.start())
        self.assertEqual(chip.last_stop, "trip test")

    def test_legs_out_of_phase_switch_nothing_on(self):
        """The period of leg B stays in the preload register, so its timer starts with the longest one."""
        chip = Chip(ignore_write=lambda address, value: address == COMMON + CR2)
        self.assertFalse(chip.legs_in_phase)
        chip.start()
        for _ in range(20):
            chip.measure()
            chip.period()
            self.assertEqual(chip.outputs, set())
        self.assertEqual((chip.state, chip.last_stop), ("off", "out of phase"))

    def test_dead_comparator_refuses_the_start(self):
        for comparator in (COMP1, COMP2, COMP5, COMP6):
            for level in (0, 1):
                with self.subTest(comparator=hex(comparator), level=level):
                    chip = Chip()
                    chip.stuck_comparators[comparator] = level
                    self.assertFalse(chip.start())
                    self.assertEqual(chip.last_stop, "trip test")

    def test_limits_beyond_the_board_refuse_the_start(self):
        chip = Chip()
        for limits in ((12, 80, 0, 80, 20), (12.5, 81, 0, 80, 20), (12.5, 80, 0, 81, 20), (12.5, 80, 0, 80, 21), (12.5, 80, 0, 80, float("nan")),
                       (60, 50, 0, 80, 20), (12.5, 80, 30, 20, 20)):
            with self.subTest(limits):
                self.assertFalse(chip.start(limits))
                self.assertEqual(chip.last_stop, "limits")
        self.assertFalse(chip.start(LIMITS, float("inf")))

    def test_voltage_outside_the_limits_switches_nothing_on(self):
        divider = 4.7 / 204.7
        for vin_V, vout_V in ((0, 48), (8, 48), (60, 48), (48, 60)):
            with self.subTest(vin_V=vin_V, vout_V=vout_V):
                chip = Chip()
                chip.pins_V.update(voltageIn=vin_V * divider, voltageOut=vout_V * divider)
                chip.start((12.5, 57, 0, 57, 20))
                for _ in range(20):
                    chip.measure()
                    chip.period()
                    self.assertEqual(chip.outputs, set())
                self.assertEqual(chip.state, "off")
                self.assertIn(chip.last_stop, ("voltage", "trip", "trip test"))

    def test_heat_or_a_broken_sensor_refuses_the_start(self):
        for sensor, celsius in (("fetA", 105), ("fetB", 105), ("mcu", 90), ("fetA", "open"), ("fetB", "open"), ("fetA", "shorted"), ("fetB", "shorted")):
            with self.subTest(sensor, celsius=celsius):
                chip = Chip()
                chip.temperatures_C[sensor] = celsius
                self.assertFalse(chip.start())
                self.assertEqual(chip.last_stop, "temperature")

    def test_empty_output_starts(self):
        chip = Chip()
        chip.pins_V["voltageOut"] = 0.0
        self.assertTrue(chip.start())

    def test_locks_hold_and_a_second_start_works(self):
        chip = Chip()
        self.assertTrue(chip.start())
        chip.call("APP_Stop")
        self.assertEqual(chip.last_stop, "requested")
        locked = {address: chip.get(address) for address in (COMP1, COMP2, COMP5, COMP6)}
        for address in locked:
            chip._set(address, 0)
        self.assertEqual(locked, {address: chip.get(address) for address in locked})
        self.assertTrue(chip.start())


class ClosedLoop(unittest.TestCase):
    CASES = (("buck", 51.2, 25.6), ("boost", 25.6, 51.2), ("both legs", 48, 47), ("steep buck", 78, 40), ("steep boost", 40, 78))

    def test_starts_and_reaches_the_current(self):
        for name, vin_V, vout_V in self.CASES:
            for request_A in (8.0, -8.0):
                with self.subTest(name, request_A=request_A):
                    chip = Chip()
                    self.assertTrue(chip.start(LIMITS, request_A))
                    signals = closed_loop(chip, battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, 400)
                    self.assertEqual((chip.state, chip.last_stop), ("running", "none"))
                    self.assertAlmostEqual((1.66 - average(signals, "isense_out")) / 0.05, request_A, delta=0.4)

    def test_starts_into_an_empty_output(self):
        chip = Chip()
        self.assertTrue(chip.start(LIMITS, 8.0))
        closed_loop(chip, battery("vin", 51.2), resistor(20), 51.2, 0.0, 900)
        self.assertEqual((chip.state, chip.last_stop), ("running", "none"))

    def test_short_that_an_empty_output_hides_is_found_as_soon_as_there_is_voltage(self):
        """Q203 and Q204 look healthy at 0 V. The test comes again above 10 V."""
        for name, nodes in (("Q203", "out vsb"), ("Q204", "vsb 0")):
            for vin_V in (51.2, 78):
                with self.subTest(name, vin_V=vin_V):
                    chip = Chip()
                    self.assertTrue(chip.start(LIMITS, 8.0))
                    signals = closed_loop(chip, battery("vin", vin_V), resistor(20) + shorted_fet(nodes), vin_V, 0.0, 900)
                    self.assertEqual((chip.state, chip.outputs), ("off", set()))
                    self.assertLess(max(signals["out"]), 12)

    def test_shorted_high_side_that_charged_the_output_does_not_short_the_input(self):
        """It lifts an unconnected output to one diode drop below the input. No current flows, so it looks healthy at first."""
        for vin_V in (51.2, 78):
            with self.subTest(vin_V=vin_V):
                chip, switched_on = Chip(), set()
                self.assertTrue(chip.start(LIMITS))
                closed_loop(chip, battery("vin", vin_V), resistor(1e5) + shorted_fet("in vsa"), vin_V, vin_V - 0.7, 60,
                            lambda _: switched_on.update(chip.outputs))
                self.assertEqual((chip.last_stop, chip.outputs), ("shorted FET", set()))
                self.assertEqual(switched_on, {"lb"})

    def test_shorted_fet_refuses_the_start(self):
        for name, nodes, late_counter in ((*fet, late) for late in (False, True)
                                          for fet in (("Q201", "in vsa"), ("Q202", "vsa 0"), ("Q203", "out vsb"), ("Q204", "vsb 0"))):
            with self.subTest(name, late_counter=late_counter):
                chip = Chip()
                chip.late_counter = late_counter
                self.assertTrue(chip.start(LIMITS))
                closed_loop(chip, battery("vin", 51.2), battery("vout", 25.6) + shorted_fet(nodes), 51.2, 25.6, 60)
                self.assertEqual((chip.state, chip.outputs), ("off", set()))
                # Q201 connects the higher voltage to the inductor, that trips before the first pulse
                self.assertEqual(chip.last_stop, "trip" if name == "Q201" else "shorted FET")


class Running(unittest.TestCase):
    def setUp(self):
        self.chip = Chip()
        self.assertTrue(self.chip.start(LIMITS, 8.0))
        closed_loop(self.chip, battery("vin", 51.2), battery("vout", 25.6), 51.2, 25.6, 200)
        self.assertEqual((self.chip.state, len(self.chip.outputs)), ("running", 4))

    def next_interrupt(self, before=lambda: None):
        instructions = 0
        while not instructions:
            self.chip.measure()
            before()
            instructions = self.chip.period()

    def test_trips_switch_off_without_the_cpu(self):
        for fault, (_, pin, _) in FAULTS.items():
            with self.subTest(fault=fault):
                self.setUp()
                self.chip.pins_V[pin] = 0.2 if fault == 4 else 3.2
                self.chip._update_faults()
                self.assertEqual(self.chip.outputs, set())
                self.next_interrupt()
                self.assertEqual((self.chip.state, self.chip.last_stop), ("off", "trip"))

    def test_changed_register_switches_off(self):
        self.chip.registers[COMMON + 0x3C] = 0
        self.chip.call("APP_Poll")
        self.assertEqual((self.chip.last_stop, self.chip.wrong_register, self.chip.outputs), ("register", COMMON + 0x3C, set()))

    def test_moved_trip_threshold_switches_off(self):
        self.chip.registers[DAC3 + 0x14] = 4095
        self.chip.call("APP_Poll")
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("trip codes", set()))

    def test_dead_main_loop_switches_off(self):
        """It checks the registers and the trip thresholds."""
        def after_20_ms():
            self.chip._cpu.mem_write(self.chip.symbols["interruptsWithoutMainLoop"], struct.pack("<I", 4000))
        after_20_ms()
        self.chip.call("APP_Poll")
        self.next_interrupt()
        self.assertEqual(self.chip.state, "running")
        after_20_ms()
        self.next_interrupt()
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("main loop", set()))

    def test_only_the_control_interrupt_feeds_the_watchdog(self):
        """Otherwise the gates keep switching with the last values when the interrupt stops coming."""
        keys = []
        def record(address, value):
            if address == IWDG:
                keys.append(value)
            return False
        self.chip = Chip(record)
        self.assertEqual(keys.count(0xCCCC), 1)  # started
        self.assertTrue(self.chip.start(LIMITS, 8.0))
        keys.clear()
        for _ in range(3):
            self.chip.call("APP_Poll")
        self.assertEqual(keys, [])
        self.next_interrupt()
        self.assertEqual(keys, [0xAAAA])

    def test_legs_that_lose_their_phase_switch_off(self):
        self.chip.legs_in_phase = False
        self.next_interrupt()
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("out of phase", set()))

    def run_at(self, periods=250, **temperatures_C):
        """With a temperature sample in every period, to save time."""
        self.chip.temperatures_C.update(temperatures_C)
        def each_period(_):
            self.chip.temperature_is_due()
            self.chip.call("APP_Poll")
        return closed_loop(self.chip, battery("vin", 51.2), battery("vout", 25.6), 51.2, 25.6, periods, each_period, il_A=8.0)

    def test_heat_reduces_the_current(self):
        """The limit is 20 A, 8 A flow. 95 C leaves a quarter: 5 A."""
        for sensor, celsius in (("fetA", 95), ("fetB", 95), ("mcu", 82.5)):
            with self.subTest(sensor):
                self.setUp()
                signals = self.run_at(350, **{sensor: celsius})
                self.assertEqual(self.chip.state, "running")
                self.assertAlmostEqual(average(signals, "vil#branch"), 5, delta=0.6)

    def test_overheating_or_a_broken_sensor_switches_off(self):
        for sensor, celsius in (("fetA", 110), ("fetB", 110), ("mcu", 95), ("fetA", "open"), ("fetB", "shorted")):
            with self.subTest(sensor, celsius=celsius):
                self.setUp()
                self.run_at(**{sensor: celsius})
                self.assertEqual((self.chip.last_stop, self.chip.outputs), ("temperature", set()))

    def test_silent_temperature_sensors_switch_off(self):
        for _ in range(30):  # each call takes 1 ms on the emulated clock
            self.chip.call("APP_Poll")
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("temperature", set()))

    def test_missing_sample_switches_off(self):
        def lose_it():
            self.chip.registers[ADC1] &= ~EOC
        self.next_interrupt(lose_it)
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("no sample", set()))

    def test_overrun_switches_off(self):
        """The next period starts while the interrupt still calculates."""
        original = self.chip._set
        def period_ends_early(address, value):
            original(address, value)
            if address == TIMER_E + CMP4:
                self.chip.registers[TIMER_A + TIMISR] = REPETITION
        self.chip._set = period_ends_early
        self.next_interrupt()
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("too slow", set()))

    def test_crash_switches_off_even_with_a_dead_hrtim(self):
        self.chip._ignore_write = lambda address, value: address == COMMON + ODISR
        with self.assertRaisesRegex(RuntimeError, "stuck in HardFault_Handler"):
            self.chip.call("HardFault_Handler")
        self.assertEqual(self.chip.outputs, set())

    def test_interrupt_is_short_enough(self):
        """Not the run time, that needs a real chip. By the cycle table of the Cortex-M4 an instruction takes 1.7 cycles on
        average here, so half as many instructions as cycles means 85 % load."""
        for vin_V, vout_V, request_A in ((51.2, 25.6, 8), (51.2, 25.6, 1), (51.2, 25.6, -1), (25.6, 51.2, -1)):  # 200 kHz and down to 100 kHz
            with self.subTest(vin_V=vin_V, request_A=request_A):
                chip = Chip()
                chip.start(LIMITS, request_A)
                closed_loop(chip, battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, 600)
                load, instructions, cycles = closed_loop.load
                print(f"\ninterrupt: at most {instructions} instructions in {cycles:.0f} cycles")
                self.assertEqual(chip.state, "running")
                self.assertLess(load, 0.5)


if __name__ == "__main__":
    unittest.main()
