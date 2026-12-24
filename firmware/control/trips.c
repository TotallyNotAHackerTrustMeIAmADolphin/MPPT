#include "trips.h"

#define TRIP_ABOVE_LIMIT_mV 2000u
#define TRIP_MAX_mV 86000u

static uint16_t voltageCode(uint32_t limit_mV)
{
    const uint32_t trip_mV = limit_mV > TRIP_MAX_mV - TRIP_ABOVE_LIMIT_mV ? TRIP_MAX_mV : limit_mV + TRIP_ABOVE_LIMIT_mV;
    /* divider 4.7 k / 204.7 k, VREF 3.32 V, 4096 steps */
    return (uint16_t)((float)trip_mV * (4.7f / 204.7f) * (4096.0f / 3320.0f));
}

TripCodes_t TRIPS_Compute(uint32_t voltageInMax_mV, uint32_t voltageOutMax_mV)
{
    const TripCodes_t codes = {
        .currentForward = 382,  /* +27 A: 1.66 V - 27 A x 50 mV/A = 0.31 V */
        .currentReverse = 3713, /* -27 A: 3.01 V */
        .voltageOut = voltageCode(voltageOutMax_mV),
        .voltageIn = voltageCode(voltageInMax_mV),
    };
    return codes;
}
