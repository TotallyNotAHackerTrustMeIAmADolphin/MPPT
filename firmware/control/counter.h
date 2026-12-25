#pragma once
#include <stdint.h>

/* > 0 from V_IN to V_OUT, at both ports */
typedef struct {
    float in_A, out_A;
} PortCurrents_t;

/* Mean currents at the ports, from the inductor current and the time for which each high side conducts. Within 1 %, without the
   tolerance of the sensor. Zero for ratio 0 = off. */
PortCurrents_t COUNTER_PortCurrents(float currentL_A, float ratio, uint16_t period_ticks);

/* Coulomb counting: what went through the converter, less what came back. All zero = start. Charge and energy are integers,
   because a float stops growing when the steps get small beside the sum. */
typedef struct {
    float zero_A; /* what the inductor sensor shows while nothing flows: 50 mA would add up to 1.2 Ah a day */
    int64_t chargeIn_nC, chargeOut_nC;
    int64_t energyIn_uJ, energyOut_uJ;
} Counter_t;

/* All FETs are off. The body diodes of the two high sides block in both directions, so the current is zero. */
void COUNTER_Rest(Counter_t *counter, float currentL_A, uint32_t time_ms);
void COUNTER_Add(Counter_t *counter, PortCurrents_t currents, float voltageIn_V, float voltageOut_V, uint32_t time_ms);
void COUNTER_Reset(Counter_t *counter);
