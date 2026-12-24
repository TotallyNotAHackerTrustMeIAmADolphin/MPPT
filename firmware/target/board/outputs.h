#pragma once
#include "edges.h"

/* The four gate signals: HRTIM timer A drives leg A, timer E leg B. */

/* For the period after the running one. Returns false when the running period ended meanwhile: then the values may come
   one period late, switch off. */
bool OUTPUTS_Write(const TimerEdges_t *edges);

void OUTPUTS_EnableAll(void);
void OUTPUTS_EnableOnly(Fet_t fet);
/* A trip switches them off without the CPU. */
bool OUTPUTS_AllEnabled(void);
bool OUTPUTS_AllDisabled(void);

void OUTPUTS_Disable(void);
/* For crashes: also takes the pins away from the HRTIM. Needs a reset to come back. */
void OUTPUTS_Kill(void);
