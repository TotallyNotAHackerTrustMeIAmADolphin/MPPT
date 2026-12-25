#pragma once
#include "edges.h"

/* The four gate signals: HRTIM timer A drives leg A, timer E leg B. */

/* Starts both timers together, with all edges out of the way. */
void OUTPUTS_StartTimers(void);
/* Leg B must begin its period together with leg A. Call it early in the period. */
bool OUTPUTS_InPhase(void);

/* For the period after the running one. Returns false when the running period ended meanwhile: then the values may come
   one period late, switch off. */
bool OUTPUTS_Write(const TimerEdges_t *edges);

/* Only in a period without edges, see EDGES_Idle. */
void OUTPUTS_Enable(Fet_t fet);
void OUTPUTS_EnableAll(void);
/* A trip switches them off without the CPU. */
bool OUTPUTS_AllEnabled(void);
bool OUTPUTS_AllDisabled(void);

void OUTPUTS_Disable(void);
/* For crashes: also takes the pins away from the HRTIM. Needs a reset to come back. */
void OUTPUTS_Kill(void);
