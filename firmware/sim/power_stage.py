"""Power stage of the v1.4 board in ngspice, with ideal switches. The gates follow the compare values of control/modulator.c.

Same parts as hardware/sim/power_stage.asc, without what only matters for spikes (hot loop, gate resistors, capacitor ESL).
ngspice runs as a library inside this process and asks for the gate signals through a callback.
"""
import ctypes as C
import ctypes.util
import os
import sys

PERIOD_TICKS = 27200  # must match control/modulator.h, tests check it
PERIOD_s = 5e-6
DEAD_TIME_s = 80e-9

NETLIST = """openMPPT v1.4 power stage
Vin src 0 {vin_V}
Rsrc src src1 15m
Lcable_in src1 vin_plug 1u ic={iin0_A}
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
* leg A: Q201 high, Q202 low. leg B: Q204 high, Q203 low
S1 in vsa ha 0 fet
S2 vsa 0 la 0 fet
S4 out vsb hb 0 fet
S3 vsb 0 lb 0 fet
D1 vsa in body
D2 0 vsa body
D4 vsb out body
D3 0 vsb body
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
Lcable_out vout_plug load0 1u ic={iout_A}
Rcable_out load0 load 5m
Rload load 0 {rload_ohm}
* both current signals are inverted, 50 mV/A around 1.66 V
Bsense_l s1 0 V = 1.66 - 0.05 * I(Vil)
Rsense_l s1 isense_l 245
Csense_l isense_l 0 1n ic={sense0}
Bsense_out s2 0 V = 1.66 - 100 * V(out, vout_plug)
Rsense_out s2 isense_out 245
Csense_out isense_out 0 1n ic=1.66
.model fet sw(ron=4m roff=1meg vt=0.5 vh=0.1)
.model body d(is=40.6p n=1.12 rs=1m cjo=3n vj=2.5 m=0.5)
.options method=gear reltol=1e-3 abstol=1u vntol=100u itl4=50
.save time i(vil) v(in) v(out) v(vin_plug) v(vout_plug) v(isense_l) v(isense_out)
.tran 50n {stop_s} {start_s} 100n uic
.end"""


class _VectorInfo(C.Structure):
    _fields_ = [("name", C.c_char_p), ("type", C.c_int), ("flags", C.c_short),
                ("real", C.POINTER(C.c_double)), ("complex", C.c_void_p), ("length", C.c_int)]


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
        self._callbacks = (_TEXT(self._on_text), _TEXT(lambda *_: 0), _EXIT(lambda *_: 0), _SOURCE(self._on_source), _SYNC(self._on_sync))
        text, status, leave, source, sync = self._callbacks
        self._spice.ngSpice_Init(text, status, leave, None, None, None, None)
        self._spice.ngSpice_Init_Sync(source, None, sync, None, None)

    def _on_text(self, line, *_):
        self._messages.append(line.decode("latin-1"))
        return 0

    def _period(self, time_s):
        index = int(time_s / PERIOD_s + 1e-9)
        phase_s = max(time_s - index * PERIOD_s, 0.0)
        while len(self._compares) <= index:  # ngspice may step back, so finished periods stay known
            self._compares.append(self._compare(len(self._compares)))
        off_a, on_b = self._compares[index]
        rose_a = index == 0 or self._compares[index - 1][0] < PERIOD_TICKS
        return phase_s, off_a / PERIOD_TICKS * PERIOD_s, on_b / PERIOD_TICKS * PERIOD_s, rose_a

    def _on_source(self, value, time_s, name, *_):
        """Gate signal: each FET turns on one dead time after the other one of its leg has turned off."""
        try:
            phase, off_a, on_b, rose_a = self._period(time_s)
            gate = name.decode().lower()[-2:]
            on = {"ha": (DEAD_TIME_s if rose_a else 0.0) <= phase < off_a,
                  "la": phase >= off_a + DEAD_TIME_s,
                  "hb": phase >= on_b + DEAD_TIME_s or on_b == 0,
                  "lb": DEAD_TIME_s <= phase < on_b}[gate]
            value[0] = float(on)
        except Exception as error:  # an exception cannot pass through ngspice
            self._error, value[0] = error, 0.0
        return 0

    def _on_sync(self, time_s, step_s, *_):
        """Put a simulation step on every gate edge, otherwise the edges jitter by up to one step."""
        try:
            phase, off_a, on_b, _ = self._period(time_s)
            for edge in sorted((DEAD_TIME_s, off_a, off_a + DEAD_TIME_s, on_b, on_b + DEAD_TIME_s, PERIOD_s)):
                if edge > phase + 1e-11:
                    step_s[0] = min(step_s[0], edge - phase + 1e-10)
                    break
        except Exception as error:
            self._error = error
        return 0

    def run(self, compare, vin_V, vout_V, rload_ohm, il_A, iin_A, periods, record_periods):
        """compare(period index) -> (highOffA_ticks, highOnB_ticks). Starts at the given voltages and currents.
        Returns the last record_periods as {signal: samples}."""
        from math import tanh
        self._compare, self._compares, self._messages, self._error = compare, [], [], None
        stop_s = periods * PERIOD_s
        netlist = NETLIST.format(vin_V=vin_V, vout_V=vout_V, rload_ohm=rload_ohm, iin0_A=iin_A, iout_A=vout_V / rload_ohm,
                                 flux0=750 * tanh(il_A / 50), sense0=1.66 - 0.05 * il_A, stop_s=stop_s,
                                 start_s=stop_s - record_periods * PERIOD_s)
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


def peak_to_peak(signals, name):
    return max(signals[name]) - min(signals[name])
