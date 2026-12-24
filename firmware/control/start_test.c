#include "start_test.h"
#include <math.h>
#include <stdbool.h>

#define INDUCTANCE_uH 15.0f
#define PULSES 4u
/* Offset of the amplifier and the ADC. */
#define ZERO_A 1.0f
/* Tolerance and saturation of the inductor, timing of the sample. */
#define EXPECTED_TOLERANCE 0.25f
/* The current dies within one slot against 5 V. A shorted FET keeps it circulating, there only the forward voltage of a diode
   brakes it. Into an empty port that is all there is even on a healthy board: up to 11 A take about 150 us. */
#define BRAKING_VOLTAGE_V 5.0f
#define RESTS_INTO_EMPTY_PORT 12u

/* Switching on one FET of a leg while the other one is shorted shorts a capacitor bank, so the order matters.
   No current with all FETs off proves that the high side at the higher voltage is healthy: the low side of that leg is
   safe and tests the high side of the other leg. The high sides start at the lower voltage, where a short does less harm. */
static Fet_t fetOfPulse(const StartTest_t *test)
{
    static const Fet_t inputHigher[PULSES] = {FET_LOW_A, FET_LOW_B, FET_HIGH_B, FET_HIGH_A};
    static const Fet_t outputHigher[PULSES] = {FET_LOW_B, FET_LOW_A, FET_HIGH_A, FET_HIGH_B};
    return (test->voltageIn_V > test->voltageOut_V ? inputHigher : outputHigher)[test->pulses];
}

/* A high side alone drives current through the body diode of the other high side, but only downhill. A low side alone does nothing. */
static float expected_A(Fet_t fet, float voltageIn_V, float voltageOut_V)
{
    const float downhill_V = voltageIn_V - voltageOut_V;
    const bool conducts = (fet == FET_HIGH_A && downhill_V > 0.0f) || (fet == FET_HIGH_B && downhill_V < 0.0f);
    return conducts ? downhill_V / INDUCTANCE_uH * START_TEST_PULSE_us : 0.0f;
}

StartTestResult_t START_TEST_Step(StartTest_t *test, float pulse_A, float rest_A, float voltageIn_V, float voltageOut_V,
                                  Fet_t *fet)
{
    const bool firstCall = test->pulses == 0u && test->rests == 0u;
    if (firstCall) {
        *test = (StartTest_t){.fet = FET_NONE, .voltageIn_V = voltageIn_V, .voltageOut_V = voltageOut_V};
    }
    *fet = FET_NONE;

    /* Written so that NaN fails. */
    if (test->rests == 0u) {
        const float healthy_A = expected_A(test->fet, voltageIn_V, voltageOut_V);
        if (!(fabsf(pulse_A - healthy_A) < ZERO_A + EXPECTED_TOLERANCE * fabsf(healthy_A))) {
            return START_TEST_FAILED;
        }
    }
    if (!(fabsf(rest_A) < ZERO_A)) {
        const float braking_V = test->fet == FET_HIGH_A ? voltageOut_V : test->fet == FET_HIGH_B ? voltageIn_V : INFINITY;
        test->rests++;
        return braking_V < BRAKING_VOLTAGE_V && test->rests < RESTS_INTO_EMPTY_PORT ? START_TEST_RUNNING : START_TEST_FAILED;
    }
    if (test->pulses == PULSES) {
        return START_TEST_PASSED;
    }
    test->fet = *fet = fetOfPulse(test);
    test->pulses++;
    test->rests = 0u;
    return START_TEST_RUNNING;
}
