#include "current_loop.h"
#include "modulator.h"
#include <math.h>

/* The loop sets the average inductor voltage: L di/dt = v, L = 12.8 uH at 20 A.
   Crossover 10 kHz: 2 pi 10 kHz x 12.8 uH = 0.8 V/A. Integral corner 1 kHz, per period of 5 us: 0.8 x 2 pi 1 kHz x 5 us. */
#define KP_V_PER_A 0.8f
#define KI_V_PER_A 0.025f
/* Enough for the resistances at 20 A and the dead time, and no more to unwind. */
#define INTEGRAL_MAX_V 5.0f
/* A healthy current is up to 5 A behind: when a battery is pulled, or at the start with 3 % error between the voltage dividers.
   The integral needs up to 3 V. More for 4 steps means a wrong current or voltage sensor. The trip cannot help then, it uses
   the same current sensor. */
#define STRAY_A 6.0f
#define STRAY_V 4.0f
#define STRAY_STEPS 4u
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
    /* The constants above are for one step per 5 us. More time between two steps delays the loop, so the crossover falls with
       it. The integral then needs no change: the gain falls about as much as the time per step grows. */
    const float periods = (float)MODULATOR_Interval(period_ticks) / (float)PWM_PERIOD_MIN_TICKS;
    /* From the sample to the middle of the time that its result runs: 2 periods, or 3.5 when each duty runs twice. */
    const float delay = (float)period_ticks / (float)PWM_PERIOD_MIN_TICKS * (MODULATOR_Repeats(period_ticks) == 1u ? 1.0f : 1.75f);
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
    if (loop->strayed < STRAY_STEPS) {
        loop->strayed = stray ? loop->strayed + 1u : 0u;
    }
    if (loop->strayed >= STRAY_STEPS) {
        return NAN;
    }

    const float inductor_V = KP_V_PER_A / delay * error_A + loop->integral_V;

    if (voltageOut_V + inductor_V <= voltageIn_V) {
        return (voltageOut_V + inductor_V) / voltageIn_V; /* buck: leg A switches */
    }
    const float switched_V = voltageIn_V - inductor_V; /* boost: leg B switches */
    return switched_V * PWM_RATIO_MAX > voltageOut_V ? voltageOut_V / switched_V : PWM_RATIO_MAX;
}
