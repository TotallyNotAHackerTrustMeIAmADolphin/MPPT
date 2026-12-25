"""scripts/mppt_tool.py talks to the finished firmware. Only the USB between them is missing."""
import contextlib
import io
import itertools
import json
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
import chip as chip_module
from chip import COMMON, FLASH_CR, FLASH_OPTR, FLASH_SR, GPIOA, ISR, POWER_UP, SOFTWARE, WATCHDOG, Chip, PowerLost, SettingsFlash
from mppt_tool import MPPTTool
from test_chip import average, battery, closed_loop

ROUNDS = 400  # enough for a telemetry message


class Port:
    """What pyserial would give."""

    def __init__(self, chip):
        self.chip = chip

    def write(self, data):
        self.chip.to_chip += data

    def readline(self):
        for _ in range(ROUNDS):
            if "\n" in self.chip.from_chip:
                line, self.chip.from_chip = self.chip.from_chip.split("\n", 1)
                return line.encode()
            self.chip.main_loop()
        return b""


class Comms(unittest.TestCase):
    def setUp(self):
        self.chip = Chip()
        self.chip.pins_V["voltageOut"] = 12 * 4.7 / 204.7
        self.chip.main_loop()
        self.tool = MPPTTool("emulated")
        self.tool.ser = Port(self.chip)

    def send(self, command):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.tool.send_cmd(f"CMD:{command}")

    def telemetry(self):
        self.chip.from_chip = ""
        while not (line := self.tool.ser.readline()).startswith(b'{"type":"telemetry"'):
            self.assertTrue(line, "no telemetry")
        return json.loads(line)

    def test_nothing_starts_without_the_command(self):
        for command in ("GET_LIMITS", "RESET_FAULT", "SET_MODE:2", "SET_I_MAX:5000", "CAL_ENTER", "CAL_MODE_V", "CAL_V_LOW:15000", "CAL_MODE_I", "CAL_I_LOW:0",
                        "CAL_SAVE", "CAL_EXIT", "LIMITS_SAVE", "COUNTER_RESET", "STOP", "START:1"):
            self.send(command)
            self.assertEqual((self.chip.state, self.chip.outputs), ("off", set()), command)

    def test_learns_the_zero_of_the_sensor_while_it_is_off(self):
        self.chip.pins_V["currentL"] -= 0.1 * 0.05  # 0.1 A
        for _ in range(20):
            self.chip.main_loop()
        zero_A, = struct.unpack("<f", self.chip._cpu.mem_read(self.chip.symbols["counter"], 4))
        self.assertAlmostEqual(zero_A, 0.1, delta=0.01)
        self.assertEqual((self.telemetry()["Ain_mA"], self.telemetry()["Qin_mAh"]), (0, 0))

    def test_measures_while_it_is_off(self):
        sent = self.telemetry()
        self.assertEqual((sent["state"], sent["fault_reason"]), ("IDLE", "NONE"))
        self.assertAlmostEqual(sent["Vin_mV"], 51390, delta=50)
        self.assertAlmostEqual(sent["Vout_mV"], 12000, delta=50)

    def test_limits(self):
        self.assertEqual(self.send("SET_V_MAX:14400"), "ACK:SET_V_MAX_OK:14400")
        self.assertEqual(self.send("SET_I_MAX:99000"), "ACK:SET_I_MAX_OK:20000")
        self.assertEqual(self.send("SET_V_MIN:NaN"), "NACK:SET_V_MIN_INVALID")
        self.assertEqual(self.send("SET_MODE:3"), "NACK:SET_MODE_INVALID")
        self.assertEqual(json.loads(self.send("GET_LIMITS")), {"type": "limits", "mode": 2, "Vmax": 14400, "Vmin": 14000, "VinMax": 80000,
                                                                "Imax": 20000, "Imin": -500, "IinMin": -500, "Autostart": 0,
                                                                "VoutMin": 0, "IinMax": 20000})

    def test_unknown_and_unreadable(self):
        self.assertEqual(self.send("CAL_START"), "NACK:CAL_START_UNKNOWN")
        self.assertEqual(self.send("X" * 80), "NACK:LINE_UNREADABLE")

    def test_modes_that_are_not_built_do_not_start(self):
        self.send("SET_MODE:0")
        self.assertEqual(self.send("START"), "NACK:START_MODE_NOT_BUILT")
        self.assertEqual(self.chip.state, "off")

    def test_only_the_bidirectional_mode_lets_power_flow_back(self):
        for command in ("SET_I_MIN:-3000", "SET_I_IN_MIN:-4000", "SET_I_MAX:5000", "SET_I_IN_MAX:6000", "SET_V_OUT_MIN:10000"):
            self.send(command)
        for mode, currents_A in ((2, [0, 5, 0, 6]), (1, [-3, 5, -4, 6])):
            self.send(f"SET_MODE:{mode}")
            self.assertEqual(self.send("START"), "ACK:START_OK")
            self.assertEqual([round(value, 3) for value in self.chip.limits], [14, 80, 10, 24, 20, *currents_A])
            self.assertEqual(self.send("SET_I_MAX:-3500"), "NACK:SET_I_MAX_BELOW_MINIMUM")
            self.assertEqual(self.send("SET_I_MAX:5000"), "ACK:SET_I_MAX_OK:5000")
            self.send("STOP")
        self.send("SET_I_MAX:-3500")  # both modes: the maximum is below the minimum
        self.assertEqual(self.send("START"), "NACK:START_LIMITS")

    def test_refused_start_says_why(self):
        self.send("SET_V_MIN:80000")
        self.assertEqual(self.send("START"), "NACK:START_LIMITS")

    def test_usb_descriptors(self):
        """Every part says how long it is. A PC refuses the device when they do not add up."""
        chip = self.chip
        def descriptor(name, *arguments):
            address = chip.call_address(name, *arguments)
            return bytes(chip._cpu.mem_read(address, 256))
        device = descriptor("tud_descriptor_device_cb")
        self.assertEqual(device[:2], b"\x12\x01")
        configuration = descriptor("tud_descriptor_configuration_cb", 0)
        total = int.from_bytes(configuration[2:4], "little")
        position, endpoints = 0, []
        while position < total:
            if configuration[position + 1] == 5:
                endpoints.append(configuration[position + 2])
            position += configuration[position]
        self.assertEqual((position, endpoints), (total, [0x81, 0x02, 0x82]))
        names = [descriptor("tud_descriptor_string_cb", index) for index in (1, 2, 3)]
        self.assertEqual([name[2:name[0]].decode("utf-16-le") for name in names], ["openMPPT", "openMPPT v1.4", "0" * 24])


class WithFlash(unittest.TestCase):
    """A board that can be switched off and on again."""
    OLD, NEW = {"SET_V_MAX": 28800, "SET_I_MAX": 10000}, {"SET_V_MAX": 14400, "SET_I_MAX": 3000}

    def setUp(self):
        self.flash = SettingsFlash()

    def switch_on(self, reset=POWER_UP):
        self.flash.power_fails_at, self.flash.first_word = None, None
        chip = Chip(flash=self.flash, reset=reset)
        chip.pins_V["voltageOut"] = 12 * 4.7 / 204.7
        chip.main_loop()
        return chip

    def send(self, chip, command):
        tool = MPPTTool("emulated")
        tool.ser = Port(chip)
        with contextlib.redirect_stdout(io.StringIO()):
            return tool.send_cmd(f"CMD:{command}")

    def save(self, chip, settings):
        for name, value in settings.items():
            self.send(chip, f"{name}:{value}")
        return self.send(chip, "LIMITS_SAVE")

    def limits(self, chip):
        limits = json.loads(self.send(chip, "GET_LIMITS"))
        return {"SET_V_MAX": limits["Vmax"], "SET_I_MAX": limits["Imax"]}


class StoredSettings(WithFlash):
    OPERATIONS = 13  # erase, eleven double words, erase the old page

    def test_survive_a_reset(self):
        for settings in (self.OLD, self.NEW, self.OLD):
            self.assertEqual(self.save(self.switch_on(), settings), "ACK:LIMITS_SAVE_OK")
            self.assertEqual(self.limits(self.switch_on()), settings)

    def test_every_setting_survives(self):
        chip = self.switch_on()
        self.save(chip, {"SET_MODE": 1, "SET_V_MAX": 1001, "SET_V_MIN": 12502, "SET_VIN_MAX": 12503, "SET_I_MAX": 1004, "SET_I_MIN": -1005,
                         "SET_I_IN_MIN": -1006})
        self.assertEqual(self.send(self.switch_on(), "GET_LIMITS"), self.send(chip, "GET_LIMITS"))

    def test_only_a_saved_setting_survives(self):
        chip = self.switch_on()
        self.save(chip, self.OLD)
        self.send(chip, "SET_V_MAX:50000")
        self.assertEqual(self.limits(self.switch_on()), self.OLD)

    def test_board_that_never_saved_starts_with_the_defaults(self):
        chip = self.switch_on()
        self.assertEqual(self.limits(chip), {"SET_V_MAX": 24000, "SET_I_MAX": 2000})
        self.assertEqual(self.send(chip, "START"), "ACK:START_OK")

    def test_supply_fails_at_any_moment_while_saving(self):
        for sequence in range(2):  # the new ones go into the other page every time
            for operation in range(self.OPERATIONS):
                with self.subTest(sequence=sequence, operation=operation):
                    self.flash = SettingsFlash()
                    for settings in (self.NEW, self.OLD)[1 - sequence:]:
                        self.save(self.switch_on(), settings)
                    chip = self.switch_on()
                    self.flash.power_fails_at = len(self.flash.log) + operation
                    with self.assertRaises(PowerLost):
                        self.save(chip, self.NEW)
                    chip = self.switch_on()
                    self.assertEqual(self.limits(chip), self.OLD if operation < self.OPERATIONS - 1 else self.NEW)
                    self.assertEqual(self.save(chip, self.NEW), "ACK:LIMITS_SAVE_OK")
                    self.assertEqual(self.limits(self.switch_on()), self.NEW)

    def test_saving_the_same_again_does_not_wear_the_flash(self):
        self.save(self.switch_on(), self.OLD)
        before = len(self.flash.log)
        chip = self.switch_on()
        for _ in range(2):
            self.assertEqual(self.save(chip, self.OLD), "ACK:LIMITS_SAVE_OK")
        self.assertEqual(len(self.flash.log), before)
        self.save(chip, self.NEW)
        self.assertEqual(len(self.flash.log), before + self.OPERATIONS)
        self.assertEqual(self.limits(self.switch_on()), self.NEW)

    def test_saving_the_same_again_removes_what_a_failed_supply_left(self):
        self.save(self.switch_on(), self.OLD)
        before = dict(self.flash.words)
        self.save(self.switch_on(), self.NEW)
        after = dict(self.flash.words)
        self.flash.words = before | after  # it failed before the old page was erased
        self.assertEqual(self.save(self.switch_on(), self.NEW), "ACK:LIMITS_SAVE_OK")
        self.assertEqual(len(self.flash.words), len(after))
        self.assertEqual(self.limits(self.switch_on()), self.NEW)

    def test_supply_fails_between_two_operations(self):
        """Then both pages hold complete settings, and the newer ones count."""
        self.save(self.switch_on(), self.OLD)
        for settings in (self.NEW, self.OLD, self.NEW):
            before = dict(self.flash.words)
            self.save(self.switch_on(), settings)
            self.flash.words = before | self.flash.words
            self.assertEqual(self.limits(self.switch_on()), settings)

    def test_supply_fails_while_saving_for_the_first_time(self):
        self.flash.power_fails_at = 3
        with self.assertRaises(PowerLost):
            self.save(Chip(flash=self.flash), self.NEW)
        chip = self.switch_on()
        self.assertEqual(self.send(chip, "START"), "NACK:START_SETTINGS_LOST")

    def damaged(self):
        """The saved settings with one change: a flipped bit, or a double word that raises the NMI."""
        self.save(self.switch_on(), self.OLD)
        words = dict(self.flash.words)
        for address, bit in itertools.product(words, (0, 13, 31)):
            self.flash.words = words | {address: words[address] ^ 1 << bit}
            yield address, bit
        self.flash.words = words
        for address in {address & ~7 for address in words}:
            self.flash.unreadable = {address}
            yield address, "unreadable"
            self.flash.words, self.flash.unreadable = words, set()

    def test_damaged_settings_do_not_start_the_converter(self):
        """The defaults allow 24 V: too much for the 12 V battery that the lost ones may have been for."""
        for damage in self.damaged():
            with self.subTest(damage):
                chip = self.switch_on()
                self.assertEqual(self.send(chip, "START"), "NACK:START_SETTINGS_LOST")
                self.assertEqual((chip.state, chip.outputs), ("off", set()))

    def test_settings_of_another_firmware_are_not_used(self):
        """Complete and undamaged, but the numbers may mean something else there."""
        self.save(self.switch_on(), self.OLD)
        *addresses, checksum = sorted(self.flash.words)
        for layout, answer in ((4, "ACK:START_OK"), (5, "NACK:START_SETTINGS_LOST")):
            self.flash.words[addresses[0]] = layout
            self.flash.words[checksum] = zlib.crc32(struct.pack("<21I", *(self.flash.words[address] for address in addresses)))
            self.assertEqual(self.send(self.switch_on(), "START"), answer)

    def test_saving_again_repairs_them(self):
        for damage in self.damaged():
            if damage[1] != "unreadable" and damage[1] != 0:
                continue
            with self.subTest(damage):
                chip = self.switch_on()
                self.assertEqual(self.save(chip, self.NEW), "ACK:LIMITS_SAVE_OK")
                self.assertEqual(self.send(chip, "START"), "ACK:START_OK")
                self.assertEqual(self.limits(self.switch_on()), self.NEW)
                self.assertEqual(self.send(self.switch_on(), "START"), "ACK:START_OK")

    def test_refused_write_is_reported_and_keeps_the_old_ones(self):
        """The flash takes the commands but the cells do not change."""
        self.save(self.switch_on(), self.OLD)
        chip = self.switch_on()
        self.flash.write = lambda address, value: 0
        self.assertEqual(self.save(chip, self.NEW), "NACK:LIMITS_SAVE_FAILED")
        del self.flash.write
        self.assertEqual(self.limits(self.switch_on()), self.OLD)

    def test_old_error_flag_does_not_stop_it(self):
        chip = self.switch_on()
        chip.registers[FLASH_SR] = 1 << 7
        self.assertEqual(self.save(chip, self.NEW), "ACK:LIMITS_SAVE_OK")

    def test_chip_with_one_bank(self):
        """The option bit DBANK. The pages do not exist then, reading them would crash."""
        chip_module.AFTER_RESET[FLASH_OPTR], before = 0, chip_module.AFTER_RESET[FLASH_OPTR]
        self.addCleanup(chip_module.AFTER_RESET.__setitem__, FLASH_OPTR, before)
        chip = self.switch_on()
        self.assertEqual(self.save(chip, self.NEW), "NACK:LIMITS_SAVE_FAILED")
        self.assertEqual(self.send(chip, "START"), "NACK:START_SETTINGS_LOST")
        self.assertEqual(self.flash.log, [])

    def test_flash_is_locked_again(self):
        chip = self.switch_on()
        self.save(chip, self.NEW)
        self.assertTrue(chip.get(FLASH_CR) >> 31)

    def test_nmi_for_another_reason_still_kills(self):
        chip = self.switch_on()
        with self.assertRaisesRegex(RuntimeError, "stuck in NMI_Handler"):
            chip.call("NMI_Handler")
        self.assertEqual(chip.get(GPIOA) >> 16 & 0xF, 0b0101)  # PA8 and PA9 are plain outputs


class Autostart(WithFlash):
    """A round of the main loop takes 100 ms, the input has to be right for 1 s."""

    def setUp(self):
        super().setUp()
        self.save(self.switch_on(), {"SET_AUTOSTART": 1})

    def started_after(self, chip, rounds=30):
        """Rounds until it starts, None = not at all."""
        for count in range(rounds):
            if chip.state != "off":
                return count
            chip.main_loop()
        return None

    def test_starts_once_the_input_is_steady(self):
        chip = self.switch_on()
        self.assertIn('"state":"WAITING"', chip.from_chip)
        self.assertIn(self.started_after(chip), range(7, 11))
        self.assertIn("ACK:START_OK", chip.from_chip)

    def test_never_without_the_setting(self):
        self.assertEqual(json.loads(self.send(Chip(), "GET_LIMITS"))["Autostart"], 0)
        chip = self.switch_on()
        self.assertEqual(self.save(chip, {"SET_AUTOSTART": 0}), "ACK:LIMITS_SAVE_OK")
        for board in (chip, self.switch_on(), Chip()):
            self.assertIsNone(self.started_after(board))

    def test_only_after_the_supply_came_up(self):
        """A fault that ends in a watchdog reset would otherwise start again and again."""
        for reset in (WATCHDOG, SOFTWARE):
            self.assertIsNone(self.started_after(self.switch_on(reset)))

    def test_reset_flags_do_not_stay_for_the_next_reset(self):
        self.assertEqual(self.switch_on().get(0x40021094) >> 24, 0)

    def test_waits_for_the_input(self):
        """USB alone powers the chip, or the plug bounces."""
        chip = self.switch_on()
        for volt in (0, 13.9, 81):
            chip.pins_V["voltageIn"] = volt * 4.7 / 204.7
            self.assertIsNone(self.started_after(chip))
        for _ in range(5):  # 0.5 s there, 0.1 s gone
            chip.pins_V["voltageIn"] = 48 * 4.7 / 204.7
            self.assertIsNone(self.started_after(chip, 5))
            chip.pins_V["voltageIn"] = 0
            self.assertIsNone(self.started_after(chip, 1))
        chip.pins_V["voltageIn"] = 48 * 4.7 / 204.7
        self.assertIn(self.started_after(chip), range(9, 13))

    def test_stays_off_after_a_stop_or_a_fault(self):
        chip = self.switch_on()
        self.started_after(chip)
        chip.from_chip = ""
        self.assertEqual(self.send(chip, "STOP"), "ACK:STOP_OK")
        self.assertIsNone(self.started_after(chip))
        chip = self.switch_on()
        self.started_after(chip)
        chip.pins_V["voltageOut"] = 60 * 4.7 / 204.7  # far above the limit
        chip._update_faults()
        chip.main_loop()
        self.assertEqual(chip.state, "off")
        chip.pins_V["voltageOut"] = 12 * 4.7 / 204.7
        self.assertIsNone(self.started_after(chip))

    def test_any_command_but_the_question_for_the_limits_cancels_it(self):
        for command in ("STOP", "SET_V_MAX:20000", "CAL_ENTER", "LIMITS_SAVE", "RESET_FAULT"):
            chip = self.switch_on()
            self.send(chip, command)
            self.assertIsNone(self.started_after(chip), command)
        chip = self.switch_on()
        self.send(chip, "GET_LIMITS")
        self.assertIsNotNone(self.started_after(chip))

    def test_not_with_lost_settings(self):
        self.flash.words[min(self.flash.words)] ^= 1 << 5
        self.assertIsNone(self.started_after(self.switch_on()))

    def test_refused_start_is_not_tried_again(self):
        chip = self.switch_on()
        chip.temperatures_C["fetA"] = 400.0  # filtered, so it takes a while to show
        self.assertIsNone(self.started_after(chip))
        self.assertEqual(chip.from_chip.count("NACK:START_OVERTEMPERATURE"), 1)
        chip.temperatures_C["fetA"] = 25.0
        self.assertIsNone(self.started_after(chip))


class Calibration(WithFlash):
    """The dashboard's wizard on a board whose 3.3 V rail, dividers and shunts are all off."""
    ERRORS = {"voltageIn": 1.05, "voltageOut": 0.96, "currentL": 1.045, "currentOut": 0.965}

    def switch_on(self):
        chip = super().switch_on()
        chip.sensor_errors = self.ERRORS
        return chip

    def apply(self, chip, volt=None, ampere=None):
        """In input and output. Then the mean needs its samples."""
        if volt is not None:
            chip.pins_V["voltageIn"] = chip.pins_V["voltageOut"] = volt * 4.7 / 204.7
        if ampere is not None:
            chip.pins_V["currentL"] = chip.pins_V["currentOut"] = 1.66 - 0.05 * ampere
        chip.measure()
        chip.period()
        for _ in range(130):
            chip.call("APP_Poll")
        for _ in range(2):
            chip.main_loop()  # new temperatures, the clock has gone on

    def calibrate_voltage(self, chip, low=15, high=60):
        self.assertEqual([self.send(chip, "CAL_ENTER"), self.send(chip, "CAL_MODE_V")], ["ACK:CAL_ENTER_OK", "ACK:CAL_MODE_V_OK"])
        self.apply(chip, volt=low)
        first = self.send(chip, f"CAL_V_LOW:{round(1000 * low)}")
        self.apply(chip, volt=high)
        self.send(chip, f"CAL_V_HIGH:{round(1000 * high)}")
        self.assertRegex(first, r"^ACK:CAL_V_LOW_OK:\d+,\d+$")
        return self.send(chip, "CAL_SAVE")

    def volts(self, chip, volt):
        self.apply(chip, volt=volt)
        chip.from_chip = ""
        chip.main_loop()
        sent = json.loads(chip.from_chip.split("\n")[0])
        return sent["Vin_mV"] / 1000, sent["Vout_mV"] / 1000

    def test_voltage(self):
        chip = self.switch_on()
        self.assertAlmostEqual(self.volts(chip, 75)[0], 75 * 1.05, delta=0.1)
        self.assertEqual(self.calibrate_voltage(chip), "ACK:CAL_SAVE_OK")
        self.assertEqual(self.send(chip, "CAL_EXIT"), "ACK:CAL_EXIT_OK")
        for board in (chip, self.switch_on()):  # at once, and after a reset
            for reading in self.volts(board, 75):
                self.assertAlmostEqual(reading, 75, delta=0.1)

    def test_trips_follow(self):
        """Limit 40 V: nothing at 41.8 V, off at 42.3 V. The control loop does not run here, only the comparators act."""
        chip = self.switch_on()
        self.calibrate_voltage(chip)
        self.send(chip, "CAL_EXIT")
        self.send(chip, "SET_V_MAX:40000")
        self.apply(chip, volt=24)
        self.assertEqual(self.send(chip, "START"), "ACK:START_OK")
        for volt, tripped in ((41.8, 0), (42.3, 1)):
            chip.pins_V["voltageOut"] = volt * 4.7 / 204.7
            chip._update_faults()
            self.assertEqual(chip.get(COMMON + ISR) & 1, tripped, volt)

    def test_nonsense_changes_nothing(self):
        chip = self.switch_on()
        self.calibrate_voltage(chip)
        written = len(self.flash.log)
        self.send(chip, "CAL_ENTER")
        self.assertEqual(self.send(chip, "CAL_SAVE"), "NACK:CAL_SAVE_INCOMPLETE")
        self.apply(chip, volt=15)
        self.send(chip, "CAL_V_LOW:15000")
        self.assertEqual(self.send(chip, "CAL_SAVE"), "NACK:CAL_SAVE_INCOMPLETE")
        self.send(chip, "CAL_V_HIGH:24000")  # forgot to turn the supply up
        self.assertEqual(self.send(chip, "CAL_SAVE"), "NACK:CAL_SAVE_IMPLAUSIBLE")
        self.assertEqual(len(self.flash.log), written)
        for reading in self.volts(chip, 75):
            self.assertAlmostEqual(reading, 75, delta=0.1)

    def test_only_inside_the_wizard(self):
        chip = self.switch_on()
        for command in ("CAL_MODE_V", "CAL_MODE_I", "CAL_V_LOW:15000", "CAL_I_LOW:0", "CAL_SAVE", "CAL_EXIT"):
            self.assertEqual(self.send(chip, command), f"NACK:{command.split(':')[0]}_NOT_CALIBRATING")
        self.send(chip, "CAL_ENTER")
        self.assertEqual(self.send(chip, "CAL_I_LOW:1000"), "NACK:CAL_I_LOW_NOT_CALIBRATING")
        self.send(chip, "CAL_MODE_I")
        self.assertEqual(self.send(chip, "CAL_V_LOW:15000"), "NACK:CAL_V_LOW_NOT_CALIBRATING")

    def test_does_not_start_while_input_and_output_are_connected(self):
        chip = self.switch_on()
        self.send(chip, "CAL_ENTER")
        self.assertEqual(self.send(chip, "START"), "NACK:START_CALIBRATING")
        self.send(chip, "CAL_EXIT")
        self.assertEqual(self.send(chip, "START"), "ACK:START_OK")

    def test_points_of_an_abandoned_wizard_are_gone(self):
        chip = self.switch_on()
        self.send(chip, "CAL_ENTER")
        self.apply(chip, volt=15)
        self.send(chip, "CAL_V_LOW:15000")
        self.send(chip, "CAL_ENTER")
        self.apply(chip, volt=60)
        self.send(chip, "CAL_V_HIGH:60000")
        self.assertEqual(self.send(chip, "CAL_SAVE"), "NACK:CAL_SAVE_INCOMPLETE")

    def test_current_needs_a_current(self):
        chip = self.switch_on()
        self.send(chip, "CAL_ENTER")
        self.send(chip, "CAL_MODE_I")
        self.assertEqual(self.send(chip, "CAL_I_HIGH:5000"), "NACK:CAL_I_HIGH_NOT_RUNNING")
        self.assertRegex(self.send(chip, "CAL_I_LOW:0"), "^ACK:CAL_I_LOW_OK:")

    def test_limits_and_calibration_are_stored_apart(self):
        chip = self.switch_on()
        self.save(chip, self.OLD)
        self.send(chip, "SET_V_MAX:50000")  # only tried, not saved
        self.calibrate_voltage(chip)
        chip = self.switch_on()
        self.assertEqual(self.limits(chip), self.OLD)
        self.save(chip, self.NEW)
        chip = self.switch_on()
        self.assertEqual(self.limits(chip), self.NEW)
        self.assertAlmostEqual(self.volts(chip, 75)[0], 75, delta=0.1)

    def test_calibration_does_not_hide_lost_limits(self):
        self.save(self.switch_on(), self.OLD)
        self.flash.words[min(self.flash.words)] ^= 1 << 5
        chip = self.switch_on()
        self.assertEqual(self.calibrate_voltage(chip), "NACK:CAL_SAVE_SETTINGS_LOST")
        self.send(chip, "CAL_EXIT")
        self.assertEqual(self.send(chip, "START"), "NACK:START_SETTINGS_LOST")

    def test_failed_write_keeps_the_old_calibration(self):
        chip = self.switch_on()
        self.flash.write = lambda address, value: 0
        self.assertEqual(self.calibrate_voltage(chip), "NACK:CAL_SAVE_FAILED")
        self.assertAlmostEqual(self.volts(chip, 75)[0], 75 * 1.05, delta=0.1)

    def test_raw_values_only_while_calibrating(self):
        chip = self.switch_on()
        def raw():
            chip.from_chip = ""
            chip.main_loop()
            return [json.loads(line) for line in chip.from_chip.splitlines() if "cal_raw" in line]
        self.assertEqual(raw(), [])
        self.send(chip, "CAL_ENTER")
        self.apply(chip, volt=60, ampere=0)
        self.assertEqual(raw(), [{"type": "cal_raw", "Vin_raw": 1785, "Vout_raw": 1632, "Ain_raw": 2048, "Aout_raw": 2048}])
        self.send(chip, "CAL_EXIT")
        self.assertEqual(raw(), [])


class WhileCurrentFlows(unittest.TestCase):
    """The same firmware drives the simulated power stage, and the commands come in between."""

    def talk(self, commands, periods, source=battery("vin", 48), before=lambda chip, period: None, sensor_errors={}, vin_V=48):
        """commands: {period: command, or a function that returns it}. Afterwards: self.answers, self.telemetry and self.outputs by period, and the last signals."""
        self.chip, self.answers, self.telemetry, self.outputs = Chip(), [], {}, {}
        self.chip.sensor_errors = sensor_errors
        waiting, calls = sorted(commands.items()), itertools.count()
        for _ in range(2):
            self.chip.main_loop()
        def each_period(period):
            before(self.chip, period)
            if waiting and waiting[0][0] <= period:  # at 100 kHz only every second one comes by
                command = waiting.pop(0)[1]
                self.chip.to_chip += f"CMD:{command() if callable(command) else command}\n".encode()
            if next(calls) % 3 == 0:
                self.chip.poll()
            self.outputs[period] = len(self.chip.outputs)
            *lines, self.chip.from_chip = self.chip.from_chip.split("\n")
            for line in lines:
                if line.startswith("{"):
                    self.telemetry[period] = json.loads(line)
                else:
                    self.answers.append(line)
        return closed_loop(self.chip, source, battery("vout", 23), vin_V, 23, periods, each_period)

    def outputs_between(self, first, last):
        return {count for period, count in self.outputs.items() if first <= period <= last}

    def states(self):
        """Without repetitions."""
        states = [(sent["state"], sent["fault_reason"]) for sent in self.telemetry.values()]
        return [state for state, last in zip(states, [None, *states]) if state != last]

    def test_start_change_the_current_and_stop(self):
        signals = self.talk({5: "SET_V_MAX:29000", 10: "START", 400: "START", 410: "SET_I_MAX:8000"}, 900)
        self.assertEqual(self.answers, ["ACK:SET_V_MAX_OK:29000", "ACK:START_OK", "NACK:START_RUNNING", "ACK:SET_I_MAX_OK:8000"])
        self.assertAlmostEqual(average(signals, "vil#branch"), 8, delta=0.3)
        self.assertEqual(self.states(), [("IDLE", "NONE"), ("STARTING", "NONE"), ("CC", "NONE")])
        sent = list(self.telemetry.values())[-1]
        self.assertAlmostEqual(sent["Vin_mV"], 47900, delta=200)
        self.assertAlmostEqual(sent["Vout_mV"], 23200, delta=200)
        self.assertAlmostEqual(sent["Aout_mA"], 8000, delta=600)
        self.assertAlmostEqual(sent["Ain_mA"], 3900, delta=400)

    def test_output_current_when_stepping_up(self):
        """The voltage limit is close, but the current is what limits."""
        signals = self.talk({5: "SET_V_MAX:24000", 7: "SET_I_MAX:5000", 10: "START"}, 1200, source=battery("vin", 16), vin_V=16)
        self.assertAlmostEqual(average(signals, "vil#branch"), 5 * 23.1 / 15.8, delta=0.4)
        self.assertAlmostEqual((1.66 - average(signals, "isense_out")) / 0.05, 5, delta=0.15)
        self.assertEqual(self.states()[-1], ("CC", "NONE"))

    def test_bidirectional(self):
        """The output battery charges the input battery, then the other way round, without a stop."""
        signals = self.talk({5: "SET_V_MAX:29000", 6: "SET_MODE:1", 7: "SET_I_MIN:-6000", 8: "SET_I_IN_MIN:-2000", 9: "SET_I_MAX:-6000",
                             10: "START", 700: "SET_I_MAX:4000"}, 1200)
        backwards = [sent for period, sent in self.telemetry.items() if 500 < period < 700]
        self.assertAlmostEqual(backwards[-1]["Aout_mA"], -4000, delta=500)  # 25.6 V to 51.2 V: the input gets half the current
        self.assertEqual(backwards[-1]["state"], "REV_I_IN")
        self.assertAlmostEqual((1.66 - average(signals, "isense_out")) / 0.05, 4, delta=0.3)
        self.assertEqual(self.states()[-1], ("CC", "NONE"))

    def test_counts_the_charge_until_it_is_reset(self):
        """The inductor sensor shows 0.3 A too much, so 8.3 A are asked for. The counter knows its zero from before the start."""
        clock_ms = {}
        def note_the_time(chip, period):
            chip.sensor_zeros_V = {"currentL": -0.3 * 0.05}
            clock_ms[period], = struct.unpack("<I", chip._cpu.mem_read(chip.symbols["uwTick"], 4))
        self.talk({5: "SET_V_MAX:29000", 6: "SET_I_MAX:8300", 60: "START", 800: "COUNTER_RESET", 1000: "STOP"}, 1100, before=note_the_time)
        self.assertIn("ACK:COUNTER_RESET_OK", self.answers)
        names = ("Qin_mAh", "Qout_mAh", "Ein_mWh", "Eout_mWh")
        def counted(first, last):
            """Per hour."""
            chosen = [period for period in self.telemetry if first < period < last]
            start, end = (self.telemetry[chosen[i]] for i in (0, -1))
            hours = (clock_ms[chosen[-1]] - clock_ms[chosen[0]]) / 3.6e6
            return hours, [(end[name] - start[name]) / hours for name in names]
        for first, last in ((500, 790), (810, 990)):
            hours, got = counted(first, last)
            for name, value, expected in zip(names, got, (3900, 8000, 187000, 185000)):
                self.assertAlmostEqual(value, expected, delta=0.015 * expected + 1.1 / hours, msg=name)  # whole mAh and mWh
        self.assertEqual(counted(1010, 1100)[1], [0, 0, 0, 0])
        before, after = (max(sent["Eout_mWh"] for period, sent in self.telemetry.items() if first < period < first + 60) for first in (730, 810))
        self.assertGreater(before, 2 * after)

    def test_stop_and_start_again(self):
        self.talk({5: "START", 400: "STOP", 500: "START"}, 900)
        self.assertEqual(self.answers, ["ACK:START_OK", "ACK:STOP_OK", "ACK:START_OK"])
        self.assertEqual((self.outputs_between(300, 399), self.outputs_between(410, 499), self.outputs_between(800, 899)), ({4}, {0}, {4}))

    def test_saving_switches_off_first(self):
        """The emulator raises an error when the flash is written while an output is on."""
        self.talk({5: "SET_I_MAX:8000", 10: "START", 400: "LIMITS_SAVE", 500: "START"}, 900)
        self.assertEqual(self.answers, ["ACK:SET_I_MAX_OK:8000", "ACK:START_OK", "ACK:LIMITS_SAVE_OK", "ACK:START_OK"])
        self.assertEqual((self.outputs_between(300, 399), self.outputs_between(410, 499), self.outputs_between(800, 899)), ({4}, {0}, {4}))

    def test_calibrate_the_current(self):
        """The dashboard's way: start, 1 A, 8 A, each with what a multimeter at the output shows, save, start again. It shows the
        mean. The ADC catches the output current at the lowest point of its ripple, here 0.2 A lower because no cable
        smooths it."""
        errors = {"currentL": 1.045, "currentOut": 0.965}
        def flowing(milliampere):
            signals = self.talk({5: f"SET_I_MAX:{milliampere}", 10: "START"}, 1200, sensor_errors=errors)
            return (1.66 - average(signals, "isense_out")) / 0.05
        low_A, high_A = flowing(1000), flowing(8000)
        signals = self.talk({5: "SET_I_MAX:1000", 10: "CAL_ENTER", 15: "CAL_MODE_I", 20: "START", 1200: f"CAL_I_LOW:{round(1000 * low_A)}",
                             1210: "SET_I_MAX:8000", 2700: f"CAL_I_HIGH:{round(1000 * high_A)}", 2710: "CAL_SAVE", 2800: "CAL_EXIT", 2810: "START"},
                            4000, sensor_errors=errors)
        self.assertRegex(" ".join(self.answers), r"CAL_I_LOW_OK:\d+,\d+ .*CAL_I_HIGH_OK:\d+,\d+ ACK:CAL_SAVE_OK ACK:CAL_EXIT_OK ACK:START_OK$")
        self.assertLess(high_A, 7.8)
        self.assertAlmostEqual(average(signals, "vil#branch"), 8, delta=0.06)
        self.assertAlmostEqual(list(self.telemetry.values())[-1]["Aout_mA"], 8000, delta=60)

    def test_calibration_needs_the_same_current_in_both_sensors(self):
        """Stepping up, the output gets less than the inductor."""
        self.talk({5: "SET_V_MAX:29000", 10: "CAL_ENTER", 15: "CAL_MODE_I", 20: "START", 400: "CAL_I_LOW:1000", 410: "CAL_EXIT"}, 500,
                  source=battery("vin", 16), vin_V=16)
        self.assertEqual(self.answers[-2:], ["NACK:CAL_I_LOW_NOT_STEPPING_DOWN", "ACK:CAL_EXIT_OK"])
        self.assertEqual((self.outputs_between(300, 399), self.outputs_between(450, 499)), ({4}, {0}))

    def test_limits_reach_the_converter_and_stay_while_it_runs(self):
        first = ("SET_V_MAX:25000", "SET_V_MIN:20000", "SET_VIN_MAX:60000", "SET_I_MAX:7000", "START")
        then = ("SET_V_MAX:30000", "SET_V_MIN:14000", "SET_VIN_MAX:80000", "SET_MODE:1", "SET_I_MIN:-100")
        self.talk({5 + 5 * i: command for i, command in enumerate(first)} | {400 + 5 * i: command for i, command in enumerate(then)}, 450)
        self.assertEqual([round(value, 3) for value in self.chip.limits], [20, 60, 0, 25, 20, 0, 7, 0, 20])
        self.assertEqual(self.answers[5:], [f"NACK:{command.split(':')[0]}_RUNNING" for command in then])  # the trips are set for the old ones

    def test_trip_is_reported_and_only_a_command_clears_it(self):
        def spike(chip, period):
            if period in (400, 401) and chip.state == "running":
                chip.pins_V["voltageOut"] = 3.2
        self.talk({5: "SET_V_MAX:29000", 10: "START", 600: "RESET_FAULT"}, 900, before=spike)
        self.assertEqual(self.states(), [("IDLE", "NONE"), ("STARTING", "NONE"), ("CC", "NONE"), ("FAULT", "OUTPUT_OVERVOLTAGE"), ("IDLE", "NONE")])
        self.assertEqual(self.outputs_between(402, 899), {0})

    def test_state_names_the_limit(self):
        self.talk({5: "SET_V_MAX:23100", 10: "SET_I_MAX:10000", 15: "START"}, 700)
        self.assertEqual(self.states()[-1], ("CV", "NONE"))
        self.talk({5: "SET_V_MIN:47950", 10: "SET_I_MAX:10000", 15: "START"}, 700)
        self.assertEqual(self.states()[-1], ("BROWNOUT", "NONE"))


if __name__ == "__main__":
    unittest.main()
