#include "current_loop.h"
#include "modulator.h"
#include <math.h>

/* The loop sets the average inductor voltage: L di/dt = v, L = 12.8 uH at 20 A.
   Crossover 10 kHz: 2 pi 10 kHz x 12.8 uH = 0.8 V/A. Integral corner 1 kHz, per period of 5 us: 0.8 x 2 pi 1 kHz x 5 us. */
#define KP_V_PER_A 0.8f
#define KI_V_PER_A 0.025f
/* Enough for the resistances at 20 A and the dead time, and no more to unwind. */
#define INTEGRAL_MAX_V 5.0f
/* The current follows within 1 A, and the integral needs up to 3 V: more for 40 us means a wrong current or voltage sensor. */
#define STRAY_A 4.0f
#define STRAY_V 4.0f
#define STRAY_TICKS (8u * PWM_PERIOD_MIN_TICKS)
/* 20 A to -20 A in 0.8 ms */
#define TARGET_STEP_A 0.25f
/* Allowed current per volt that a port is away from its limit: 1 kHz with the 1.72 mF bank, full current until 1.9 V before it.
   shortcut: proportional only, so a port settles below its limit while current flows; add an integral part for CV. */
#define LIMIT_A_PER_V 10.8f

/* NaN gives low: a limit that is not a number then allows no current. */
static float clamp(float value, float low, float high)
{
    return value > high ? high : value > low ? value : low;
}

static float smaller(float a, float b)
{
    return a < b ? a : b;
}

static float allowed_A(float room_V, const PortLimits_t *limits)
{
    return clamp(room_V * LIMIT_A_PER_V, 0.0f, limits->currentMax_A);
}

float CURRENT_LOOP_Step(CurrentLoop_t *loop, const Sensors_t *sensors, const PortLimits_t *limits, float request_A,
                        uint16_t period_ticks)
{
    /* The constants above are per 5 us. A longer period delays the loop, so the crossover falls with the frequency.
       The integral then needs no change: the gain falls as much as the time per step grows. */
    const float periods = (float)period_ticks / (float)PWM_PERIOD_MIN_TICKS;
    const float voltageIn_V = sensors->voltageIn_V;
    const float voltageOut_V = sensors->voltageOut_V;

    /* Forward current empties V_IN and fills V_OUT, reverse current does the opposite. Each port limit therefore acts on one
       direction only and can take its current to zero, never beyond: a full output must not push current into the input. */
    const float forwardMax_A = smaller(allowed_A(limits->voltageOutMax_V - voltageOut_V, limits),
                                       allowed_A(voltageIn_V - limits->voltageInMin_V, limits));
    const float reverseMax_A = smaller(allowed_A(limits->voltageInMax_V - voltageIn_V, limits),
                                       allowed_A(voltageOut_V - limits->voltageOutMin_V, limits));

    /* The request moves in steps, a limit acts at once. */
    loop->target_A = clamp(request_A, loop->target_A - TARGET_STEP_A * periods, loop->target_A + TARGET_STEP_A * periods);
    loop->target_A = clamp(loop->target_A, -reverseMax_A, forwardMax_A);

    const float error_A = loop->target_A - sensors->currentL_A;
    loop->integral_V = clamp(loop->integral_V + KI_V_PER_A * error_A, -INTEGRAL_MAX_V, INTEGRAL_MAX_V);
    const bool stray = fabsf(error_A) > STRAY_A || fabsf(loop->integral_V) > STRAY_V;
    if (loop->stray_ticks < STRAY_TICKS) {
        loop->stray_ticks = stray ? loop->stray_ticks + period_ticks : 0u;
    }
    if (loop->stray_ticks >= STRAY_TICKS) {
        return NAN;
    }

    const float inductor_V = KP_V_PER_A / periods * error_A + loop->integral_V;

    if (voltageOut_V + inductor_V <= voltageIn_V) {
        return (voltageOut_V + inductor_V) / voltageIn_V; /* buck: leg A switches */
    }
    const float switched_V = voltageIn_V - inductor_V; /* boost: leg B switches */
    return switched_V * PWM_RATIO_MAX > voltageOut_V ? voltageOut_V / switched_V : PWM_RATIO_MAX;
}
