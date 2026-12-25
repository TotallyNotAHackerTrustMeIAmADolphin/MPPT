#pragma once
#include "sensors.h"

/* Currents > 0 flow from V_IN to V_OUT. With a minimum below 0 the power may flow back. */
typedef struct {
    float voltageInMin_V, voltageInMax_V;
    float voltageOutMin_V, voltageOutMax_V;
    float currentMax_A; /* of the inductor, both directions */
    float currentOutMin_A, currentOutMax_A;
    float currentInMin_A, currentInMax_A;
} PortLimits_t;

/* The one that allows the least is in control. */
typedef enum {
    LIMIT_CURRENT_OUT_MAX, /* or the one of the inductor */
    LIMIT_CURRENT_IN_MAX,
    LIMIT_VOLTAGE_OUT_MAX,
    LIMIT_VOLTAGE_IN_MIN,
    /* only while the power flows back */
    LIMIT_CURRENT_OUT_MIN,
    LIMIT_CURRENT_IN_MIN,
    LIMIT_VOLTAGE_OUT_MIN,
    LIMIT_VOLTAGE_IN_MAX,
} Limit_t;

/* All zero = start: the duty then matches the two port voltages and no current flows. */
typedef struct {
    float target_A;
    float integral_V;
    float portIntegral_A;    /* of V_OUT's upper limit or V_IN's lower one */
    float reverseIntegral_A; /* of V_IN's upper limit or V_OUT's lower one */
    uint32_t strayed;        /* steps without a break */
    float stillAt_A;         /* the measured current has stayed near this value */
    float pushed_A;          /* sum of the deviations since then */
    Limit_t limit;
} CurrentLoop_t;

/* Once per control step. period_ticks: while it calculates.
   Below its upper limit V_OUT gets as much current as all limits allow. Above it, for example when a motor brakes, the current
   turns around if a minimum below 0 allows that. With currentOutMax_A below 0 it always flows back.
   Returns the ratio for MODULATOR_Compute, or NaN when the current does not do what the duty should make it do.
   MODULATOR_Compute refuses NaN: switch all outputs off. */
float CURRENT_LOOP_Step(CurrentLoop_t *loop, const Sensors_t *sensors, const PortLimits_t *limits, uint16_t period_ticks);
