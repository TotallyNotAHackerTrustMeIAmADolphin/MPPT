#pragma once

typedef enum { FET_HIGH_A, FET_LOW_A, FET_HIGH_B, FET_LOW_B, FET_BOTH_LOW, FET_NONE } Fet_t;
typedef enum { START_TEST_RUNNING, START_TEST_PASSED, START_TEST_FAILED } StartTestResult_t;

typedef struct {
    Fet_t fet;
    float length_us;
} StartPulse_t;

/* Finds a shorted FET before the converter starts: one FET at a time is switched on, and the inductor current shows whether
   another one conducts. In between, both low sides together charge the bootstraps.
   It needs voltage: below about 5 V at the output a shorted Q203 or Q204 looks healthy, and a shorted Q202 is found only by
   shorting V_IN for the length of one pulse. A FET that never switches on also looks healthy. All zero = start. */
typedef struct {
    unsigned pulses; /* done so far */
    unsigned rests;  /* slots without a pulse since the last one */
    StartPulse_t last;
    float voltageIn_V, voltageOut_V; /* at the start, they decide the order */
} StartTest_t;

#define START_TEST_PULSE_MAX_us 3.2f
/* From the end of a pulse to the measurement at rest, at least. */
#define START_TEST_REST_us 15.0f

/* Call it once per slot, the first time after a slot with all FETs off. A slot is the pulse in *next, then all FETs off.
   pulse_A: inductor current at the end of the pulse, rest_A: at the end of the slot. */
StartTestResult_t START_TEST_Step(StartTest_t *test, float pulse_A, float rest_A, float voltageIn_V, float voltageOut_V,
                                  StartPulse_t *next);
