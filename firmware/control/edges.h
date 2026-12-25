#pragma once
#include "modulator.h"
#include "start_test.h"

/* Beyond every period: this edge does not happen. The highest value that an HRTIM compare register takes. */
#define EDGE_NONE 0xFFDFu

/* When each leg's reference signal rises and falls, as compare values of the HRTIM. No edge comes from the period event:
   an edge at the period would beat it (RM0440 28.3.7) and leave the leg at the wrong level all period. */
typedef struct {
    uint16_t period_ticks;
    uint16_t riseA_ticks, fallA_ticks;
    uint16_t riseB_ticks, fallB_ticks;
    uint16_t sample_ticks, rippleSample_ticks;
    uint16_t repetition; /* so many more periods with these values, and then the next interrupt */
} TimerEdges_t;

TimerEdges_t EDGES_Run(const PwmCompare_t *compare);

/* For the start test. The pulse begins with the period. An output takes over the running signal at once when it is switched on
   (RM0440 28.3.13), and the interrupt needs some time to get there: so switch it on in an idle period, never during the pulse.
   Idle brings the legs into the state in which this FET is off, by the end of the first idle period. FET_NONE and
   FET_BOTH_LOW: both references low, so with all outputs on both low sides conduct. */
TimerEdges_t EDGES_Pulse(const StartPulse_t *pulse);
TimerEdges_t EDGES_Idle(Fet_t fet);
