#pragma once
#include "sensors.h"

typedef struct {
    float voltageInMin_V, voltageInMax_V;
    float voltageOutMin_V, voltageOutMax_V;
    float currentMax_A; /* inductor current, both directions. Never below the current of either port. */
} PortLimits_t;

/* All zero = start: the duty then matches the two port voltages and no current flows. */
typedef struct {
    float target_A;
    float integral_V;
    uint32_t stray_ticks; /* without a break; at the limit it stays there */
} CurrentLoop_t;

/* Once per period. request_A > 0 moves power from V_IN to V_OUT, < 0 back.
   Returns the ratio for MODULATOR_Compute, or NaN when the current does not do what the duty should make it do.
   MODULATOR_Compute refuses NaN: switch all outputs off. */
float CURRENT_LOOP_Step(CurrentLoop_t *loop, const Sensors_t *sensors, const PortLimits_t *limits, float request_A,
                        uint16_t period_ticks);
