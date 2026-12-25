#include "edges.h"

/* 47 ns after the period start. The shortest compare value is 0x60, the rest leaves time for the update of the registers. Whole ADC
   clocks, so that the sample moments stay multiples of them. */
#define START_TICKS (2u * PWM_ADC_CLOCK_TICKS)
#define TICKS_PER_us 5440.0f
/* Where an idle leg goes into its rest state. */
#define PARK_TICKS (PWM_PERIOD_MIN_TICKS / 2u)
/* Time for the two conversions of the first trigger. */
#define NEXT_TRIGGER_TICKS 5440u

static uint16_t delayed(uint32_t ticks)
{
    return (uint16_t)(ticks + START_TICKS);
}

TimerEdges_t EDGES_Run(const PwmCompare_t *compare)
{
    const bool switchesA = compare->highOffA_ticks < compare->period_ticks;
    const bool switchesB = compare->highOnB_ticks > 0u;
    return (TimerEdges_t){
        .period_ticks = compare->period_ticks,
        .riseA_ticks = compare->highOffA_ticks > 0u ? START_TICKS : EDGE_NONE,
        .fallA_ticks = switchesA ? delayed(compare->highOffA_ticks) : EDGE_NONE,
        .riseB_ticks = compare->highOnB_ticks < compare->period_ticks ? delayed(compare->highOnB_ticks) : EDGE_NONE,
        .fallB_ticks = switchesB ? START_TICKS : EDGE_NONE,
        .sample_ticks = delayed(compare->sample_ticks),
        .rippleSample_ticks = delayed(compare->rippleSample_ticks),
        .repetition = (uint16_t)(compare->repeats - 1u),
    };
}

static TimerEdges_t singleFet(Fet_t fet, uint16_t on_ticks, uint16_t off_ticks)
{
    TimerEdges_t edges = {
        .period_ticks = PWM_PERIOD_MIN_TICKS,
        .riseA_ticks = EDGE_NONE,
        .fallA_ticks = off_ticks,
        .riseB_ticks = EDGE_NONE,
        .fallB_ticks = off_ticks,
        .sample_ticks = MODULATOR_AdcTrigger(off_ticks + PWM_SENSE_DELAY_TICKS),
        .rippleSample_ticks = MODULATOR_AdcTrigger(off_ticks + PWM_SENSE_DELAY_TICKS + NEXT_TRIGGER_TICKS),
    };
    switch (fet) {
    case FET_HIGH_A:
        edges.riseA_ticks = on_ticks;
        break;
    case FET_LOW_A:
        edges.fallA_ticks = on_ticks;
        edges.riseA_ticks = off_ticks;
        break;
    case FET_HIGH_B:
        edges.riseB_ticks = on_ticks;
        break;
    case FET_LOW_B:
        edges.fallB_ticks = on_ticks;
        edges.riseB_ticks = off_ticks;
        break;
    case FET_BOTH_LOW:
    case FET_NONE:
        break;
    }
    return edges;
}

TimerEdges_t EDGES_Pulse(const StartPulse_t *pulse)
{
    const uint32_t length_ticks = (uint32_t)(pulse->length_us * TICKS_PER_us) + PWM_DEAD_TIME_TICKS;
    return singleFet(pulse->fet, START_TICKS, delayed(length_ticks));
}

TimerEdges_t EDGES_Idle(Fet_t fet)
{
    return singleFet(fet, EDGE_NONE, PARK_TICKS);
}
