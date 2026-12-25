#include "start_test.h"
#include <math.h>
#include <stdbool.h>

#define INDUCTANCE_uH 15.0f
#define PULSES 5u
/* 2.7 A in the inductor, enough to see. No longer than that: if the other FET of the leg is shorted, this is how long a
   capacitor bank is shorted. */
#define PULSE_Vus 40.0f
/* Offset of the amplifier and the ADC. */
#define ZERO_A 1.0f
/* Tolerance of the inductor, timing of the sample. */
#define EXPECTED_TOLERANCE 0.25f
/* The current dies within one slot against 5 V. A shorted FET keeps it circulating, there only the forward voltage of a diode
   brakes it. Into an empty port that is all there is even on a healthy board: about 30 us. */
#define BRAKING_VOLTAGE_V 5.0f
#define RESTS_INTO_EMPTY_PORT 5u
/* The forward voltage of a body diode and the error between the two voltage measurements. */
#define NEARLY_EQUAL_V 2.5f

/* Switching on one FET of a leg while the other one is shorted shorts a capacitor bank, so the order matters.
   No current with all FETs off proves that the high side at the clearly higher voltage is healthy: the low side of that leg
   is safe and tests the high side of the other leg.
   A shorted high side charges an empty bank on the other side to one diode drop below its own. So with nearly equal voltages
   the high side at the higher one is the suspect, and its low side comes second. */
static bool legAFirst(float voltageIn_V, float voltageOut_V)
{
    const bool inputHigher = voltageIn_V > voltageOut_V;
    const bool nearlyEqual = fabsf(voltageIn_V - voltageOut_V) < NEARLY_EQUAL_V;
    return inputHigher != nearlyEqual;
}

/* The high sides come last, with charged bootstraps, and begin at the lower voltage, where a short does less harm. */
static Fet_t fetOfPulse(const StartTest_t *test)
{
    static const Fet_t startWithA[PULSES] = {FET_LOW_A, FET_LOW_B, FET_BOTH_LOW, FET_HIGH_B, FET_HIGH_A};
    static const Fet_t startWithB[PULSES] = {FET_LOW_B, FET_LOW_A, FET_BOTH_LOW, FET_HIGH_A, FET_HIGH_B};
    return (legAFirst(test->voltageIn_V, test->voltageOut_V) ? startWithA : startWithB)[test->pulses];
}

/* The voltage that drives the current if the FET under test is shorted: a low side tests the high side of the other leg,
   a high side tests both low sides. */
static StartPulse_t pulseFor(Fet_t fet, float voltageIn_V, float voltageOut_V)
{
    const float driving_V = fet == FET_LOW_B || fet == FET_HIGH_A ? voltageIn_V : voltageOut_V;
    return (StartPulse_t){fet, fminf(PULSE_Vus / fmaxf(driving_V, 1.0f), START_TEST_PULSE_MAX_us)};
}

/* A high side alone drives current through the body diode of the other high side, but only downhill. A low side does nothing. */
static float expected_A(const StartPulse_t *pulse, float voltageIn_V, float voltageOut_V)
{
    const float downhill_V = voltageIn_V - voltageOut_V;
    const bool conducts = (pulse->fet == FET_HIGH_A && downhill_V > 0.0f) || (pulse->fet == FET_HIGH_B && downhill_V < 0.0f);
    return conducts ? downhill_V / INDUCTANCE_uH * pulse->length_us : 0.0f;
}

StartTestResult_t START_TEST_Step(StartTest_t *test, float pulse_A, float rest_A, float voltageIn_V, float voltageOut_V,
                                  StartPulse_t *next)
{
    const bool firstCall = test->pulses == 0u && test->rests == 0u;
    if (firstCall) {
        *test = (StartTest_t){.last = {FET_NONE, 0.0f}, .voltageIn_V = voltageIn_V, .voltageOut_V = voltageOut_V};
    }
    *next = (StartPulse_t){FET_NONE, 0.0f};

    /* Written so that NaN fails. */
    if (test->rests == 0u) {
        const float healthy_A = expected_A(&test->last, voltageIn_V, voltageOut_V);
        if (!(fabsf(pulse_A - healthy_A) < ZERO_A + EXPECTED_TOLERANCE * fabsf(healthy_A))) {
            return START_TEST_FAILED;
        }
    }
    if (!(fabsf(rest_A) < ZERO_A)) {
        const Fet_t fet = test->last.fet;
        const float braking_V = fet == FET_HIGH_A ? voltageOut_V : fet == FET_HIGH_B ? voltageIn_V : INFINITY;
        test->rests++;
        return braking_V < BRAKING_VOLTAGE_V && test->rests < RESTS_INTO_EMPTY_PORT ? START_TEST_RUNNING : START_TEST_FAILED;
    }
    if (test->pulses == PULSES) {
        return START_TEST_PASSED;
    }
    test->last = *next = pulseFor(fetOfPulse(test), voltageIn_V, voltageOut_V);
    test->pulses++;
    test->rests = 0u;
    return START_TEST_RUNNING;
}
