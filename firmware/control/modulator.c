#include "modulator.h"

#define PERIOD ((float)PWM_PERIOD_TICKS)
#define HIGH_MAX (1.0f - (float)PWM_MIN_PULSE_TICKS / PERIOD)
#define RATIO_MIN ((float)PWM_MIN_PULSE_TICKS / PERIOD / HIGH_MAX)

bool MODULATOR_Compute(float ratio, uint32_t periodIndex, PwmCompare_t *compare)
{
    if (ratio != ratio) {
        return false;
    }
    if (ratio < RATIO_MIN) {
        ratio = RATIO_MIN;
    } else if (ratio > PWM_RATIO_MAX) {
        ratio = PWM_RATIO_MAX;
    }

    /* V_OUT / V_IN = highA / highB. One leg switches, the other stands still at 1. It drops to HIGH_MAX for a refresh,
       or near ratio 1, where the switching leg alone would need a pulse that is too short. Dividing both legs by the
       same factor keeps the ratio, so the inductor current sees neither the refresh nor the change of mode. */
    const bool buck = ratio <= 1.0f;
    const float switching = buck ? ratio : 1.0f / ratio;
    const bool bothSwitch = switching > HIGH_MAX || periodIndex % PWM_REFRESH_PERIODS == 0u;
    const float standing = bothSwitch ? HIGH_MAX : 1.0f;
    const float highA = buck ? switching * standing : standing;
    const float highB = buck ? standing : switching * standing;

    compare->highOffA_ticks = (uint16_t)(highA * PERIOD + 0.5f);
    compare->highOnB_ticks = (uint16_t)((1.0f - highB) * PERIOD + 0.5f);
    return true;
}
