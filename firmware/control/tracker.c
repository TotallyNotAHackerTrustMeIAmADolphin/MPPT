#include "tracker.h"
#include <math.h>

/* The V_IN limit settles in less than 1 ms. Ten decisions per second, as in many papers, lose up to a third of the power on the
   ramps of EN 50530. */
#define DECISION_ms 4u
#define STEP_PART 0.01f /* of the voltage */
#define STEP_MIN_V 0.2f
/* For every volt that the limit rises the current loop takes 10.8 A away, at once. More than 6 A looks to its checks like a
   sensor that does not answer. So the limit climbs in steps of 5.4 A, one per call. */
#define RISE_V 0.5f
/* And so far below V_IN it does not limit the current. */
#define ROOM_V 2.0f

/* A sweep costs as much as 20 ms without power. In moving shade the steps find the way by themselves most of the time, but a panel
   that stands still can stay at a wrong maximum for ever. */
#define SWEEP_EVERY_ms 10000u
/* Halved or doubled power is a sign of another curve. */
#define SWEEP_CHANGE 0.5f
#define SWEEP_PAUSE_ms 1000u
#define FALL_V 1.0f /* per call */
/* So far behind the limit the panel is at its open-circuit voltage. A twentieth of the sun is enough to follow. */
#define RISE_ENDS_V 1.0f
#define RISE_MAX_ms 200u
#define RETURN_MAX_ms 200u
#define RETURNED_V 0.5f
#define BANK_mF 1.72f
/* The board takes 20 A at most: below best_W / 20 A no voltage can be better. A little more for the measuring error. */
#define CURRENT_MAX_A 22.0f

static void enter(Tracker_t *tracker, TrackerPhase_t phase)
{
    tracker->phase = phase;
    tracker->phase_ms = 0u;
    tracker->energy_mJ = 0.0f;
    tracker->measured_ms = 0u;
    tracker->settled = false;
    tracker->powers = 0u;
    tracker->sameWay = false;
}

void TRACKER_Start(Tracker_t *tracker, TrackerMethod_t method, float voltage_V)
{
    *tracker = (Tracker_t){
        .method = method,
        .target_V = voltage_V - ROOM_V,
        .limit_V = voltage_V - ROOM_V,
        .before_V = voltage_V,
        .step_V = -STEP_MIN_V,
        .sinceSweep_ms = SWEEP_EVERY_ms,
    };
}

/* The first step goes down, away from the open-circuit voltage. */
static bool wrongWay(const Tracker_t *tracker, float power_W)
{
    if (tracker->powers == 0u) {
        return false;
    }
    const float change_W = power_W - tracker->powers_W[0];
    if (tracker->method == TRACKER_CLASSIC || tracker->powers < 2u || tracker->sameWay) {
        return change_W < 0.0f;
    }
    /* One step there and one back: a steady change of the light is the same in both and drops out. */
    return change_W < tracker->powers_W[0] - tracker->powers_W[1];
}

static bool sweepIsDue(const Tracker_t *tracker, float power_W)
{
    const bool changed = power_W < SWEEP_CHANGE * tracker->swept_W || SWEEP_CHANGE * power_W > tracker->swept_W;
    return tracker->method == TRACKER_SWEEP &&
           (tracker->sinceSweep_ms >= SWEEP_EVERY_ms || (changed && tracker->sinceSweep_ms >= SWEEP_PAUSE_ms));
}

static void follow(Tracker_t *tracker, const TrackerInput_t *input)
{
    if (input->throttled) {
        enter(tracker, TRACKER_FOLLOWS); /* the power says nothing about the panel now */
        return;
    }
    if (!tracker->settled) {
        tracker->settled = true;
        return;
    }
    tracker->energy_mJ += input->voltage_V * input->current_A * (float)input->time_ms;
    tracker->measured_ms += input->time_ms;
    if (tracker->measured_ms < DECISION_ms - 1u) {
        return;
    }
    const float power_W = tracker->energy_mJ / (float)tracker->measured_ms;
    tracker->energy_mJ = 0.0f;
    tracker->measured_ms = 0u;
    tracker->settled = false;

    if (sweepIsDue(tracker, power_W)) {
        enter(tracker, TRACKER_RISES);
        tracker->sinceSweep_ms = 0u;
        tracker->target_V = input->highest_V;
        return;
    }
    const bool turns = wrongWay(tracker, power_W);
    const float size_V = fminf(fmaxf(STEP_MIN_V, STEP_PART * input->voltage_V), RISE_V);
    tracker->sameWay = !turns;
    tracker->step_V = (tracker->step_V > 0.0f) != turns ? size_V : -size_V;
    tracker->powers_W[1] = tracker->powers_W[0];
    tracker->powers_W[0] = power_W;
    tracker->powers = tracker->powers < 2u ? tracker->powers + 1u : 2u;
    /* When the light goes, the panel cannot hold the target any more. Then the step starts from where the panel is. */
    tracker->target_V = fminf(tracker->target_V, input->voltage_V + size_V) + tracker->step_V;
}

static void fall(Tracker_t *tracker, const TrackerInput_t *input, float change_V)
{
    if (input->throttled) {
        tracker->target_V = input->voltage_V - ROOM_V; /* more power than anybody takes: no need to know the rest */
        enter(tracker, TRACKER_FOLLOWS);
        return;
    }
    if (tracker->phase_ms > input->time_ms) {
        /* The converter takes the current of the panel and what the bank gives. */
        const float voltage_V = input->voltage_V - change_V / 2.0f;
        const float power_W = voltage_V * (input->current_A + BANK_mF * change_V / (float)input->time_ms);
        if (power_W > tracker->best_W) {
            tracker->best_W = power_W;
            tracker->best_V = voltage_V;
        }
    }
    tracker->target_V -= FALL_V;
    if (tracker->target_V <= input->lowest_V || input->voltage_V * CURRENT_MAX_A < tracker->best_W) {
        tracker->target_V = tracker->best_V;
        tracker->swept_W = tracker->best_W;
        enter(tracker, TRACKER_RETURNS);
    }
}

float TRACKER_Step(Tracker_t *tracker, const TrackerInput_t *input)
{
    const float change_V = input->voltage_V - tracker->before_V;
    tracker->before_V = input->voltage_V;
    tracker->phase_ms += input->time_ms;
    tracker->sinceSweep_ms += input->time_ms;

    switch (tracker->phase) {
    case TRACKER_FOLLOWS:
        follow(tracker, input);
        break;
    case TRACKER_RISES:
        if (tracker->limit_V > input->voltage_V + RISE_ENDS_V || tracker->phase_ms >= RISE_MAX_ms) {
            enter(tracker, TRACKER_FALLS);
            tracker->target_V = input->voltage_V;
            tracker->best_V = input->voltage_V;
            tracker->best_W = 0.0f;
        }
        break;
    case TRACKER_FALLS:
        fall(tracker, input, change_V);
        break;
    case TRACKER_RETURNS:
        if (input->voltage_V > tracker->target_V - RETURNED_V || tracker->phase_ms >= RETURN_MAX_ms) {
            enter(tracker, TRACKER_FOLLOWS);
        }
        break;
    }
    tracker->target_V = fmaxf(input->lowest_V, fminf(tracker->target_V, input->highest_V));
    tracker->limit_V = fmaxf(input->lowest_V, fminf(tracker->target_V, tracker->limit_V + RISE_V));
    return tracker->limit_V;
}
