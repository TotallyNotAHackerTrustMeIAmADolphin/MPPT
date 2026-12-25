"""scripts/mppt_tool.py talks to the finished firmware. Only the USB between them is missing."""
import contextlib
import io
import itertools
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
from chip import Chip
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
        for command in ("GET_LIMITS", "RESET_FAULT", "SET_MODE:2", "SET_I_MAX:5000", "CAL_ENTER", "LIMITS_SAVE", "STOP", "START:1"):
            self.send(command)
            self.assertEqual((self.chip.state, self.chip.outputs), ("off", set()), command)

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
                                                                "Imax": 20000, "Imin": -500, "IinMin": -500})

    def test_unknown_and_unreadable(self):
        self.assertEqual(self.send("CAL_ENTER"), "NACK:CAL_ENTER_UNKNOWN")
        self.assertEqual(self.send("X" * 80), "NACK:LINE_UNREADABLE")

    def test_modes_that_are_not_built_do_not_start(self):
        for mode in (0, 1):
            self.send(f"SET_MODE:{mode}")
            self.assertEqual(self.send("START"), "NACK:START_MODE_NOT_BUILT")
        self.assertEqual(self.chip.state, "off")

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


class WhileCurrentFlows(unittest.TestCase):
    """The same firmware drives the simulated power stage, and the commands come in between."""

    def talk(self, commands, periods, source=battery("vin", 48), before=lambda chip, period: None):
        """commands: {period: command}. Afterwards: self.answers, self.telemetry and self.outputs by period, and the last signals."""
        self.chip, self.answers, self.telemetry, self.outputs = Chip(), [], {}, {}
        waiting, calls = sorted(commands.items()), itertools.count()
        for _ in range(2):
            self.chip.main_loop()
        def each_period(period):
            before(self.chip, period)
            if waiting and waiting[0][0] <= period:  # at 100 kHz only every second one comes by
                self.chip.to_chip += f"CMD:{waiting.pop(0)[1]}\n".encode()
            if next(calls) % 3 == 0:
                self.chip.poll()
            self.outputs[period] = len(self.chip.outputs)
            *lines, self.chip.from_chip = self.chip.from_chip.split("\n")
            for line in lines:
                if line.startswith("{"):
                    self.telemetry[period] = json.loads(line)
                else:
                    self.answers.append(line)
        return closed_loop(self.chip, source, battery("vout", 23), 48, 23, periods, each_period)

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

    def test_stop_and_start_again(self):
        self.talk({5: "START", 400: "STOP", 500: "START"}, 900)
        self.assertEqual(self.answers, ["ACK:START_OK", "ACK:STOP_OK", "ACK:START_OK"])
        self.assertEqual((self.outputs_between(300, 399), self.outputs_between(410, 499), self.outputs_between(800, 899)), ({4}, {0}, {4}))

    def test_limits_reach_the_converter_and_stay_while_it_runs(self):
        first = ("SET_V_MAX:25000", "SET_V_MIN:20000", "SET_VIN_MAX:60000", "SET_I_MAX:7000", "START")
        then = ("SET_V_MAX:30000", "SET_V_MIN:14000", "SET_VIN_MAX:80000", "SET_MODE:1", "SET_I_MIN:-100")
        self.talk({5 + 5 * i: command for i, command in enumerate(first)} | {400 + 5 * i: command for i, command in enumerate(then)}, 450)
        self.assertEqual([round(value, 3) for value in self.chip.limits], [20, 60, 0, 25, 20])
        self.assertAlmostEqual(self.chip.request_A, 7, places=3)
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
