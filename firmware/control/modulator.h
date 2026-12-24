#pragma once
#include <stdbool.h>
#include <stdint.h>

/* HRTIM ticks: 170 MHz x 32 = 5.44 GHz (184 ps). 200 kHz. */
#define PWM_PERIOD_TICKS 27200u
/* Shortest time a leg's reference signal is high or low: 200 ns. With 80 ns dead time, 120 ns of real gate pulse are left. */
#define PWM_MIN_PULSE_TICKS 1088u
/* The leg that stands still recharges its bootstrap once in this many periods. */
#define PWM_REFRESH_PERIODS 16u
/* Highest V_OUT / V_IN: 12.5 V to 80 V is 6.4, plus room for losses. */
#define PWM_RATIO_MAX 8.0f

/* Reference signal of each leg, before the HRTIM adds the dead time. Both legs are aligned to the period start:
   leg A is high from 0 to highOffA_ticks (PWM_PERIOD_TICKS = high all period),
   leg B is high from highOnB_ticks to the end (0 = high all period). */
typedef struct {
    uint16_t highOffA_ticks;
    uint16_t highOnB_ticks;
} PwmCompare_t;

/* ratio = wanted V_OUT / V_IN. Too low a ratio drives current backwards into V_IN, so there is no safe default:
   returns false for NaN, and the caller must then switch all four outputs off. */
bool MODULATOR_Compute(float ratio, uint32_t periodIndex, PwmCompare_t *compare);
