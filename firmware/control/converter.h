#pragma once
#include "current_loop.h"
#include "modulator.h"

typedef struct {
    float ratio;
    uint16_t period_ticks;
} Duty_t;

/* From the raw samples to the timer values, for one power stage. Samples are complete when a period ends, and calculating
   takes most of the next one. So a result starts two periods after the one that was sampled, and there are always two duties
   on their way. */
typedef struct {
    Sensors_t sensors;
    CurrentLoop_t loop;
    Duty_t sampled; /* the period that the samples of the next step come from */
    Duty_t running; /* the period in which the next step calculates */
    uint32_t periodIndex;
} Converter_t;

/* ratio = V_OUT / V_IN as measured: then no current flows. Gives the timer values to start with.
   Start with PWM_PERIOD_MIN_TICKS: the first ripple begins at zero instead of around it, and at 100 kHz and 78 V to 40 V
   that offset alone looks like a current out of control.
   Returns false when no duty fits: do not switch on. */
bool CONVERTER_Start(Converter_t *converter, float ratio, uint16_t period_ticks, PwmCompare_t *compare);

/* Once per period. compare is for the period after the running one.
   Returns false when the measurements make no sense: switch all outputs off at once and do not use compare. */
bool CONVERTER_Step(Converter_t *converter, const AdcSample_t *sample, const PortLimits_t *limits, float request_A,
                    PwmCompare_t *compare);
