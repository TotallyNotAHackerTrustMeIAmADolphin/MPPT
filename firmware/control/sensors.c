#include "sensors.h"
#include "modulator.h"
#include <math.h>

/* Largest change in one period. The current loop asks for at most 6 A; the 46 us filter lets 11 % of 80 V through. */
#define CURRENT_JUMP_A 8.0f
#define VOLTAGE_JUMP_V 10.0f
#define JUMPS_MAX 3u

/* A living sensor shows the ripple. 5 us / 15 uH, and a quarter of the ripple between the two samples.
   Near ratio 1 there is too little of it to judge, but there the current gap below sees every ampere.
   The minimum is 0.5 A at 200 kHz. */
#define QUARTER_RIPPLE_A_PER_V (5.0f / 15.0f / 4.0f)
#define RISING_MIN_V 6.0f
/* Every step adds this part of the expected ripple and takes off what is seen, both times the expected ripple: the more there
   should be, the more a step says. Noise then takes equally long to reach the maximum at all voltages. A stuck sensor gets
   there in 2 steps at 80 to 40 V and in 20 with the least ripple. */
#define RIPPLE_NEEDED 0.4f
#define MISSING_MAX_A2 2.0f

/* 1.72 mF bank / 5 us */
#define BANK_A_PER_V 344.0f
#define GAP_FILTER (1.0f / 30.0f) /* 150 us: when a battery is pulled, its current is gone 46 us before the voltage shows it */
/* 20 % bank tolerance at 20 A is 4 A, amplifier offsets and the lag of the voltage filter take the rest. */
#define GAP_MAX_A 8.0f
/* 0.1 V of noise on V_OUT move the gap by 1.1 A and back with the next step. That averages out within a few steps. */
#define STEADY_GAP_FILTER 0.25f
/* 2 ms: long enough for the bank to settle, so what stays is the error of a sensor. Counted along the current, a healthy gap is
   -0.1 to 2 A, because the output reads low without a cable, and the tolerances add 0.5 A. The gap of a sensor that reads too
   little, which is the dangerous one, has the other sign: it is found from 2 A at the output on, one that reads too much from 4 A. */
#define LASTING_GAP_FILTER (1.0f / 200.0f)
#define LASTING_GAP_HEALTHY_A 1.0f
#define LASTING_GAP_DEVIATION_A 3.0f
/* The output amplifier clips at +32.8 A and -29.2 A. */
#define CURRENT_OUT_CLIP_A 28.0f
/* 100 us: until the voltage filter has caught up with the inrush. */
#define CLIPPED_PERIODS 20

static bool near(float a, float b, float distance)
{
    return fabsf(a - b) < distance;
}

/* One bad sample is ignored and the last good values stay, several in a row are a fault. */
static bool jumped(Sensors_t *sensors, float currentL_A, float voltageIn_V, float voltageOut_V)
{
    if (near(currentL_A, sensors->currentL_A, CURRENT_JUMP_A) && near(voltageIn_V, sensors->voltageIn_V, VOLTAGE_JUMP_V) &&
        near(voltageOut_V, sensors->voltageOut_V, VOLTAGE_JUMP_V)) {
        sensors->jumps = 0;
        return false;
    }
    sensors->jumps++;
    sensors->failed |= sensors->jumps >= JUMPS_MAX;
    return true;
}

static void checkRipple(Sensors_t *sensors, float rising_V, float seen_A, float periods)
{
    const float expected_A = rising_V * QUARTER_RIPPLE_A_PER_V * periods;
    const float missing_A2 = sensors->missing_A2 + expected_A * (RIPPLE_NEEDED * expected_A - seen_A);
    sensors->missing_A2 = rising_V < RISING_MIN_V || missing_A2 < 0.0f ? 0.0f : missing_A2;
    sensors->failed |= sensors->missing_A2 > MISSING_MAX_A2;
}

/* What leg B delivers must leave through the output shunt or charge the bank. interval: since the last step, in 5 us */
static void checkBalance(Sensors_t *sensors, float delivered_A, float currentOut_A, float voltageOut_V, float interval)
{
    float missingCharge = interval * (delivered_A - currentOut_A) - BANK_A_PER_V * (voltageOut_V - sensors->voltageOut_V); /* A x 5 us */

    /* Clipped, for example when a battery is plugged in: the true current is larger and may explain a gap of this sign. */
    if (currentOut_A > CURRENT_OUT_CLIP_A) {
        sensors->clipped = CLIPPED_PERIODS;
    } else if (currentOut_A < -CURRENT_OUT_CLIP_A) {
        sensors->clipped = -CLIPPED_PERIODS;
    }
    if (sensors->clipped > 0) {
        sensors->clipped--;
        missingCharge = missingCharge > 0.0f ? 0.0f : missingCharge;
    } else if (sensors->clipped < 0) {
        sensors->clipped++;
        missingCharge = missingCharge < 0.0f ? 0.0f : missingCharge;
    }

    sensors->currentGap_A += GAP_FILTER * (missingCharge - interval * sensors->currentGap_A);
    sensors->steadyGap_A += STEADY_GAP_FILTER * (sensors->currentGap_A - sensors->steadyGap_A);
    const float alongCurrent_A = delivered_A < 0.0f ? -sensors->currentGap_A : sensors->currentGap_A;
    sensors->lastingGap_A += LASTING_GAP_FILTER * (alongCurrent_A - sensors->lastingGap_A);
    sensors->failed |= fabsf(sensors->steadyGap_A) > GAP_MAX_A ||
                       !near(sensors->lastingGap_A, LASTING_GAP_HEALTHY_A, LASTING_GAP_DEVIATION_A);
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
    if (jumped(sensors, currentL_A, voltageIn_V, voltageOut_V)) {
        return !sensors->failed;
    }

    /* The part of the inductor current that leg B delivers. */
    const float delivered = ratio > 1.0f ? 1.0f / ratio : 1.0f;
    const float rising_V = ratio > 1.0f ? voltageIn_V * (1.0f - delivered) : (voltageIn_V - voltageOut_V) * ratio;
    const float ripple_A = (float)(sample->currentL - sample->currentLRipple) * calibration->currentL.perCount;
    checkRipple(sensors, rising_V, ripple_A, periods);
    checkBalance(sensors, currentL_A * delivered, currentOut_A, voltageOut_V, interval);

    sensors->currentL_A = currentL_A;
    sensors->currentOut_A = currentOut_A;
    sensors->voltageIn_V = voltageIn_V;
    sensors->voltageOut_V = voltageOut_V;
    return !sensors->failed;
}
