#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Finds the input voltage at which a solar panel gives the most power. It only moves the lower limit of V_IN: the current loop
   holds the panel there, and every other limit still counts.

   Small steps up and down follow the maximum, 250 of them per second. With several maxima, when a part of the panel is in the
   shade, they stay at the nearest one. So now and then a sweep looks at the whole curve: it lets the panel go to its open-circuit
   voltage, comes down from there and returns to the best point, all within some 100 ms. */

typedef enum {
    TRACKER_SWEEP,    /* three samples per decision, and sweeps */
    TRACKER_NO_SWEEP, /* three samples: tells its own step from a change of the light */
    TRACKER_CLASSIC,  /* perturb and observe: back when the power fell */
} TrackerMethod_t;

typedef enum { TRACKER_FOLLOWS, TRACKER_RISES, TRACKER_FALLS, TRACKER_RETURNS } TrackerPhase_t;

typedef struct {
    float voltage_V, current_A; /* of the panel */
    float lowest_V, highest_V;  /* allowed */
    bool throttled;             /* another limit decides, for example a full battery: the panel could give more */
    uint32_t time_ms;           /* since the last call, not 0 */
} TrackerInput_t;

typedef struct {
    TrackerMethod_t method;
    TrackerPhase_t phase;
    float target_V;
    float limit_V;  /* on its way to the target */
    float step_V;   /* the last one, with its sign */
    float before_V; /* measured at the last call */
    uint32_t phase_ms, sinceSweep_ms;
    /* One decision */
    float energy_mJ;
    uint32_t measured_ms;
    bool settled;
    float powers_W[2]; /* of the last two decisions, the newest first */
    uint32_t powers;   /* so many of them are valid */
    bool sameWay;      /* the last two steps went in the same direction */
    /* The sweep */
    float best_W, best_V;
    float swept_W; /* the most that the last sweep found */
} Tracker_t;

void TRACKER_Start(Tracker_t *tracker, TrackerMethod_t method, float voltage_V);

/* About once per millisecond. Returns the new lower limit of V_IN. */
float TRACKER_Step(Tracker_t *tracker, const TrackerInput_t *input);
