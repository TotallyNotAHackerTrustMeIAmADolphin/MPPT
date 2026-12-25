#include "sensors.h"
#include "modulator.h"

#define VREF_V 3.32f
#define VOLT_PER_COUNT (VREF_V / 4096.0f * 204.7f / 4.7f / (float)VOLTAGE_OVERSAMPLING)
#define AMP_PER_COUNT (VREF_V / 4096.0f / 0.05f) /* both amplifiers: 50 mV/A */
#define ZERO_CURRENT_COUNTS 2048.0f

/* Largest change in one period. The current loop asks for at most 6 A; the 46 us filter lets 11 % of 80 V through. */
#define CURRENT_JUMP_A 8.0f
#define VOLTAGE_JUMP_V 10.0f
#define JUMPS_MAX 3u

/* A living sensor shows the ripple. 5 us / 15 uH, and a quarter of the ripple between the two samples.
   Near ratio 1 there is too little of it to judge, but there the current gap below sees every ampere. */
#define QUARTER_RIPPLE_A_PER_V (5.0f / 15.0f / 4.0f)
#define QUARTER_RIPPLE_MIN_A 0.5f
#define FLAT_BELOW 0.3f
#define FLAT_MAX 4u

/* 1.72 mF bank / 5 us */
#define BANK_A_PER_V 344.0f
#define GAP_FILTER (1.0f / 30.0f) /* 150 us: when a battery is pulled, its current is gone 46 us before the voltage shows it */
/* 20 % bank tolerance at 20 A is 4 A, amplifier offsets and the lag of the voltage filter take the rest. */
#define GAP_MAX_A 8.0f
/* The output amplifier clips at +32.8 A and -29.2 A. */
#define CURRENT_OUT_CLIP_A 28.0f
/* 100 us: until the voltage filter has caught up with the inrush. */
#define CLIPPED_PERIODS 20

static bool near(float a, float b, float distance)
{
    return a - b < distance && b - a < distance;
}

bool SENSORS_Update(Sensors_t *sensors, const AdcSample_t *sample, float ratio, uint16_t period_ticks)
{
    /* The constants above are per 5 us. */
    const float periods = (float)period_ticks / (float)PWM_PERIOD_MIN_TICKS;
    const float interval = periods * (float)MODULATOR_Repeats(period_ticks);
    /* Both current signals are inverted. */
    const float currentL_A = (ZERO_CURRENT_COUNTS - (float)sample->currentL) * AMP_PER_COUNT;
    const float currentOut_A = (ZERO_CURRENT_COUNTS - (float)sample->currentOut) * AMP_PER_COUNT;
    const float voltageIn_V = (float)sample->voltageIn * VOLT_PER_COUNT;
    const float voltageOut_V = (float)sample->voltageOut * VOLT_PER_COUNT;

    if (!sensors->started) {
        sensors->started = true;
        sensors->currentL_A = currentL_A;
        sensors->voltageIn_V = voltageIn_V;
        sensors->voltageOut_V = voltageOut_V;
    }

    /* One bad sample is ignored and the last good values stay, several in a row are a fault. */
    if (!near(currentL_A, sensors->currentL_A, CURRENT_JUMP_A) || !near(voltageIn_V, sensors->voltageIn_V, VOLTAGE_JUMP_V) ||
        !near(voltageOut_V, sensors->voltageOut_V, VOLTAGE_JUMP_V)) {
        sensors->jumps++;
        sensors->failed |= sensors->jumps >= JUMPS_MAX;
        return !sensors->failed;
    }
    sensors->jumps = 0;

    const float rising_V = ratio > 1.0f ? voltageIn_V * (1.0f - 1.0f / ratio) : (voltageIn_V - voltageOut_V) * ratio;
    const float expected_A = rising_V * QUARTER_RIPPLE_A_PER_V * periods;
    const float seen_A = ((float)sample->currentLRipple - (float)sample->currentL) * AMP_PER_COUNT;
    /* The minimum grows with the period, because the ramp of the target between the two samples does as well. */
    if (expected_A < QUARTER_RIPPLE_MIN_A * periods || seen_A > FLAT_BELOW * expected_A) {
        sensors->flat = 0;
    } else {
        sensors->flat++;
        sensors->failed |= sensors->flat >= FLAT_MAX;
    }

    /* What leg B delivers must leave through the output shunt or charge the bank. */
    const float delivered_A = ratio > 1.0f ? currentL_A / ratio : currentL_A;
    float gap_A = delivered_A - currentOut_A - BANK_A_PER_V / interval * (voltageOut_V - sensors->voltageOut_V);
    /* Clipped, for example when a battery is plugged in: the true current is larger and may explain a gap of this sign. */
    if (currentOut_A > CURRENT_OUT_CLIP_A) {
        sensors->clipped = CLIPPED_PERIODS;
    } else if (currentOut_A < -CURRENT_OUT_CLIP_A) {
        sensors->clipped = -CLIPPED_PERIODS;
    }
    if ((sensors->clipped > 0 && gap_A > 0.0f) || (sensors->clipped < 0 && gap_A < 0.0f)) {
        gap_A = 0.0f;
    }
    if (sensors->clipped != 0) {
        sensors->clipped = (int8_t)(sensors->clipped + (sensors->clipped > 0 ? -1 : 1));
    }
    sensors->currentGap_A += GAP_FILTER * interval * (gap_A - sensors->currentGap_A);
    sensors->failed |= !near(sensors->currentGap_A, 0.0f, GAP_MAX_A);

    sensors->currentL_A = currentL_A;
    sensors->currentOut_A = currentOut_A;
    sensors->voltageIn_V = voltageIn_V;
    sensors->voltageOut_V = voltageOut_V;
    return !sensors->failed;
}
