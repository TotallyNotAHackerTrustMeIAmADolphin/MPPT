#pragma once
#include <stdbool.h>
#include <stdint.h>

#define VOLTAGE_OVERSAMPLING 8u

/* From ADC counts to volts or amperes: a straight line. */
typedef struct {
    float perCount;
    float atZero; /* what 0 counts mean */
} Scale_t;

typedef struct {
    Scale_t currentL, currentOut; /* both signals are inverted: perCount < 0 */
    Scale_t voltageIn, voltageOut; /* of the sum of VOLTAGE_OVERSAMPLING conversions */
} Calibration_t;

/* As the parts are labelled. */
extern const Calibration_t CALIBRATION_NOMINAL;

static inline float CALIBRATION_Value(const Scale_t *scale, float counts)
{
    return scale->perCount * counts + scale->atZero;
}

static inline float CALIBRATION_Counts(const Scale_t *scale, float value)
{
    return (value - scale->atZero) / scale->perCount;
}

/* Counts like in AdcSample_t, averaged. */
typedef struct {
    float currentL, currentOut, voltageIn, voltageOut;
} MeanSample_t;

/* A multimeter shows actual_V or actual_A, the ADC counts. Voltage: input and output are connected to each other.
   Current: the converter steps down, then the inductor and the output carry the same. */
typedef struct {
    MeanSample_t counts;
    float actual;
    bool taken;
} CalibrationPoint_t;

enum { POINT_VOLTAGE_LOW, POINT_VOLTAGE_HIGH, POINT_CURRENT_LOW, POINT_CURRENT_HIGH, POINT_COUNT };

/* Changes the voltages, the currents or both, whatever has two points. Returns false for half a pair or none at all. */
bool CALIBRATION_Compute(Calibration_t *calibration, const CalibrationPoint_t points[POINT_COUNT]);

/* Can the tolerances of the parts explain it? If not, something was typed or connected wrong. It moves the limits and the trips,
   so a wrong one is as dangerous as a broken sensor. */
bool CALIBRATION_IsPlausible(const Calibration_t *calibration);
