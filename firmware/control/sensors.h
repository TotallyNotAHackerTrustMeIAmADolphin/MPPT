#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Raw 12-bit ADC values, taken once per period at PwmCompare_t.sample_ticks, currentLRipple at rippleSample_ticks. */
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
    float currentGap_A; /* low-passed: current into the output capacitors that no sensor explains */
    uint8_t jumps;      /* samples in a row that changed faster than the hardware can */
    uint8_t flat;       /* periods in a row without the ripple that must be there */
    int8_t clipped;     /* periods for which a clipped output current still counts, with its sign */
    bool started;
    bool failed;        /* stays set */
} Sensors_t;

/* Once per period. ratio and period_ticks = the ones that MODULATOR_Compute used last.
   Returns false when the sensors contradict each other: switch all outputs off. */
bool SENSORS_Update(Sensors_t *sensors, const AdcSample_t *sample, float ratio, uint16_t period_ticks);
