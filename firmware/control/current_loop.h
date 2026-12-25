#pragma once
#include "sensors.h"

typedef struct {
    float voltageInMin_V, voltageInMax_V;
    float voltageOutMin_V, voltageOutMax_V;
    float currentMax_A; /* inductor current, both directions. Never below the current of either port. */
} PortLimits_t;

/* All zero = start: the duty then matches the two port voltages and no current flows. */
typedef struct {
    float wanted_A; /* the request as inductor current, before the port voltages reduce it */
    float target_A;
    float integral_V;
    float limitIntegral_A; /* of the port voltage that limits the current */
    uint32_t strayed; /* without a break; at the limit it stays there */
} CurrentLoop_t;

/* Once per control step. period_ticks: while it calculates. request_A: current at V_OUT, > 0 moves power from
   V_IN to V_OUT, < 0 back. When V_OUT is higher, the inductor carries more than that, but never more than currentMax_A.
   Returns the ratio for MODULATOR_Compute, or NaN when the current does not do what the duty should make it do.
   MODULATOR_Compute refuses NaN: switch all outputs off. */
float CURRENT_LOOP_Step(CurrentLoop_t *loop, const Sensors_t *sensors, const PortLimits_t *limits, float request_A,
                        uint16_t period_ticks);
