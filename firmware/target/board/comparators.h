#pragma once
#include "trips.h"
#include <stdbool.h>
#include <stdint.h>

/* The four trips that switch all FETs off without the CPU: DAC -> comparator -> fault input of the HRTIM. */

/* After CubeMX's set-up. The trips are armed from here on, at the codes given. */
void COMPARATORS_Init(const TripCodes_t *codes);

/* Provokes every trip once and checks that it, and only it, keeps the outputs from switching on. Then sets the codes.
   Takes about 11 ms. Both references must be low, so that no FET conducts even if a trip is dead. */
bool COMPARATORS_Test(const TripCodes_t *codes);

/* Until the next reset nobody can change the comparators, the fault inputs and the dead time.
   Returns false when a lock did not take. */
bool COMPARATORS_Lock(void);

bool COMPARATORS_HasCodes(const TripCodes_t *codes);

/* HRTIM_ISR_FLTx of the trips that came since the last clear. */
uint32_t COMPARATORS_Trips(void);
void COMPARATORS_ClearTrips(void);
