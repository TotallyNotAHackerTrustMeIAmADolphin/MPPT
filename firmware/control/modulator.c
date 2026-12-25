#include "modulator.h"
#include <math.h>

#define PEAK_MAX_A 22.5f
#define INDUCTANCE_uH 15.0f
#define TICKS_PER_us 5440.0f
#define PERIOD_GROWTH_TICKS PWM_ADC_CLOCK_TICKS
/* Below about 2.5 A the ripple hides a part of the dead time. */
#define DEAD_TIME_PER_A 0.4f

static uint16_t longestPeriod(float voltageIn_V, float voltageOut_V, float current_A)
{
    const float low_V = voltageIn_V < voltageOut_V ? voltageIn_V : voltageOut_V;
    const float high_V = voltageIn_V < voltageOut_V ? voltageOut_V : voltageIn_V;
    /* ripple x inductance / period = low x (1 - low / high). Both sides times high, so that only few cases need a division. */
    const float perTick = low_V * (high_V - low_V);
    const float allowed = 2.0f * (PEAK_MAX_A - fabsf(current_A)) * INDUCTANCE_uH * TICKS_PER_us * high_V;
    /* Written so that NaN gives the shortest period. */
    if (perTick * (float)PWM_PERIOD_MAX_TICKS <= allowed) {
        return PWM_PERIOD_MAX_TICKS;
    }
    if (perTick * (float)PWM_PERIOD_MIN_TICKS < allowed) {
        return (uint16_t)((uint32_t)(allowed / perTick) & ~(PWM_ADC_CLOCK_TICKS - 1u));
    }
    return PWM_PERIOD_MIN_TICKS;
}

uint16_t MODULATOR_Period(uint16_t last_ticks, float voltageIn_V, float voltageOut_V, float current_A)
{
    const uint16_t longest_ticks = longestPeriod(voltageIn_V, voltageOut_V, current_A);
    return longest_ticks > last_ticks + PERIOD_GROWTH_TICKS ? (uint16_t)(last_ticks + PERIOD_GROWTH_TICKS) : longest_ticks;
}

/* What the dead time of one leg takes, always against the current. */
static float deadTime(float current_A)
{
    const float share = DEAD_TIME_PER_A * current_A;
    return (float)PWM_DEAD_TIME_TICKS * (share > 1.0f ? 1.0f : share < -1.0f ? -1.0f : share);
}

bool MODULATOR_Compute(float ratio, float current_A, uint16_t period_ticks, bool refresh, PwmCompare_t *compare)
{
    const float period = (float)period_ticks;
    const float perTick = 1.0f / period;
    const float shortest = (float)PWM_MIN_PULSE_TICKS * perTick;
    const float dead = deadTime(current_A) * perTick;
    const float highRefresh = 1.0f - (float)PWM_REFRESH_PULSE_TICKS * perTick;
    /* Of the leg that switches, while the other one stands still. */
    const float longestPulse_ticks = period - (float)PWM_REFRESH_PULSE_TICKS;

    if (ratio != ratio) {
        return false;
    }
    /* V_OUT / V_IN = highA / highB. One leg switches, the other stands still at 1. Near ratio 1 the switching leg alone would
       need a pulse that is too short, so both switch, which also charges both bootstraps. That takes the dead time twice, and
       goes on until one leg alone gives the same voltage: at 78 V there would be no duty for 5 to 30 A otherwise, and the
       current would swing between the two. */
    float difference = (ratio <= 1.0f ? ratio - 1.0f : 1.0f - 1.0f / ratio) + dead; /* highA - highB */
    const bool bothSwitch = fabsf(difference) < shortest;
    if (bothSwitch) {
        difference += dead;
    }
    const bool buck = difference <= 0.0f;
    float switching = 1.0f - fabsf(difference);

    /* A blocked motor or a short needs less voltage than the shortest pulse gives (3.4 V at 80 V in): skip whole pulses. */
    const float pulse_ticks = switching * longestPulse_ticks;
    const bool skip = buck && pulse_ticks < (float)PWM_MIN_PULSE_TICKS / 2.0f;
    if (buck && pulse_ticks < (float)PWM_MIN_PULSE_TICKS) {
        switching = (float)PWM_MIN_PULSE_TICKS / longestPulse_ticks;
    } else if (!buck && switching < 1.0f / PWM_RATIO_MAX) {
        switching = 1.0f / PWM_RATIO_MAX;
    }

    /* Elsewhere the standing leg drops below 1 only for a refresh. Scaling both legs by the same factor keeps the ratio, so the
       average inductor current sees neither the refresh nor the change of mode. */
    float standing = 1.0f;
    if (bothSwitch) {
        standing = 1.0f - shortest;
    } else if (refresh) {
        standing = highRefresh;
    }
    const float highA = skip ? 0.0f : buck ? switching * standing : standing;
    const float highB = buck ? standing : switching * standing;

    compare->period_ticks = period_ticks;
    compare->repeats = MODULATOR_Repeats(period_ticks);
    compare->highOffA_ticks = (uint16_t)(highA * period + 0.5f);
    compare->highOnB_ticks = (uint16_t)((1.0f - highB) * period + 0.5f);

    /* Middle of the rising ramp. When both legs switch the ramps are short and the middle of the period is the flat part. */
    const uint32_t rising_ticks = buck ? compare->highOffA_ticks : compare->highOnB_ticks;
    uint32_t middle_ticks = rising_ticks / 2u;
    if (bothSwitch || skip) {
        middle_ticks = period_ticks / 2u;
    }
    compare->sample_ticks = MODULATOR_AdcTrigger(middle_ticks + PWM_SENSE_DELAY_TICKS);
    /* On the longer ramp, far from the switching edges. */
    const uint32_t quarter_ticks = rising_ticks > (uint32_t)period_ticks / 2u ? rising_ticks / 4u : (rising_ticks + 3u * period_ticks) / 4u;
    compare->rippleSample_ticks = MODULATOR_AdcTrigger(quarter_ticks + PWM_SENSE_DELAY_TICKS);
    return true;
}
