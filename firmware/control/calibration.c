#include "calibration.h"

#define VREF_V 3.32f
#define VOLT_PER_COUNT (VREF_V / 4096.0f * 204.7f / 4.7f / (float)VOLTAGE_OVERSAMPLING)
#define AMP_PER_COUNT (VREF_V / 4096.0f / 0.05f) /* both amplifiers: 50 mV/A */
#define ZERO_CURRENT_COUNTS 2048.0f

const Calibration_t CALIBRATION_NOMINAL = {
    .currentL = {-AMP_PER_COUNT, AMP_PER_COUNT * ZERO_CURRENT_COUNTS},
    .currentOut = {-AMP_PER_COUNT, AMP_PER_COUNT * ZERO_CURRENT_COUNTS},
    .voltageIn = {VOLT_PER_COUNT, 0.0f},
    .voltageOut = {VOLT_PER_COUNT, 0.0f},
};

/* 3.3 V rail: reference 2 %, its divider 1.6 %. Voltage divider: 2 %, shunt: 1 %. Together at most 5.6 %. */
#define GAIN_ERROR_MAX 0.06f
/* The parts are off by less than a fifth of that. The rest is for the ripple, whose mean the ADC does not see, and the multimeter.
   With 0.5 A the reverse trip could end up above the 3.12 V that the amplifier is sure to reach. */
#define ZERO_ERROR_MAX 0.4f

/* Points that are too close together turn a small reading error into a large one at full scale. */
#define VOLTAGE_SPAN_MIN_V 5.0f
#define CURRENT_SPAN_MIN_A 1.0f

/* Without enough span the result is a scale that is never plausible. */
static Scale_t fit(float lowCounts, float highCounts, float low, float high, float spanMin)
{
    const float span = high - low;
    if (!(span >= spanMin) || highCounts == lowCounts) {
        return (Scale_t){0.0f, 0.0f};
    }
    const float perCount = span / (highCounts - lowCounts);
    return (Scale_t){perCount, low - perCount * lowCounts};
}

bool CALIBRATION_Compute(Calibration_t *calibration, const CalibrationPoint_t points[POINT_COUNT])
{
    const CalibrationPoint_t *low = &points[POINT_VOLTAGE_LOW], *high = &points[POINT_VOLTAGE_HIGH];
    const CalibrationPoint_t *lowCurrent = &points[POINT_CURRENT_LOW], *highCurrent = &points[POINT_CURRENT_HIGH];

    if (low->taken != high->taken || lowCurrent->taken != highCurrent->taken || (!low->taken && !lowCurrent->taken)) {
        return false;
    }
    if (low->taken) {
        calibration->voltageIn = fit(low->counts.voltageIn, high->counts.voltageIn, low->actual, high->actual, VOLTAGE_SPAN_MIN_V);
        calibration->voltageOut = fit(low->counts.voltageOut, high->counts.voltageOut, low->actual, high->actual, VOLTAGE_SPAN_MIN_V);
    }
    if (lowCurrent->taken) {
        calibration->currentL = fit(lowCurrent->counts.currentL, highCurrent->counts.currentL, lowCurrent->actual, highCurrent->actual,
                                    CURRENT_SPAN_MIN_A);
        calibration->currentOut = fit(lowCurrent->counts.currentOut, highCurrent->counts.currentOut, lowCurrent->actual,
                                      highCurrent->actual, CURRENT_SPAN_MIN_A);
    }
    return true;
}

/* Written so that NaN is refused. */
static bool within(float value, float middle, float distance)
{
    return value >= middle - distance && value <= middle + distance;
}

static bool scaleIsPlausible(const Scale_t *scale, const Scale_t *nominal)
{
    const float zeroCounts = CALIBRATION_Counts(nominal, 0.0f);
    return within(scale->perCount / nominal->perCount, 1.0f, GAIN_ERROR_MAX) &&
           within(CALIBRATION_Value(scale, zeroCounts), 0.0f, ZERO_ERROR_MAX);
}

bool CALIBRATION_IsPlausible(const Calibration_t *calibration)
{
    return scaleIsPlausible(&calibration->currentL, &CALIBRATION_NOMINAL.currentL) &&
           scaleIsPlausible(&calibration->currentOut, &CALIBRATION_NOMINAL.currentOut) &&
           scaleIsPlausible(&calibration->voltageIn, &CALIBRATION_NOMINAL.voltageIn) &&
           scaleIsPlausible(&calibration->voltageOut, &CALIBRATION_NOMINAL.voltageOut);
}
