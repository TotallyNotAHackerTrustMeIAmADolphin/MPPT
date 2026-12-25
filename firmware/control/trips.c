#include "trips.h"

#define TRIP_ABOVE_LIMIT_mV 2000u
#define TRIP_MAX_mV 86000u
#define TRIP_CURRENT_A 27.0f
#define V_PER_mV 0.001f

/* The comparators see the same pins as the ADC and their DACs have the same reference, so the calibration of the ADC is theirs too.
   Without it a reading that was corrected and a trip that was not would drift apart. */
static uint16_t voltageCode(const Scale_t *scale, const Scale_t *nominal, uint32_t limit_mV)
{
    const uint32_t trip_mV = limit_mV > TRIP_MAX_mV - TRIP_ABOVE_LIMIT_mV ? TRIP_MAX_mV : limit_mV + TRIP_ABOVE_LIMIT_mV;
    const float counts = CALIBRATION_Counts(scale, (float)trip_mV * V_PER_mV);
    const float most = CALIBRATION_Counts(nominal, (float)TRIP_MAX_mV * V_PER_mV);
    return (uint16_t)((counts < most ? counts : most) / (float)VOLTAGE_OVERSAMPLING);
}

TripCodes_t TRIPS_Compute(const Calibration_t *calibration, uint32_t voltageInMax_mV, uint32_t voltageOutMax_mV)
{
    const Calibration_t *nominal = &CALIBRATION_NOMINAL;
    const TripCodes_t codes = {
        .currentForward = (uint16_t)CALIBRATION_Counts(&calibration->currentL, TRIP_CURRENT_A),  /* 1.66 V - 27 A x 50 mV/A = 0.31 V */
        .currentReverse = (uint16_t)CALIBRATION_Counts(&calibration->currentL, -TRIP_CURRENT_A), /* 3.01 V */
        .voltageOut = voltageCode(&calibration->voltageOut, &nominal->voltageOut, voltageOutMax_mV),
        .voltageIn = voltageCode(&calibration->voltageIn, &nominal->voltageIn, voltageInMax_mV),
    };
    return codes;
}
