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
/* Allowed current per volt that a port is away from its limit: 1 kHz with the 1.72 mF bank. */
#define LIMIT_A_PER_V 10.8f
/* The integral part brings a port exactly to its limit. Corner 100 Hz, per period of 5 us: 10.8 x 2 pi 100 Hz x 5 us.
   When a load is disconnected, the integral still asks for its current. The proportional part takes 20 A back at 1.9 V beyond
   the limit, the trip comes at 2 V. Forgetting the integral faster there saves 0.2 V, but then the current cannot follow. */
#define LIMIT_KI_A_PER_V 0.034f

/* NaN gives low: a limit that is not a number then allows no current. */
static float clamp(float value, float low, float high)
{
    return value > high ? high : value > low ? value : low;
}

/* NaN when one of them is NaN, whichever it is. */
static float smaller(float a, float b)
{
    return a < b ? a : b <= a ? b : NAN;
}

/* The current that the port voltages allow. room_V: how far the port that is closer to its limit is away from it.
   most_A: more is not asked for, so the integral does not grow beyond it either. */
static float allowed_A(CurrentLoop_t *loop, float room_V, float most_A, float periods)
{
    const float proportional_A = LIMIT_A_PER_V * room_V;
    const float integralMax_A = clamp(most_A - proportional_A, 0.0f, most_A);
    loop->limitIntegral_A = clamp(loop->limitIntegral_A + LIMIT_KI_A_PER_V * periods * room_V, 0.0f, integralMax_A);
    return clamp(proportional_A + loop->limitIntegral_A, 0.0f, most_A);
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

    /* Leg B passes the inductor current on to V_OUT for only V_IN / V_OUT of the time when it steps up. Without a sensible ratio
       the request stays as it is. */
    const float inductorPerOutput = clamp(voltageOut_V / voltageIn_V, 1.0f, PWM_RATIO_MAX);
    loop->wanted_A = clamp(request_A * inductorPerOutput, -limits->currentMax_A, limits->currentMax_A);

    /* The request moves in steps, a limit acts at once. */
    const float wanted_A = clamp(loop->wanted_A, loop->target_A - TARGET_STEP_A * periods, loop->target_A + TARGET_STEP_A * periods);
    const float requested_A = fabsf(loop->wanted_A);
    const float present_A = fabsf(loop->target_A); /* still more than requested while it falls */
    const float most_A = clamp(requested_A > present_A ? requested_A : present_A, 0.0f, limits->currentMax_A);
    if ((wanted_A < 0.0f) != (loop->target_A < 0.0f)) {
        loop->limitIntegral_A = 0.0f; /* from now on it belongs to the other port */
    }

    /* Forward current empties V_IN and fills V_OUT, reverse current does the opposite. Each port limit therefore acts on one
       direction only and can take its current to zero, never beyond: a full output must not push current into the input. */
    if (wanted_A >= 0.0f) {
        const float room_V = smaller(limits->voltageOutMax_V - voltageOut_V, voltageIn_V - limits->voltageInMin_V);
        loop->target_A = smaller(wanted_A, allowed_A(loop, room_V, most_A, periods));
    } else {
        const float room_V = smaller(limits->voltageInMax_V - voltageIn_V, voltageOut_V - limits->voltageOutMin_V);
        loop->target_A = -smaller(-wanted_A, allowed_A(loop, room_V, most_A, periods));
    }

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
