#include "current_loop.h"
#include "modulator.h"
#include <math.h>

/* The loop sets the average inductor voltage: L di/dt = v, L = 12.8 uH at 20 A.
   Crossover 10 kHz: 2 pi 10 kHz x 12.8 uH = 0.8 V/A. Integral corner 1 kHz, per period of 5 us: 0.8 x 2 pi 1 kHz x 5 us. */
#define KP_V_PER_A 0.8f
#define KI_V_PER_A 0.025f
/* Enough for the resistances at 20 A and errors of the voltage dividers, and no more to unwind. */
#define INTEGRAL_MAX_V 5.0f
/* A healthy current is up to 5 A behind: when a battery is pulled, or at the start with 3 % error between the voltage dividers.
   The integral needs up to 1.8 V, and 3.4 V with that error at 78 V. More for 4 steps means a wrong current or voltage sensor.
   The trip cannot help then, it uses the same current sensor. */
#define STRAY_A 6.0f
#define STRAY_V 3.5f
#define STRAY_STEPS 4u
/* Every step closes about a third of the gap to the target. A sensor that sticks shows no change instead, and the true current
   runs away. The ripple shows that as well, but not with nearly equal port voltages.
   Healthy: up to 10 A, at the start into a shorted output at 78 V. The dead time swallows the few volts the loop asks for there.
   The answer takes two steps. So that a target that jumps does not look like a dead sensor, a step counts 4 A at most. */
/* One ampere of change answers this much. A fixed threshold is no use, noise gets over it now and then. */
#define ANSWER_COUNTS 20.0f
#define DEVIATION_MIN_A 1.5f
#define DEVIATION_COUNTS_A 4.0f
#define UNANSWERED_MAX_A 22.0f
/* The dead time takes 80 ns of voltage from every leg that switches, always against the current. Below about 2.5 A the ripple
   hides a part of it. With nearly equal port voltages both legs switch and there is hardly any ripple: at 78 V the current stood
   still at 0 until the integral had made up for 2 V. Only one leg is made up for, because too much is worse than too little. */
#define DEAD_TIME_SHARE 0.016f /* 80 ns / 5 us */
#define DEAD_TIME_PER_A 0.4f /* all of it from 2.5 A on */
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

static float larger(float a, float b)
{
    return a > b ? a : b;
}

/* The current that a port voltage allows, from least_A <= 0 to most_A >= 0. room_V: how far it is away from its limit.
   The integral does not grow beyond what is asked for either. */
static float regulate(float *integral_A, float room_V, float least_A, float most_A, float periods)
{
    const float proportional_A = LIMIT_A_PER_V * room_V;
    const float wanted_A = clamp(*integral_A + LIMIT_KI_A_PER_V * periods * room_V, least_A, most_A);
    const float allowed_A = proportional_A + wanted_A;
    if (allowed_A > most_A) {
        *integral_A = larger(most_A - proportional_A, 0.0f);
        return most_A;
    }
    if (allowed_A < least_A) {
        *integral_A = smaller(least_A - proportional_A, 0.0f);
        return least_A;
    }
    *integral_A = wanted_A;
    return allowed_A == allowed_A ? allowed_A : 0.0f; /* NaN: no current */
}

typedef struct {
    float min_A, max_A;
    Limit_t minIs, maxIs;
} Range_t;

/* The current limits of both ports, as inductor current. The port with the lower voltage carries all of it, the other one only
   the lower voltage / the higher one. Without a sensible ratio the limits stay as they are. */
static Range_t inductorRange(const PortLimits_t *limits, float voltageIn_V, float voltageOut_V)
{
    const bool up = voltageOut_V > voltageIn_V;
    const float ratio = clamp(up ? voltageOut_V / voltageIn_V : voltageIn_V / voltageOut_V, 1.0f, PWM_RATIO_MAX);
    const float perOut = up ? ratio : 1.0f;
    const float perIn = up ? 1.0f : ratio;
    const float outMin_A = limits->currentOutMin_A * perOut, outMax_A = limits->currentOutMax_A * perOut;
    const float inMin_A = limits->currentInMin_A * perIn, inMax_A = limits->currentInMax_A * perIn;
    const bool minIsIn = inMin_A > outMin_A;
    const bool maxIsIn = inMax_A < outMax_A;
    const float min_A = larger(minIsIn ? inMin_A : outMin_A, -limits->currentMax_A);
    const float max_A = clamp(maxIsIn ? inMax_A : outMax_A, -limits->currentMax_A, limits->currentMax_A);

    /* A maximum below the minimum asks for more reverse current than the other port allows. */
    if (max_A < min_A) {
        return (Range_t){min_A, min_A, minIsIn ? LIMIT_CURRENT_IN_MIN : LIMIT_CURRENT_OUT_MIN, minIsIn ? LIMIT_CURRENT_IN_MIN : LIMIT_CURRENT_OUT_MIN};
    }
    return (Range_t){
        .min_A = min_A,
        .max_A = max_A,
        .minIs = minIsIn ? LIMIT_CURRENT_IN_MIN : LIMIT_CURRENT_OUT_MIN,
        .maxIs = maxIsIn ? LIMIT_CURRENT_IN_MAX : LIMIT_CURRENT_OUT_MAX,
    };
}

/* Growing current and a smaller request move in steps, a voltage at its limit reduces the current at once. */
static void updateTarget(CurrentLoop_t *loop, const Sensors_t *sensors, const PortLimits_t *limits, float periods)
{
    const Range_t range = inductorRange(limits, sensors->voltageIn_V, sensors->voltageOut_V);
    const float before_A = loop->target_A; /* still more than requested while it falls */
    const float least_A = range.min_A < before_A ? range.min_A : before_A;
    const float most_A = clamp(larger(range.max_A, before_A), 0.0f, limits->currentMax_A);
    const float roomOut_V = limits->voltageOutMax_V - sensors->voltageOut_V;
    const float roomIn_V = sensors->voltageIn_V - limits->voltageInMin_V;

    /* An empty input ends the forward current, but never takes power from the output. One that flows back only helps it. */
    const bool forward = before_A >= 0.0f && !(roomOut_V <= 0.0f);
    const float room_V = forward ? smaller(roomOut_V, roomIn_V) : roomOut_V;
    const bool inputIsLow = room_V != roomOut_V;
    float target_A = regulate(&loop->portIntegral_A, room_V, inputIsLow ? 0.0f : least_A, most_A, periods);
    Limit_t limit = inputIsLow ? LIMIT_VOLTAGE_IN_MIN : LIMIT_VOLTAGE_OUT_MAX;

    const float step_A = TARGET_STEP_A * periods;
    const float highest_A = clamp(range.max_A, before_A - step_A, before_A + step_A);
    const float lowest_A = larger(range.min_A, (before_A < 0.0f ? before_A : 0.0f) - step_A);
    /* On its way to a limit it has not reached one yet, so the last one stays. */
    if (highest_A <= target_A) {
        target_A = highest_A;
        limit = range.max_A <= highest_A ? range.maxIs : loop->limit;
    } else if (lowest_A < 0.0f && lowest_A >= target_A) {
        target_A = lowest_A;
        limit = range.min_A >= lowest_A ? range.minIs : loop->limit;
    }

    if (target_A < 0.0f) {
        const float fullIn_V = limits->voltageInMax_V - sensors->voltageIn_V;
        const float emptyOut_V = sensors->voltageOut_V - limits->voltageOutMin_V;
        const float allowed_A = regulate(&loop->reverseIntegral_A, smaller(fullIn_V, emptyOut_V), 0.0f, -least_A, periods);
        if (allowed_A < -target_A) {
            target_A = -allowed_A;
            limit = fullIn_V < emptyOut_V ? LIMIT_VOLTAGE_IN_MAX : LIMIT_VOLTAGE_OUT_MIN;
            /* The other integral follows, otherwise it would go on asking for the current that is refused here. */
            loop->portIntegral_A = larger(loop->portIntegral_A, smaller(target_A - LIMIT_A_PER_V * roomOut_V, 0.0f));
        }
    } else {
        loop->reverseIntegral_A = 0.0f;
    }
    loop->target_A = target_A;
    loop->limit = limit;
}

/* A healthy current follows. If not, the current sensor or a voltage sensor is wrong. */
static bool follows(CurrentLoop_t *loop, float currentL_A, float deviation_A)
{
    const bool stray = deviation_A > STRAY_A || fabsf(loop->integral_V) > STRAY_V;
    loop->strayed = stray ? loop->strayed + 1u : 0u;

    loop->pushed_A += smaller(deviation_A, DEVIATION_COUNTS_A);
    const float unanswered_A = loop->pushed_A - ANSWER_COUNTS * fabsf(currentL_A - loop->stillAt_A);
    const bool answered = deviation_A < DEVIATION_MIN_A || unanswered_A < 0.0f;
    if (answered) {
        loop->stillAt_A = currentL_A;
        loop->pushed_A = 0.0f;
    }
    return loop->strayed < STRAY_STEPS && (answered || unanswered_A < UNANSWERED_MAX_A);
}

float CURRENT_LOOP_Step(CurrentLoop_t *loop, const Sensors_t *sensors, const PortLimits_t *limits, uint16_t period_ticks)
{
    /* The constants above are for one step per 5 us. More time between two steps delays the loop, so the crossover falls with
       it. The integral then needs no change: the gain falls about as much as the time per step grows. */
    const float periods = MODULATOR_Periods(MODULATOR_Interval(period_ticks));
    const float frequency = 1.0f / MODULATOR_Periods(period_ticks); /* 1 = 200 kHz */
    /* From the sample to the middle of the time that its result runs: 2 periods, or 3.5 when each duty runs twice. */
    const float gain_V_per_A = KP_V_PER_A * frequency * (MODULATOR_Repeats(period_ticks) == 1u ? 1.0f : 2.0f / 3.5f);
    const float voltageIn_V = sensors->voltageIn_V;
    const float voltageOut_V = sensors->voltageOut_V;

    updateTarget(loop, sensors, limits, periods);

    const float error_A = loop->target_A - sensors->currentL_A;
    loop->integral_V = clamp(loop->integral_V + KI_V_PER_A * error_A, -INTEGRAL_MAX_V, INTEGRAL_MAX_V);
    if (!follows(loop, sensors->currentL_A, fabsf(error_A))) {
        return NAN;
    }

    const float deadTime_V = DEAD_TIME_SHARE * frequency * voltageIn_V * clamp(DEAD_TIME_PER_A * loop->target_A, -1.0f, 1.0f);
    const float inductor_V = gain_V_per_A * error_A + loop->integral_V + deadTime_V;

    if (voltageOut_V + inductor_V <= voltageIn_V) {
        return (voltageOut_V + inductor_V) / voltageIn_V; /* buck: leg A switches */
    }
    const float switched_V = voltageIn_V - inductor_V; /* boost: leg B switches */
    return switched_V * PWM_RATIO_MAX > voltageOut_V ? voltageOut_V / switched_V : PWM_RATIO_MAX;
}
