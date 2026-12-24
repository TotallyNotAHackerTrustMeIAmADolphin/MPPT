#pragma once

typedef enum { FET_HIGH_A, FET_LOW_A, FET_HIGH_B, FET_LOW_B, FET_NONE } Fet_t;
typedef enum { START_TEST_RUNNING, START_TEST_PASSED, START_TEST_FAILED } StartTestResult_t;

/* Finds a shorted FET before the converter starts: one FET at a time is switched on, and the inductor current shows whether
   another one conducts. It also charges both bootstraps. With an empty output a shorted Q204 (low side B) looks healthy.
   All zero = start. */
typedef struct {
    unsigned pulses; /* done so far */
    unsigned rests;  /* slots without a pulse since the last one */
    Fet_t fet;       /* on in the last slot */
    float voltageIn_V, voltageOut_V; /* at the start, they decide the order */
} StartTest_t;

/* One slot: *fet conducts for START_TEST_PULSE_us, then all are off until START_TEST_SLOT_us are over. */
#define START_TEST_PULSE_us 2.0f
#define START_TEST_SLOT_us 20.0f

/* Call it once per slot, the first time after a slot with all FETs off.
   pulse_A: inductor current at the end of the pulse, rest_A: at the end of the slot. */
StartTestResult_t START_TEST_Step(StartTest_t *test, float pulse_A, float rest_A, float voltageIn_V, float voltageOut_V,
                                  Fet_t *fet);
