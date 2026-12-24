#pragma once
#include <stdint.h>

/* DAC codes (12 bit) of the four comparators that stop all FETs without the CPU.
   The control loop has no access to them: a wrong controller must not be able to move a trip. */
typedef struct {
    uint16_t currentForward; /* trips when the signal is below: the current signal is inverted */
    uint16_t currentReverse; /* trips when the signal is above */
    uint16_t voltageOut;     /* trips when the signal is above */
    uint16_t voltageIn;      /* trips when the signal is above */
} TripCodes_t;

/* The voltage trips sit 2 V above the user's limits, but never above 86 V. */
TripCodes_t TRIPS_Compute(uint32_t voltageInMax_mV, uint32_t voltageOutMax_mV);
