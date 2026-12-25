"""The solar modes in the finished firmware: one or two boards, each with its own panel, charge one battery.

Averaged over a period: the ratio that the firmware sets moves the inductor current, and the currents charge and empty the banks.
test_chip.py and test_tracker.py have the switching. Without it a second of sun takes half a minute instead of an hour.
"""
import ctypes as C
import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "sim"))
from chip import Chip
from test_firmware import Converter, Duty, StartPulse
from solar_panel import SolarPanel

BANK_F = 1.72e-3
INDUCTOR_H = 15e-6
CABLE_OHM = 0.02  # from each board to the battery
BATTERY_OHM = 0.02
TICKS_PER_s = 5.44e9
FULL_V = 57.0
HIGH_A, HIGH_B = 0, 2  # control/start_test.h
MODES = {"sweep": 0, "no sweep": 3, "classic": 4}


class Board:
    def __init__(self, mode, light=1000, battery_V=51.2, reads_V=1.0, noise_counts=0, panel=None, seed=1):
        """reads_V: what its V_OUT sensor shows of the true value, for boards that do not agree. noise_counts: rms per conversion"""
        self.noise_V, self.random = noise_counts * 3.32 / 4096, random.Random(seed)
        self.panel, self.reads_V = panel or SolarPanel(), reads_V
        self.panel.shine(light)
        self.voltageIn_V, self.voltageOut_V, self.current_A, self.currentOut_A = self.panel.open_V, battery_V, 0.0, 0.0
        self.time_s = self.gave_J = 0.0
        self.chip = Chip()
        self.ratios = self.chip.symbols["converter"] + Converter.running.offset
        self.sense()
        for command in ("SET_V_OUT_MIN:40000", f"SET_V_MAX:{FULL_V * 1000:.0f}", "SET_I_MAX:20000", f"SET_MODE:{mode}"):
            self.send(command)

    def send(self, command):
        self.chip.to_chip += f"CMD:{command}\n".encode()
        self.main_loop()
        self.period()  # the interrupt measures the temperatures, without them it does not start

    def main_loop(self, time_ms=1):
        self.chip.time_passes_when_read = self.chip.state != "running"  # the start waits, after it the time is the one of the panel
        self.chip.temperature_is_due()
        self.chip._tick(ticks=time_ms)
        self.poll()

    def poll(self):
        self.chip.call("APP_Poll")
        self.chip.call("COMMS_Poll")

    def duty(self):
        return Duty.from_buffer_copy(self.chip._cpu.mem_read(self.ratios, C.sizeof(Duty)))

    def pulse_A(self):
        """The test at the start switches on one high side at a time and expects a current, but only downhill."""
        pulse = StartPulse.from_buffer_copy(self.chip._cpu.mem_read(self.chip.symbols["pulse"], C.sizeof(StartPulse)))
        downhill_V = self.voltageIn_V - self.voltageOut_V
        conducts = pulse.fet == HIGH_A and downhill_V > 0 or pulse.fet == HIGH_B and downhill_V < 0
        return downhill_V * pulse.length_us * 1e-6 / INDUCTOR_H if conducts and self.chip.outputs else 0.0

    def sense(self):
        delivered = min(self.voltageIn_V / self.voltageOut_V, 1)
        rising_V = self.voltageIn_V * (1 - delivered) or (self.voltageIn_V - self.voltageOut_V) * self.voltageOut_V / self.voltageIn_V
        if self.chip.state == "testing FETs":
            self.current_A = self.pulse_A()
        quarterRipple_A = rising_V * self.duty().period_ticks / TICKS_PER_s / INDUCTOR_H / 4
        self.chip.pins_V.update(currentL=1.66 - 0.05 * self.current_A, currentRipple=1.66 - 0.05 * (self.current_A - quarterRipple_A),
                                currentOut=1.66 - 0.05 * self.currentOut_A,
                                voltageIn=self.voltageIn_V * 4.7 / 204.7, voltageOut=self.voltageOut_V * self.reads_V * 4.7 / 204.7)
        for pin in self.chip.pins_V if self.noise_V else ():
            conversions = 8 if pin.startswith("voltage") else 1
            self.chip.pins_V[pin] += self.random.gauss(0, self.noise_V / conversions ** 0.5)

    def period(self):
        self.sense()
        self.chip.measure()
        running = self.chip.state == "running"
        duty = self.duty()
        self.chip.period()
        period_s, input_A, output_A = 5e-6, 0.0, 0.0
        if running:
            period_s = duty.period_ticks / TICKS_PER_s
            buck = duty.ratio <= 1
            inductor_V = duty.ratio * self.voltageIn_V - self.voltageOut_V if buck else self.voltageIn_V - self.voltageOut_V / duty.ratio
            self.current_A += inductor_V * period_s / INDUCTOR_H
            input_A, output_A = self.current_A * min(duty.ratio, 1), self.current_A / max(duty.ratio, 1)
        else:
            self.current_A = 0.0
        panel_A = self.panel.current_A(self.voltageIn_V)
        self.gave_J += self.voltageIn_V * panel_A * period_s
        self.voltageIn_V = min(self.voltageIn_V + (panel_A - input_A) * period_s / BANK_F, self.panel.open_V)
        self.voltageOut_V += (output_A - self.currentOut_A) * period_s / BANK_F
        self.time_s += period_s

    def telemetry(self):
        lines = [line for line in self.chip.from_chip.split("\n")[:-1] if line.startswith('{"type":"telemetry"')]
        return json.loads(lines[-1])


class Battery:
    def __init__(self, *boards, voltage_V=51.2, start=True):
        self.boards, self.voltage_V, self.connected = boards, voltage_V, True
        self.now_s, self.highest_V, self.lowest_A = 0.0, 0.0, 0.0
        for board in boards if start else ():
            board.send("START")

    def run(self, duration_ms, rounds=1):
        """Returns the part of the possible energy that each panel gave, in %. rounds of the main loop per ms: 8 or so on a real chip"""
        for board in self.boards:
            board.gave_J = 0.0
        for _ in range(duration_ms):
            for part in range(rounds):
                self.now_s += 1e-3 / rounds
                for board in self.boards:
                    board.poll() if part else board.main_loop()
                while (board := min(self.boards, key=lambda board: board.time_s)).time_s < self.now_s:
                    self.share()
                    board.period()
                    self.highest_V = max(self.highest_V, board.voltageOut_V)
                    self.lowest_A = min(self.lowest_A, board.currentOut_A)
        return [100 * board.gave_J / (board.panel.best_W * duration_ms * 1e-3) for board in self.boards]

    def share(self):
        """The common point of the cables. Without the battery the boards only see each other."""
        inflow = sum(board.voltageOut_V / CABLE_OHM for board in self.boards) + (self.voltage_V / BATTERY_OHM if self.connected else 0)
        common_V = inflow / (len(self.boards) / CABLE_OHM + (1 / BATTERY_OHM if self.connected else 0))
        for board in self.boards:
            board.currentOut_A = (board.voltageOut_V - common_V) / CABLE_OHM


class OneBoard(unittest.TestCase):
    def test_finds_the_maximum(self):
        for name, mode in MODES.items():
            with self.subTest(name):
                board = Board(mode)
                battery = Battery(board)
                battery.run(150)
                self.assertGreater(battery.run(100)[0], 98.5)
                sent = board.telemetry()
                self.assertEqual((board.chip.state, sent["state"]), ("running", "MPPT"))
                self.assertGreater(abs(sent["mppt_step"]), 200)

    def mean_share(self, mode, light, **panel):
        """With 10 counts rms, 0.16 A and 0.12 V. One sequence of noise gives anything from 83 to 99.9 %, so the mean of four counts."""
        shares = []
        for seed in range(1, 5):
            battery = Battery(Board(MODES[mode], light=light, noise_counts=10, panel=SolarPanel(**panel), seed=seed))
            battery.run(80, rounds=8)
            shares += battery.run(40, rounds=8)
        return sum(shares) / len(shares)

    def test_small_panel(self):
        """52 W, best at 18 V."""
        self.assertGreater(self.mean_share("sweep", 1000, open_V=22, short_A=3), 92)

    def test_small_panel_in_weak_light(self):
        """It gives 0.6 A, four times the noise."""
        self.assertGreater(self.mean_share("sweep", 200, open_V=22, short_A=3), 90)

    def test_noise(self):
        """The panel gives 2.4 A. With single samples instead of their mean the tracker got 73 to 81 %."""
        self.assertGreater(self.mean_share("no sweep", 200), 90)


class Night(unittest.TestCase):
    """The converter needs a few watts, and in the dark the battery would have to give them."""

    def setUp(self):
        self.board = Board(3, light=5)  # a sweep does not survive the jumps in time
        self.battery = Battery(self.board)
        self.battery.run(150)  # until the bank is empty

    def pass_time(self, time_s):
        """In jumps of 100 ms, 10 s of periods would take minutes. While it runs in the dark it sees no current all the time."""
        for _ in range(round(time_s * 10)):
            self.board.main_loop(time_ms=100)
            for _ in range({"running": 2, "off": 1}.get(self.board.chip.state, 200)):
                self.battery.share()
                if self.board.chip.state == "running":
                    self.board.current_A, self.board.voltageIn_V = 0.0, self.board.chip.limits[0]
                self.board.period()

    def test_sleeps_and_wakes_up(self):
        self.assertEqual(self.board.chip.state, "running")
        self.pass_time(12)
        self.assertEqual((self.board.chip.state, self.board.telemetry()["state"], self.board.telemetry()["fault_reason"]), ("off", "WAITING", "NONE"))
        self.board.panel.shine(1000)
        self.pass_time(50)
        self.assertEqual(self.board.chip.state, "off")
        self.pass_time(12)
        self.assertEqual(self.board.chip.state, "running")

    def test_stop_ends_the_waiting(self):
        self.pass_time(12)
        self.board.send("STOP")
        self.pass_time(70)
        self.assertEqual((self.board.chip.state, self.board.telemetry()["state"]), ("off", "IDLE"))


class TwoBoards(unittest.TestCase):
    def test_each_finds_its_own_maximum(self):
        """One stands in partial shade, where only the sweep finds it."""
        boards = Board(0), Board(0, light=(1000, 1000, 200))
        battery = Battery(*boards)
        battery.run(200)
        for share in battery.run(80):
            self.assertGreater(share, 98)

    def test_bms_opens(self):
        """Nobody takes the current of the two any more, they only see each other."""
        boards = Board(3), Board(3)
        battery = Battery(*boards)
        battery.run(40)
        self.assertGreater(min(board.currentOut_A for board in boards), 5)
        battery.connected = False
        battery.run(20)
        self.assertLess(battery.highest_V, FULL_V + 3)
        self.assertGreater(battery.lowest_A, -3)

    def test_full_battery(self):
        """They do not agree about the voltage by 0.5 %, so one of them does the work. It must be calm."""
        boards = Board(0), Board(0, reads_V=1.005)
        battery = Battery(*boards, voltage_V=FULL_V - 0.05)
        battery.run(60)
        battery.highest_V, battery.lowest_A = 0, 0
        currents_A = []
        for _ in range(40):
            battery.run(1)
            currents_A.append(boards[0].currentOut_A)
        self.assertEqual({board.chip.state for board in boards}, {"running"})
        self.assertLess(battery.highest_V, FULL_V + 0.2)
        self.assertGreater(battery.lowest_A, -0.5)
        self.assertLess(max(currents_A) - min(currents_A), 1)

    def test_one_panel_in_the_dark(self):
        """Its board takes nothing from the other one, and switches off after 10 s."""
        boards = Board(0), Board(0, light=5)
        battery = Battery(*boards)
        battery.run(150)
        self.assertGreater(battery.run(50)[0], 98.5)
        self.assertGreater(boards[1].currentOut_A, -0.3)
        self.assertGreater(battery.lowest_A, -3)


if __name__ == "__main__":
    unittest.main()
