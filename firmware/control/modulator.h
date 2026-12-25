#pragma once
#include <stdbool.h>
#include <stdint.h>

/* HRTIM ticks: 170 MHz x 32 = 5.44 GHz (184 ps). One ADC clock is 4 x 32 of them. ADCs that convert at the same time disturb each
   other unless their triggers keep a fixed phase to that clock (ES0430 2.7.11), so periods and sample moments are multiples. */
#define PWM_ADC_CLOCK_TICKS 128u
/* 200 kHz at full load and large ripple, down to 100 kHz. */
#define PWM_PERIOD_MIN_TICKS (213u * PWM_ADC_CLOCK_TICKS)
#define PWM_PERIOD_MAX_TICKS (2u * PWM_PERIOD_MIN_TICKS)
/* One control step takes about 1200 to 1300 cycles, the shortest period has 850. So a short period runs twice with the same
   values, up to 6 us, and only one of 1500 cycles or more runs once. In between, two periods would take so long that the
   current follows too slowly: these periods are not used. A step then has 8.8 to 12 us. A wider gap costs peak current: the
   first long period starts at the valley of the short ones, which gives 1 A more at 1600 cycles. */
#define PWM_TWICE_MAX_TICKS 32640u
#define PWM_ONCE_MIN_TICKS (1500u * 32u)
/* Shortest time a leg's reference signal is high or low: 200 ns. With 80 ns dead time, 120 ns of real gate pulse are left. */
#define PWM_MIN_PULSE_TICKS 1088u
#define PWM_DEAD_TIME_TICKS 435u
/* The leg that stands still recharges its bootstrap only when it has to. The voltage cannot be measured, so this is timed
   for the worst case: 0.52 mA drain 1 uF by 0.17 V in 320 us. The pulse is longer than PWM_MIN_PULSE_TICKS (400 ns)
   to bring that back, because every pulse costs the same loss, long or short. */
#define PWM_REFRESH_TICKS (32u * PWM_PERIOD_MAX_TICKS)
#define PWM_REFRESH_PULSE_TICKS 2176u
/* The current signal reaches the ADC pin 0.25 us late (amplifier and filter). */
#define PWM_SENSE_DELAY_TICKS 1360u
/* Highest V_OUT / V_IN: 12.5 V to 80 V is 6.4, plus room for losses. */
#define PWM_RATIO_MAX 8.0f

/* Reference signal of each leg, before the HRTIM adds the dead time. Both legs are aligned to the period start:
   leg A is high from 0 to highOffA_ticks (period_ticks = high all period, 0 = low all period),
   leg B is high from highOnB_ticks to the end (0 = high all period).
   "High all period" means no edge. Never write these two values to an HRTIM compare register: a compare event at the period
   beats the period event (RM0440 28.3.7), so leg A would be low all period and drive full reverse current. */
typedef struct {
    uint16_t period_ticks;
    uint16_t highOffA_ticks;
    uint16_t highOnB_ticks;
    uint16_t sample_ticks; /* ADC trigger: the inductor current is at its average here */
    uint16_t rippleSample_ticks; /* second trigger for the current: a quarter of the ripple below the average */
    uint16_t repeats; /* so many periods in a row run with these values */
} PwmCompare_t;

/* The longest period, for the least switching loss, that keeps the peak current at 22.5 A or less. Saturation and
   overshoot add up to 3 A, and with tolerances the trip can come at 26.1 A. At 80 V and 20 A even 200 kHz is slightly above.
   Less current or port voltages close together allow a lower frequency.
   current_A: the target of the current loop, not the measured current, so that noise does not move the frequency.
   It shortens at once but grows slowly from last_ticks, 2.3 ms for the whole range: when a battery is pulled the target drops,
   and a longer period would then slow the loop down just when it has to be fast. */
uint16_t MODULATOR_Period(uint16_t last_ticks, float voltageIn_V, float voltageOut_V, float current_A);

/* The period to run with: the next shorter one outside the gap. Keep the value from MODULATOR_Period for its next call, so that
   crossing the gap takes its time as well. */
static inline uint16_t MODULATOR_Usable(uint16_t period_ticks)
{
    return period_ticks > PWM_TWICE_MAX_TICKS && period_ticks < PWM_ONCE_MIN_TICKS ? PWM_TWICE_MAX_TICKS : period_ticks;
}

static inline uint16_t MODULATOR_Repeats(uint16_t period_ticks)
{
    return period_ticks < PWM_ONCE_MIN_TICKS ? 2u : 1u;
}

/* The nearest moment at which an ADC trigger may come. */
static inline uint16_t MODULATOR_AdcTrigger(uint32_t ticks)
{
    return (uint16_t)((ticks + PWM_ADC_CLOCK_TICKS / 2u) & ~(PWM_ADC_CLOCK_TICKS - 1u));
}

/* Ticks in units of the shortest period, 5 us. Multiplied, because a division takes 14 cycles. */
static inline float MODULATOR_Periods(uint32_t ticks)
{
    return (float)ticks * (1.0f / (float)PWM_PERIOD_MIN_TICKS);
}

/* The time from one control step to the next. */
static inline uint32_t MODULATOR_Interval(uint16_t period_ticks)
{
    return (uint32_t)period_ticks * MODULATOR_Repeats(period_ticks);
}

/* current_A: the inductor current to expect. The dead time of every leg that switches works against it and is made up for.
   refresh: the leg that stands still switches once, to recharge its bootstrap.
   ratio = wanted V_OUT / V_IN. Too low a ratio drives current backwards into V_IN, so there is no safe default:
   returns false for NaN, and the caller must then switch all four outputs off. */
bool MODULATOR_Compute(float ratio, float current_A, uint16_t period_ticks, bool refresh, PwmCompare_t *compare);
