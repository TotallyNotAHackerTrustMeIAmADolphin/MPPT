"""Commands and messages of docs/PROTOCOL.md, without the chip."""
import ctypes as C
import json
import random
import unittest

import test_firmware
from test_counter import Counter

(UNKNOWN, SET, INVALID, GET_LIMITS, START, STOP, RESET_FAULT, LIMITS_SAVE, CAL_ENTER, CAL_EXIT, CAL_MODE_V, CAL_MODE_I, CAL_POINT,
 CAL_SAVE, COUNTER_RESET) = range(15)
SETTINGS = ("mode", "Vmax", "Vmin", "VinMax", "Imax", "Imin", "IinMin", "Autostart", "VoutMin", "IinMax")


class Line(C.Structure):
    _fields_ = [("text", C.c_char * 64), ("length", C.c_uint8), ("unreadable", C.c_bool)]


class Settings(C.Structure):
    _fields_ = [(name, C.c_int32) for name in SETTINGS]


class Command(C.Structure):
    _fields_ = [("id", C.c_int), ("name", C.c_char * 32), ("setting", C.c_size_t), ("point", C.c_size_t), ("value", C.c_int32)]


class Telemetry(C.Structure):
    _fields_ = [(name, C.c_float) for name in ("voltageIn_V", "voltageOut_V", "currentIn_A", "currentOut_A", "ratio", "temperature_C", "trackerStep_V")] + [
        ("state", C.c_char_p), ("fault", C.c_char_p), ("counter", C.POINTER(Counter))]


def setUpModule():
    global control
    control = test_firmware.build_control()
    control.PROTOCOL_Receive.argtypes = [C.POINTER(Line), C.c_char]
    control.PROTOCOL_Receive.restype = C.c_bool
    control.PROTOCOL_Parse.argtypes = [C.c_char_p]
    control.PROTOCOL_Parse.restype = Command


def receive(data):
    """-> the lines, None = unreadable"""
    line, lines = Line(), []
    for byte in data:
        if control.PROTOCOL_Receive(line, bytes([byte])):
            lines.append(None if line.unreadable else line.text)
            line = Line()
    return lines


def parse(text):
    command = control.PROTOCOL_Parse(text.encode())
    return command.id, command.value


class Commands(unittest.TestCase):
    def test_lines(self):
        self.assertEqual(receive(b"CMD:STOP\r\n\nCMD:START\n"), [b"CMD:STOP", b"CMD:START"])

    def test_half_a_number_is_not_a_limit(self):
        self.assertEqual(receive(b"CMD:SET_V_MAX:24\x00000\n"), [None])
        self.assertEqual(receive(b"CMD:SET_V_MAX:" + b"0" * 60 + b"24000\nCMD:STOP\n"), [None, b"CMD:STOP"])

    def test_every_setting(self):
        for name, setting, low, high in (("SET_MODE", "mode", 0, 4), ("SET_V_MAX", "Vmax", 0, 80000), ("SET_V_MIN", "Vmin", 12500, 80000),
                                         ("SET_VIN_MAX", "VinMax", 12500, 80000), ("SET_I_MAX", "Imax", -20000, 20000),
                                         ("SET_I_MIN", "Imin", -20000, 0), ("SET_I_IN_MIN", "IinMin", -20000, 0), ("SET_V_OUT_MIN", "VoutMin", 0, 80000),
                                         ("SET_I_IN_MAX", "IinMax", 0, 20000), ("SET_AUTOSTART", "Autostart", 0, 1)):
            for value in (low, high):
                command = control.PROTOCOL_Parse(f"CMD:{name}:{value}".encode())
                self.assertEqual((command.id, command.setting, command.value), (SET, getattr(Settings, setting).offset, value))
            if name in ("SET_MODE", "SET_AUTOSTART"):
                self.assertEqual((parse(f"CMD:{name}:{high + 1}")[0], parse(f"CMD:{name}:-1")[0]), (INVALID, INVALID))
            else:
                self.assertEqual((parse(f"CMD:{name}:{low - 1}"), parse(f"CMD:{name}:{high + 1}")), ((SET, low), (SET, high)))

    def test_what_is_no_number_sets_nothing(self):
        """The old firmware took all of these as 0 or as the part before the mistake. The dashboard sends NaN for an empty field."""
        for value in ("NaN", "", "-", "24.5", "24000x", "24000:1", "99999999999", "0x10"):
            self.assertEqual(parse(f"CMD:SET_V_MAX:{value}")[0], INVALID, value)
        self.assertEqual(parse("CMD:SET_V_MAX")[0], INVALID)

    def test_only_the_whole_command_starts(self):
        self.assertEqual([parse(f"CMD:{name}")[0] for name in ("GET_LIMITS", "START", "STOP", "RESET_FAULT")], [GET_LIMITS, START, STOP, RESET_FAULT])
        for text in ("CMD:START:1", "CMD:STAR", "CMD:STARTS", "CMD:start", "START", "CMD:", "", "CMD::", "CMD:CAL_START", "CMD:" + "X" * 59):
            self.assertEqual(parse(text)[0], UNKNOWN, text)

    def test_calibration(self):
        names = ("LIMITS_SAVE", "CAL_ENTER", "CAL_EXIT", "CAL_MODE_V", "CAL_MODE_I", "CAL_SAVE", "COUNTER_RESET")
        self.assertEqual([parse(f"CMD:{name}")[0] for name in names], [LIMITS_SAVE, CAL_ENTER, CAL_EXIT, CAL_MODE_V, CAL_MODE_I, CAL_SAVE, COUNTER_RESET])
        for point, (name, most) in enumerate((("CAL_V_LOW", 80000), ("CAL_V_HIGH", 80000), ("CAL_I_LOW", 20000), ("CAL_I_HIGH", 20000))):
            command = control.PROTOCOL_Parse(f"CMD:{name}:{most}".encode())
            self.assertEqual((command.id, command.point, command.value), (CAL_POINT, point, most))
            for value in ("-1", most + 1, "15.0", "NaN", ""):  # not moved to the border like a limit: that would be another voltage
                self.assertEqual(parse(f"CMD:{name}:{value}")[0], INVALID)

    def test_random_characters_start_nothing(self):
        chance = random.Random(1)
        parts = [b"CMD:", b"SET_V_MAX", b"STOP", b":", b"-", b"9", b"99999", b"\n", b"\0", b"\xff", b" ", b"A" * 40]
        for line in receive(b"".join(chance.choice(parts) for _ in range(20000))):
            if line is not None:
                command = control.PROTOCOL_Parse(line)
                self.assertNotEqual(command.id, START)
                self.assertTrue(command.id != SET or 0 <= command.value <= 80000)


class Messages(unittest.TestCase):
    def telemetry(self, *values, state=b"CC", fault=b"NONE", counter=Counter(), step_V=0):
        text = C.create_string_buffer(400)
        length = control.PROTOCOL_WriteTelemetry(text, C.c_size_t(400), C.byref(Telemetry(*values, step_V, state, fault, C.pointer(counter))))
        self.assertEqual((length, text.value[-1:]), (len(text.value), b"\n"))
        return json.loads(text.value)

    def test_buck(self):
        sent = self.telemetry(48, 24, 5, 9.8, 0.5, 40.4, counter=Counter(0, 3599999999, -7200000000, 3600000 * 1500, -1))
        self.assertEqual(sent, {"type": "telemetry", "Vin_mV": 48000, "Vout_mV": 24000, "Ain_mA": 5000, "Aout_mA": 9800, "Win_mW": 240000,
                                "Wout_mW": 235200, "duty_x100": 5000, "mppt_step": 0, "eff": 98, "temp_C": 40, "state": "CC", "fault_reason": "NONE", "Qin_mAh": 0,
                                "Qout_mAh": -2, "Ein_mWh": 1500, "Eout_mWh": 0})

    def test_step_of_the_tracker(self):
        self.assertEqual([self.telemetry(48, 24, 5, 9.8, 0.5, 40, step_V=step_V)["mppt_step"] for step_V in (0.42, -0.42)], [420, -420])

    def test_boost(self):
        sent = self.telemetry(24, 48, 10, 4.8, 2, 40)
        self.assertEqual((sent["Ain_mA"], sent["duty_x100"], sent["eff"]), (10000, 20000, 96))

    def test_off(self):
        sent = self.telemetry(24, 0, 0, 0.01, 0, -20)
        self.assertEqual((sent["Ain_mA"], sent["eff"], sent["temp_C"]), (0, 0, -20))

    def test_longest_message_fits(self):
        most = -2 ** 31
        self.telemetry(-80.123, -80.123, -32.123, -32.123, 8, -101, state=b"REV_BROWNOUT", fault=b"OUTPUT_OVERVOLTAGE",
                       counter=Counter(0, most * 3600000000, most * 3600000000, most * 3600000, most * 3600000))

    def test_limits(self):
        text = C.create_string_buffer(320)
        control.PROTOCOL_WriteLimits(text, C.c_size_t(320), C.byref(Settings(2, 24000, 14000, 80000, 2000, -500, -500, 1, 21000, 9000)))
        self.assertEqual(json.loads(text.value), {"type": "limits", **dict(zip(SETTINGS, (2, 24000, 14000, 80000, 2000, -500, -500, 1, 21000, 9000)))})


if __name__ == "__main__":
    unittest.main()
