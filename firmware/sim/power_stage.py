"""Power stage of the v1.4 board in ngspice, with ideal switches. The gates follow the compare values of control/modulator.c.

Same parts as hardware/sim/power_stage.asc, without what only matters for spikes (hot loop, gate resistors, capacitor ESL).
ngspice runs as a library inside this process and asks for the gate signals through a callback.
"""
import ctypes as C
import bisect
import ctypes.util
import math
import os
import sys

PERIOD_TICKS = 27264  # must match control/modulator.h, tests check it
PERIOD_s = PERIOD_TICKS / 5.44e9
DEAD_TIME_s = 80e-9
TRIP_DELAY_s = 73e-9  # comparator and HRTIM 31 ns, driver 30 ns, both the maximum, and 12 ns until the FET is off
VREF_V = 3.32

NETLIST = """openMPPT v1.4 power stage
{source}
Rfuse_in vin_plug in 2m
Cin_bulk in a1 1320u ic={vin_V}
Rin_bulk a1 0 11.75m
Cin_poly in a2 400u ic={vin_V}
Rin_poly a2 0 8.75m
Cin_cer in a3 5.3u ic={vin_V}
Rin_cer a3 0 0.75m
* gate signals, 1 = on
Vha ha 0 dc 0 external
Vla la 0 dc 0 external
Vhb hb 0 dc 0 external
Vlb lb 0 dc 0 external
* leg A: Q201 high, Q202 low. leg B: Q203 high, Q204 low
S1 in vsa ha 0 fet
S2 vsa 0 la 0 fet
S3 out vsb hb 0 fet
S4 vsb 0 lb 0 fet
D1 vsa in body
D2 0 vsa body
D3 vsb out body
D4 0 vsb body
* inductor with saturation: V(flux) in uVs, flux = 750 uVs * tanh(I / 50 A)
Vil vsa l1 0
Rshunt_l l1 l2 2.7m
Bl l2 vsb I = 50 * atanh(max(-0.9999, min(0.9999, V(flux) / 750)))
Bflux 0 flux I = V(l2, vsb)
Cflux flux 0 1u ic={flux0}
Rflux flux 0 1g
Cout_cer out b3 5.3u ic={vout_V}
Rout_cer b3 0 0.75m
Cout_poly out b2 400u ic={vout_V}
Rout_poly b2 0 8.75m
Cout_bulk out b1 1320u ic={vout_V}
Rout_bulk b1 0 11.75m
Rshunt_out out vout_plug 0.5m
{load}
* both current signals are inverted, 50 mV/A around 1.66 V, and clip at the output swing of the INA241
Bsense_l s1 0 V = max(0.02, min(3.12, 1.66 - 0.05 * I(Vil)))
Rsense_l s1 isense_l 245
Csense_l isense_l 0 1n ic={sense0}
Bsense_out s2 0 V = max(0.02, min(3.12, 1.66 - 100 * V(out, vout_plug)))
Rsense_out s2 isense_out 245
Csense_out isense_out 0 1n ic=1.66
Rdiv_in1 in vsense_in 200k
Rdiv_in2 vsense_in 0 4.7k
Cdiv_in vsense_in 0 10n ic={vdiv_in}
Rdiv_out1 out vsense_out 200k
Rdiv_out2 vsense_out 0 4.7k
Cdiv_out vsense_out 0 10n ic={vdiv_out}
.model fet sw(ron=4m roff=1meg vt=0.5 vh=0.1)
.model connect sw(ron=1m roff=1meg vt=0.5 vh=0.1)
.model oneway d(is=1n n=1 rs=1m)
.model body d(is=40.6p n=1.12 rs=1m cjo=3n vj=2.5 m=0.5)
.options method=gear reltol=1e-3 abstol=1u vntol=100u itl4=50
.save time i(vil) v(in) v(out) v(vin_plug) v(vout_plug) v(isense_l) v(isense_out) v(vsense_in) v(vsense_out)
.tran 50n {stop_s} {start_s} 100n uic
.end"""


# What can be connected to a port. The cables are left out where something is unplugged while current flows.
def supply(voltage_V, current_A=0):
    return f"Vin src 0 {voltage_V}\nRsrc src src1 15m\nLcable_in src1 vin_plug 1u ic={current_A}"


def supply_without_sink(voltage_V):
    """A lab supply or panel: it cannot take current back."""
    return f"Vin src 0 {voltage_V + 0.7}\nDsrc src src1 oneway\nRsrc src1 vin_plug 15m"


def resistor(ohm, current_A=0):
    return f"Lcable_out vout_plug load0 1u ic={current_A}\nRcable_out load0 load 5m\nRload load 0 {ohm}"


def switched_load(port, ohm, until_s=1):
    """A resistor on either port, disconnected at until_s. 300 ohm stay."""
    return (f"Lload_{port} {port}_plug {port}l 0.2u\nRstay_{port} {port}l 0 300\nRload_{port} {port}l {port}l1 {ohm}\n"
            f"Vload_{port} {port}s 0 pwl(0 1 {until_s} 1 {until_s + 1e-6} 0)\nSload_{port} {port}l1 0 {port}s 0 connect")


def weak_supply(voltage_V, ohm):
    """Like a panel: its voltage falls with the current."""
    return f"Vin src 0 {voltage_V}\nRsrc src vin_plug {ohm}"


def battery(port, voltage_V, unplugged_s=None, plugged_s=None):
    """voltage_V may be a waveform. plugged_s: the BMS reconnects it."""
    unplug = "1" if unplugged_s is None else f"pwl(0 1 {unplugged_s} 1 {unplugged_s + 1e-6} 0"
    if plugged_s:
        unplug += f" {plugged_s} 0 {plugged_s + 1e-6} 1"
    unplug += ")" if unplugged_s else ""
    return (f"Vbat_{port} {port}bat 0 {voltage_V}\nRbat_{port} {port}bat {port}bat1 20m\n"
            f"Vplug_{port} {port}plug 0 {unplug}\nSplug_{port} {port}bat1 {port}_plug {port}plug 0 connect")


def motor(port, emf_V, flywheel_F, current_A=0):
    """A DC motor, or a BLDC motor behind its own bridge: 0.1 ohm, 100 uH and a back-EMF that follows the speed. The flywheel is
    a capacitor: drive current speeds it up, brake current slows it down. 100 kg at 25 km/h and 48 V would be about 2 F."""
    return (f"Lmotor {port}_plug {port}m1 100u ic={current_A}\nRmotor {port}m1 {port}emf 0.1\n"
            f"Cmotor {port}emf 0 {flywheel_F} ic={emf_V}")


def turned_motor(port, emf_V):
    """The road turns the motor, whatever the converter does. emf_V may be a waveform."""
    return f"Lmotor {port}_plug {port}m1 100u\nRmotor {port}m1 {port}emf 0.1\nVemf {port}emf 0 {emf_V}"


def short(port, at_s, ohm=0.01):
    """Across a port, on top of what is connected there."""
    return (f"\nVshort {port}sh 0 pwl(0 0 {at_s} 0 {at_s + 1e-6} 1)\nLshort {port}_plug {port}s1 0.5u\n"
            f"Rshort {port}s1 {port}s2 {ohm}\nSshort {port}s2 0 {port}sh 0 connect")


def shorted_fet(nodes):
    """nodes: "in vsa" = Q201, "vsa 0" = Q202, "out vsb" = Q203, "vsb 0" = Q204."""
    return f"\nVfailed failed 0 1\nSfailed {nodes} failed 0 fet"


def single_pulse(gate, length_s=0.0):
    """A period in which only one FET conducts ("ha", "la", "hb", "lb"), or none. The current is sampled at the end of the pulse."""
    start, end = PERIOD_TICKS // 20, PERIOD_TICKS // 20 + round(length_s / PERIOD_s * PERIOD_TICKS)
    return start, end, end + 1360, end + 1360, PERIOD_TICKS, gate


class _VectorInfo(C.Structure):
    _fields_ = [("name", C.c_char_p), ("type", C.c_int), ("flags", C.c_short),
                ("real", C.POINTER(C.c_double)), ("complex", C.c_void_p), ("length", C.c_int)]


class _Value(C.Structure):
    _fields_ = [("name", C.c_char_p), ("real", C.c_double), ("imaginary", C.c_double), ("is_scale", C.c_bool), ("is_complex", C.c_bool)]


class _Values(C.Structure):
    _fields_ = [("count", C.c_int), ("index", C.c_int), ("values", C.POINTER(C.POINTER(_Value)))]


_DATA = C.CFUNCTYPE(C.c_int, C.POINTER(_Values), C.c_int, C.c_int, C.c_void_p)
_INIT = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_int, C.c_void_p)
_TEXT = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
_EXIT = C.CFUNCTYPE(C.c_int, C.c_int, C.c_bool, C.c_bool, C.c_int, C.c_void_p)
_SOURCE = C.CFUNCTYPE(C.c_int, C.POINTER(C.c_double), C.c_double, C.c_char_p, C.c_int, C.c_void_p)
_SYNC = C.CFUNCTYPE(C.c_int, C.c_double, C.POINTER(C.c_double), C.c_double, C.c_int, C.c_int, C.c_int, C.c_void_p)


def _load_ngspice():
    if sys.platform == "win32":  # comes with KiCad
        folder = os.environ.get("NGSPICE_DIR", r"C:\Program Files\KiCad\10.0\bin")
        os.add_dll_directory(folder)
        return C.CDLL(os.path.join(folder, "ngspice.dll"))
    return C.CDLL(C.util.find_library("ngspice") or "libngspice.so.0")


class PowerStage:
    """One per process: ngspice keeps its state in globals."""

    def __init__(self):
        self._spice = _load_ngspice()
        self._spice.ngGet_Vec_Info.restype = C.POINTER(_VectorInfo)
        self._messages, self._error = [], None
        self._callbacks = (_TEXT(self._on_text), _TEXT(lambda *_: 0), _EXIT(lambda *_: 0), _SOURCE(self._on_source), _SYNC(self._on_sync),
                           _DATA(self._on_data), _INIT(lambda *_: 0))
        text, status, leave, source, sync, data, init = self._callbacks
        self._spice.ngSpice_Init(text, status, leave, data, init, None, None)  # without init, data is never called
        self._spice.ngSpice_Init_Sync(source, None, sync, None, None)

    def _on_text(self, line, *_):
        self._messages.append(line.decode("latin-1"))
        return 0

    def _on_data(self, row, *_):
        """Every finished step: the comparators look at the pins, and the ADC values for the controller are kept."""
        try:
            row = row.contents
            if not self._columns:
                self._columns = {row.values[i].contents.name.decode().lower(): i for i in range(row.count)}
            now = {name: row.values[i].contents.real for name, i in self._columns.items()}
            if self._tamper:
                self._tamper(now)
            index = self._index(now["time"])
            phase_s = now["time"] - self._starts[index]
            if index > self._sampled and phase_s >= self._sample_s(index):
                self._sampled, self.sample = index, now
            if index > self._sampled_ripple and phase_s >= self._sample_s(index, 1):
                self._sampled_ripple, self._ripple = index, now["isense_l"]
            if self._trips and not self.trip:
                volt = {name: getattr(self._trips, name) * VREF_V / 4096 for name, _ in self._trips._fields_}
                hit = [name for name, active in (("currentForward", now["isense_l"] < volt["currentForward"]),
                                                 ("currentReverse", now["isense_l"] > volt["currentReverse"]),
                                                 ("voltageOut", now["vsense_out"] > volt["voltageOut"]),
                                                 ("voltageIn", now["vsense_in"] > volt["voltageIn"])) if active]
                if hit:
                    self.trip = (hit[0], now["time"])
        except Exception as error:
            self._error = error
        return 0

    def _sample_s(self, index, which=0):
        ticks = self._compares[index][2:] if index < len(self._compares) else ()
        return (ticks[which] if ticks else PERIOD_TICKS / 2) / PERIOD_TICKS * PERIOD_s

    def _ticks(self, index):
        return self._compares[index][4] if len(self._compares[index]) > 4 else PERIOD_TICKS

    def _index(self, time_s):
        return max(bisect.bisect_right(self._starts, time_s + 1e-14) - 1, 0)

    def _period(self, time_s):
        while self._starts[-1] <= time_s + 1e-14:  # ngspice may step back, so finished periods stay known
            sample = self.sample and {**self.sample, "isense_l_ripple": self._ripple}
            compare = self._compare(int(self._starts[-1] / PERIOD_s + 1e-6), sample)
            if compare is None and not self.trip:
                self.trip = ("software", time_s)
            self._compares.append(compare or self._compares[-1])
            self._starts.append(self._starts[-1] + self._ticks(-1) / PERIOD_TICKS * PERIOD_s)
        index = self._index(time_s)
        phase_s = max(time_s - self._starts[index], 0.0)
        off_a, on_b = self._compares[index][:2]
        rose_a = index == 0 or self._compares[index - 1][0] < self._ticks(index - 1)
        return phase_s, off_a / PERIOD_TICKS * PERIOD_s, on_b / PERIOD_TICKS * PERIOD_s, rose_a

    def _on_source(self, value, time_s, name, *_):
        """Gate signal: each FET turns on one dead time after the other one of its leg has turned off."""
        try:
            phase, off_a, on_b, rose_a = self._period(time_s)
            gate = name.decode().lower()[-2:]
            single = self._compares[self._index(time_s)][5:]
            on = {"ha": (DEAD_TIME_s if rose_a else 0.0) <= phase < off_a,
                  "la": phase >= off_a + DEAD_TIME_s,
                  "hb": phase >= on_b + DEAD_TIME_s or on_b == 0,
                  "lb": DEAD_TIME_s <= phase < on_b}[gate]
            if single:
                on = gate == single[0] and off_a <= phase < on_b
            tripped = self.trip and time_s >= self.trip[1] + TRIP_DELAY_s  # latched, all four off
            value[0] = float(on and not tripped)
        except Exception as error:  # an exception cannot pass through ngspice
            self._error, value[0] = error, 0.0
        return 0

    def _on_sync(self, time_s, step_s, *_):
        """Put a simulation step on every gate edge, otherwise the edges jitter by up to one step."""
        try:
            phase, off_a, on_b, _ = self._period(time_s)
            index = self._index(time_s)
            for edge in sorted((DEAD_TIME_s, off_a, off_a + DEAD_TIME_s, on_b, on_b + DEAD_TIME_s, self._starts[index + 1] - self._starts[index],
                                *(self._sample_s(index, which) for which in (0, 1)))):
                if edge > phase + 1e-11:
                    step_s[0] = min(step_s[0], edge - phase + 1e-10)
                    break
            until_off_s = self.trip[1] + TRIP_DELAY_s - time_s if self.trip else 0
            if until_off_s > 1e-11:
                step_s[0] = min(step_s[0], until_off_s + 1e-10)
        except Exception as error:
            self._error = error
        return 0

    def run(self, compare, source, load, vin_V, vout_V, periods, record_periods, il_A=0.0, trips=None, tamper=None):
        """compare(time / 5 us, sample of the period before) -> (highOffA_ticks, highOnB_ticks, optional: the two ADC triggers, period), a single_pulse(), or None = all off. The capacitors start at vin_V and vout_V.
        Returns the last record_periods as {signal: samples}. Before them there are no samples and no trips: record everything when a controller runs. self.trip is (comparator or "software", time) if something switched off.
        tamper(sample) may change what the sensor pins show; ADC and comparators see the same pin."""
        self._compare, self._compares, self._messages, self._error = compare, [], [], None
        self._tamper = tamper
        self._trips, self._columns, self._sampled, self.sample, self.trip = trips, {}, -1, None, None
        self._sampled_ripple, self._ripple = -1, 1.66
        self._starts = [0.0]  # start of every period and the end of the last one
        stop_s = periods * PERIOD_s
        netlist = NETLIST.format(source=source, load=load, vin_V=vin_V, vout_V=vout_V, flux0=750 * math.tanh(il_A / 50),
                                 sense0=1.66 - 0.05 * il_A, vdiv_in=vin_V * 4.7 / 204.7, vdiv_out=vout_V * 4.7 / 204.7,
                                 stop_s=stop_s, start_s=stop_s - record_periods * PERIOD_s)
        lines = [line.encode() for line in netlist.splitlines()]
        self._spice.ngSpice_Command(b"destroy all")
        self._spice.ngSpice_Circ((C.c_char_p * (len(lines) + 1))(*lines, None))
        self._spice.ngSpice_Command(b"run")
        if self._error:
            raise self._error
        signals = {name: self._vector(name) for name in
                   ("time", "vil#branch", "in", "out", "vin_plug", "vout_plug", "isense_l", "isense_out")}
        self._spice.ngSpice_Command(b"remcirc")
        if not signals["time"] or signals["time"][-1] < stop_s - 1e-9:
            raise RuntimeError("ngspice stopped early:\n" + "\n".join(self._messages[-15:]))
        return signals

    def _vector(self, name):
        info = self._spice.ngGet_Vec_Info(name.encode())
        return info.contents.real[:info.contents.length] if info else []


def average(signals, name):
    time, value = signals["time"], signals[name]
    area = sum((t1 - t0) * (v0 + v1) / 2 for t0, t1, v0, v1 in zip(time, time[1:], value, value[1:]))
    return area / (time[-1] - time[0])


def ripple(signals, name):
    """Highest minus lowest value within one 5 us period, averaged over the periods. Over the whole recording it would
    also contain the slow swing of the average, up to 1 A of pure chance."""
    periods = {}
    for time_s, value in zip(signals["time"], signals[name]):
        periods.setdefault(int(time_s / PERIOD_s), []).append(value)
    whole = list(periods.values())[1:-1]  # the first and last may be cut
    return sum(max(values) - min(values) for values in whole) / len(whole)
