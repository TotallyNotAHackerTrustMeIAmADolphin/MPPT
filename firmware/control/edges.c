#include "edges.h"

/* 35 ns after the period start. The shortest compare value is 0x60, twice that leaves time for the update of the registers. */
#define START_TICKS 0xC0u
#define PULSE_START_TICKS (PWM_PERIOD_MIN_TICKS / 5u)
#define PULSE_END_TICKS (PULSE_START_TICKS + (uint32_t)(START_TEST_PULSE_us * 5440.0f))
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
    };
}

static TimerEdges_t pulse(Fet_t fet, uint16_t on_ticks)
{
    const uint16_t off_ticks = PULSE_END_TICKS;
    TimerEdges_t edges = {
        .period_ticks = PWM_PERIOD_MIN_TICKS,
        .riseA_ticks = EDGE_NONE,
        .fallA_ticks = off_ticks,
        .riseB_ticks = EDGE_NONE,
        .fallB_ticks = off_ticks,
        .sample_ticks = PULSE_END_TICKS + PWM_SENSE_DELAY_TICKS,
        .rippleSample_ticks = PULSE_END_TICKS + PWM_SENSE_DELAY_TICKS + NEXT_TRIGGER_TICKS,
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
    case FET_NONE:
        break;
    }
    return edges;
}

TimerEdges_t EDGES_Pulse(Fet_t fet)
{
    return pulse(fet, PULSE_START_TICKS);
}

TimerEdges_t EDGES_Idle(Fet_t fet)
{
    return pulse(fet, EDGE_NONE);
}
