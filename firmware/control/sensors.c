#include "sensors.h"
#include "modulator.h"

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

bool SENSORS_Update(Sensors_t *sensors, const Calibration_t *calibration, const AdcSample_t *sample, float ratio,
                    uint16_t period_ticks)
{
    /* The constants above are per 5 us. */
    const float periods = MODULATOR_Periods(period_ticks);
    const float interval = periods * (float)MODULATOR_Repeats(period_ticks);
    const float currentL_A = CALIBRATION_Value(&calibration->currentL, (float)sample->currentL);
    const float currentOut_A = CALIBRATION_Value(&calibration->currentOut, (float)sample->currentOut);
    const float voltageIn_V = CALIBRATION_Value(&calibration->voltageIn, (float)sample->voltageIn);
    const float voltageOut_V = CALIBRATION_Value(&calibration->voltageOut, (float)sample->voltageOut);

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

    /* The part of the inductor current that leg B delivers. */
    const float delivered = ratio > 1.0f ? 1.0f / ratio : 1.0f;
    const float rising_V = ratio > 1.0f ? voltageIn_V * (1.0f - delivered) : (voltageIn_V - voltageOut_V) * ratio;
    const float expected_A = rising_V * QUARTER_RIPPLE_A_PER_V * periods;
    const float seen_A = ((float)sample->currentL - (float)sample->currentLRipple) * calibration->currentL.perCount;
    /* The minimum grows with the period, because the ramp of the target between the two samples does as well. */
    if (expected_A < QUARTER_RIPPLE_MIN_A * periods || seen_A > FLAT_BELOW * expected_A) {
        sensors->flat = 0;
    } else {
        sensors->flat++;
        sensors->failed |= sensors->flat >= FLAT_MAX;
    }

    /* It must leave through the output shunt or charge the bank. */
    float gap_A = currentL_A * delivered - currentOut_A - BANK_A_PER_V / interval * (voltageOut_V - sensors->voltageOut_V);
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
