#include "modulator.h"

#define PERIOD ((float)PWM_PERIOD_TICKS)
#define HIGH_MAX (1.0f - (float)PWM_MIN_PULSE_TICKS / PERIOD)
#define HIGH_REFRESH (1.0f - (float)PWM_REFRESH_PULSE_TICKS / PERIOD)
#define RATIO_MIN ((float)PWM_MIN_PULSE_TICKS / PERIOD / HIGH_REFRESH)

bool MODULATOR_Compute(float ratio, uint32_t periodIndex, PwmCompare_t *compare)
{
    if (ratio != ratio) {
        return false;
    }
    /* A blocked motor or a short needs less voltage than the shortest pulse gives (3.4 V at 80 V in): skip whole pulses. */
    const bool skip = ratio < RATIO_MIN / 2.0f;
    if (ratio < RATIO_MIN) {
        ratio = RATIO_MIN;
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
    if (switching > HIGH_MAX) {
        standing = HIGH_MAX;
    } else if (periodIndex % PWM_REFRESH_PERIODS == 0u) {
        standing = HIGH_REFRESH;
    }
    const float highA = skip ? 0.0f : buck ? switching * standing : standing;
    const float highB = buck ? standing : switching * standing;

    compare->highOffA_ticks = (uint16_t)(highA * PERIOD + 0.5f);
    compare->highOnB_ticks = (uint16_t)((1.0f - highB) * PERIOD + 0.5f);

    /* Middle of the rising ramp. When both legs switch the ramps are short and the middle of the period is the flat part. */
    const uint32_t rising_ticks = buck ? compare->highOffA_ticks : compare->highOnB_ticks;
    uint32_t middle_ticks = rising_ticks / 2u;
    if (switching > HIGH_MAX || skip) {
        middle_ticks = PWM_PERIOD_TICKS / 2u;
    }
    compare->sample_ticks = (uint16_t)(middle_ticks + PWM_SENSE_DELAY_TICKS);
    /* On the longer ramp, far from the switching edges. */
    const uint32_t quarter_ticks = rising_ticks > PWM_PERIOD_TICKS / 2u ? rising_ticks / 4u : (rising_ticks + 3u * PWM_PERIOD_TICKS) / 4u;
    compare->rippleSample_ticks = (uint16_t)(quarter_ticks + PWM_SENSE_DELAY_TICKS);
    return true;
}
