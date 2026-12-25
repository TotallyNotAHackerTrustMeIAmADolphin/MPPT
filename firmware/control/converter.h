#pragma once
#include "current_loop.h"
#include "modulator.h"

typedef struct {
    float ratio;
    uint16_t period_ticks;
} Duty_t;

/* From the raw samples to the timer values, for one power stage. A duty runs for one or two periods (MODULATOR_Repeats). The
   samples come from its last period, and calculating takes most of the next duty's time. So there are always two duties on
   their way. */
typedef struct {
    Sensors_t sensors;
    CurrentLoop_t loop;
    Duty_t sampled; /* the samples of the next step come from this one */
    Duty_t running; /* the next step calculates while this one runs */
    uint32_t sinceRefresh_ticks;
    uint16_t period_ticks; /* grows slowly, see MODULATOR_Usable */
} Converter_t;

/* ratio = V_OUT / V_IN as measured: then no current flows. Gives the timer values to start with.
   Start with PWM_PERIOD_MIN_TICKS: the first ripple begins at zero instead of around it, and at 100 kHz and 78 V to 40 V
   that offset alone looks like a current out of control.
   Returns false when no duty fits: do not switch on. */
bool CONVERTER_Start(Converter_t *converter, float ratio, uint16_t period_ticks, PwmCompare_t *compare);

/* Once per duty. compare is for the time after the running one.
   Returns false when the measurements make no sense: switch all outputs off at once and do not use compare. */
bool CONVERTER_Step(Converter_t *converter, const Calibration_t *calibration, const AdcSample_t *sample, const PortLimits_t *limits,
                    float request_A, PwmCompare_t *compare);
