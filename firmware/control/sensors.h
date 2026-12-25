#pragma once
#include "calibration.h"
#include <stdbool.h>
#include <stdint.h>

/* Raw ADC values. Currents: one 12-bit conversion each, at PwmCompare_t.sample_ticks, currentLRipple at rippleSample_ticks.
   Voltages: sum of VOLTAGE_OVERSAMPLING conversions, added up by the ADC. One count of V_OUT more or less between two periods
   looks like 12 A into the bank, so single conversions let 4 mV of noise switch off a healthy converter. */
typedef struct {
    uint16_t currentL;
    uint16_t currentLRipple;
    uint16_t currentOut;
    uint16_t voltageIn;
    uint16_t voltageOut;
} AdcSample_t;

/* The trips use the same pins as the ADC: a broken sensor blinds its own trip. So the sensors are checked against
   each other here. All zero = start. */
typedef struct {
    float currentL_A; /* > 0 from V_IN to V_OUT */
    float voltageIn_V;
    float voltageOut_V;
    float currentOut_A;
    float currentGap_A; /* low-passed: current into the output capacitors that no sensor explains */
    float steadyGap_A;  /* low-passed once more, against the noise */
    float lastingGap_A; /* over 2 ms and > 0 along the current: the error of a current sensor */
    float missing_A2;   /* evidence that the ripple is missing, 0 = none */
    uint8_t jumps;      /* samples in a row that changed faster than the hardware can */
    int8_t clipped;     /* steps for which a clipped output current still counts, with its sign */
    bool started;
    bool failed;        /* stays set */
} Sensors_t;

/* Once per control step. ratio and period_ticks = the ones that the samples come from.
   Returns false when the sensors contradict each other: switch all outputs off. */
bool SENSORS_Update(Sensors_t *sensors, const Calibration_t *calibration, const AdcSample_t *sample, float ratio,
                    uint16_t period_ticks);
