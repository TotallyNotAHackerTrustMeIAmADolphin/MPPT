#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Raw 12 bit values. */
typedef struct {
    uint16_t fetA, fetB; /* NTC beside Q202 and Q204, against 10 k to the reference */
    uint16_t mcu;        /* sensor in the chip */
} TemperatureSample_t;

/* Written into every chip by ST: the raw values of its sensor at 30 and 130 C with 3.0 V as reference. */
typedef struct {
    uint16_t at30C, at130C;
} McuCalibration_t;

/* All zero = start. */
typedef struct {
    float fetA_C, fetB_C, mcu_C;
    bool started;
} Temperatures_t;

/* Every new sample moves the temperatures by 1/16 of the difference, so that a single wrong one does nothing. */
void TEMPERATURE_Update(Temperatures_t *temperatures, const TemperatureSample_t *sample, const McuCalibration_t *calibration);

/* The share of the maximum current that is still allowed, from 1 down to 0. 0 = switch off: too hot, or a sensor is open or
   shorted. */
float TEMPERATURE_CurrentShare(const Temperatures_t *temperatures);
