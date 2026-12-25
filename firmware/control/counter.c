#include "counter.h"
#include "modulator.h"
#include <math.h>

/* A quarter of a second: averages the noise, and is ready long before anybody starts the converter. */
#define ZERO_FILTER_PER_ms (1.0f / 256.0f)
/* More than any healthy sensor is off: the current has not died yet. */
#define ZERO_MAX_A 1.0f

/* The part of the period for which a port is connected to the inductor. While both FETs of a leg are off, 80 ns at each edge, the
   current finds its own way through a body diode: through the high side when it flows from the inductor into the port. */
static float connectedShare(uint16_t high_ticks, uint16_t period_ticks, bool flowsIntoPort)
{
    const bool switches = high_ticks > 0u && high_ticks < period_ticks;
    const float dead_ticks = !switches ? 0.0f : flowsIntoPort ? (float)PWM_DEAD_TIME_TICKS : -(float)PWM_DEAD_TIME_TICKS;
    return ((float)high_ticks + dead_ticks) / (float)period_ticks;
}

PortCurrents_t COUNTER_PortCurrents(float currentL_A, float ratio, uint16_t period_ticks)
{
    PwmCompare_t legs;
    if (!(ratio > 0.0f) || !MODULATOR_Compute(ratio, currentL_A, period_ticks, false, &legs)) {
        return (PortCurrents_t){0.0f, 0.0f};
    }
    const uint16_t highB_ticks = (uint16_t)(period_ticks - legs.highOnB_ticks);
    return (PortCurrents_t){
        .in_A = currentL_A * connectedShare(legs.highOffA_ticks, period_ticks, currentL_A < 0.0f),
        .out_A = currentL_A * connectedShare(highB_ticks, period_ticks, currentL_A > 0.0f),
    };
}

void COUNTER_Rest(Counter_t *counter, float currentL_A, uint32_t time_ms)
{
    if (fabsf(currentL_A) < ZERO_MAX_A) {
        counter->zero_A += fminf((float)time_ms * ZERO_FILTER_PER_ms, 1.0f) * (currentL_A - counter->zero_A);
    }
}

void COUNTER_Add(Counter_t *counter, PortCurrents_t currents, float voltageIn_V, float voltageOut_V, uint32_t time_ms)
{
    /* uA x ms = nC, mW x ms = uJ. A step fits into 32 bits for 100 ms at 21 A. Straight to 64 bits, the compiler goes through
       double and that takes 2 KB of flash. */
    const float time = (float)time_ms;
    counter->chargeIn_nC += (int32_t)(currents.in_A * 1e6f * time);
    counter->chargeOut_nC += (int32_t)(currents.out_A * 1e6f * time);
    counter->energyIn_uJ += (int32_t)(currents.in_A * voltageIn_V * 1e3f * time);
    counter->energyOut_uJ += (int32_t)(currents.out_A * voltageOut_V * 1e3f * time);
}

void COUNTER_Reset(Counter_t *counter)
{
    *counter = (Counter_t){.zero_A = counter->zero_A};
}
