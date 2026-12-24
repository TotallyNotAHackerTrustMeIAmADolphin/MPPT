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
} TimerEdges_t;

TimerEdges_t EDGES_Run(const PwmCompare_t *compare);

/* For the start test, where at most the output of this one FET is on. Idle keeps the FET off from the end of the pulse
   window on, so it takes one idle period before the output may be switched on. FET_NONE: both references low. */
TimerEdges_t EDGES_Pulse(Fet_t fet);
TimerEdges_t EDGES_Idle(Fet_t fet);
