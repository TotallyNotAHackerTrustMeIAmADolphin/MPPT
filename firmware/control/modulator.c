#include "modulator.h"
#include <math.h>

#define PEAK_MAX_A 22.5f
#define INDUCTANCE_uH 15.0f
#define TICKS_PER_us 5440.0f
#define PERIOD_GROWTH_TICKS 128u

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
        return (uint16_t)(allowed / perTick);
    }
    return PWM_PERIOD_MIN_TICKS;
}

uint16_t MODULATOR_Period(uint16_t last_ticks, float voltageIn_V, float voltageOut_V, float current_A)
{
    const uint16_t longest_ticks = longestPeriod(voltageIn_V, voltageOut_V, current_A);
    return longest_ticks > last_ticks + PERIOD_GROWTH_TICKS ? (uint16_t)(last_ticks + PERIOD_GROWTH_TICKS) : longest_ticks;
}

bool MODULATOR_Compute(float ratio, uint16_t period_ticks, bool refresh, PwmCompare_t *compare)
{
    const float period = (float)period_ticks;
    const float perTick = 1.0f / period;
    const float highMax = 1.0f - (float)PWM_MIN_PULSE_TICKS * perTick;
    const float highRefresh = 1.0f - (float)PWM_REFRESH_PULSE_TICKS * perTick;
    /* Of the leg that switches, while the other one stands still. */
    const float longestPulse_ticks = period - (float)PWM_REFRESH_PULSE_TICKS;
    const float pulse_ticks = ratio * longestPulse_ticks;

    if (ratio != ratio) {
        return false;
    }
    /* A blocked motor or a short needs less voltage than the shortest pulse gives (3.4 V at 80 V in): skip whole pulses. */
    const bool skip = pulse_ticks < (float)PWM_MIN_PULSE_TICKS / 2.0f;
    if (pulse_ticks < (float)PWM_MIN_PULSE_TICKS) {
        ratio = (float)PWM_MIN_PULSE_TICKS / longestPulse_ticks;
    } else if (ratio > PWM_RATIO_MAX) {
        ratio = PWM_RATIO_MAX;
    }

    /* V_OUT / V_IN = highA / highB. One leg switches, the other stands still at 1. Near ratio 1 the
       switching leg alone would need a pulse that is too short, so both switch, which also charges both bootstraps.
       Elsewhere the standing leg drops below 1 only for a refresh. Scaling both legs by the same factor keeps the ratio,
       so the average inductor current sees neither the refresh nor the change of mode. */
    const bool buck = ratio <= 1.0f;
    const float switching = buck ? ratio : 1.0f / ratio;
    float standing = 1.0f;
    if (switching > highMax) {
        standing = highMax;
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
    if (switching > highMax || skip) {
        middle_ticks = period_ticks / 2u;
    }
    compare->sample_ticks = (uint16_t)(middle_ticks + PWM_SENSE_DELAY_TICKS);
    /* On the longer ramp, far from the switching edges. */
    const uint32_t quarter_ticks = rising_ticks > (uint32_t)period_ticks / 2u ? rising_ticks / 4u : (rising_ticks + 3u * period_ticks) / 4u;
    compare->rippleSample_ticks = (uint16_t)(quarter_ticks + PWM_SENSE_DELAY_TICKS);
    return true;
}
