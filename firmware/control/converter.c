#include "converter.h"

bool CONVERTER_Start(Converter_t *converter, float ratio, uint16_t period_ticks, PwmCompare_t *compare)
{
    const Duty_t duty = {ratio, period_ticks};
    /* In parts, because this runs in the interrupt: clearing it as a whole calls memset, which goes byte by byte. */
    converter->sensors = (Sensors_t){0};
    converter->loop = (CurrentLoop_t){0};
    converter->sampled = duty;
    converter->running = duty;
    converter->sinceRefresh_ticks = 0u;
    converter->period_ticks = period_ticks;
    return ratio > 0.0f && MODULATOR_Compute(ratio, 0.0f, period_ticks, true, compare);
}

static bool refreshIsDue(Converter_t *converter, uint16_t period_ticks)
{
    converter->sinceRefresh_ticks += MODULATOR_Interval(period_ticks);
    if (converter->sinceRefresh_ticks < PWM_REFRESH_TICKS) {
        return false;
    }
    converter->sinceRefresh_ticks = 0u;
    return true;
}

bool CONVERTER_Step(Converter_t *converter, const Calibration_t *calibration, const AdcSample_t *sample, const PortLimits_t *limits,
                    PwmCompare_t *compare)
{
    Sensors_t *sensors = &converter->sensors;
    CurrentLoop_t *loop = &converter->loop;
    const uint16_t running_ticks = converter->running.period_ticks;

    if (!SENSORS_Update(sensors, calibration, sample, converter->sampled.ratio, converter->sampled.period_ticks)) {
        return false;
    }
    const float ratio = CURRENT_LOOP_Step(loop, sensors, limits, running_ticks);
    converter->period_ticks = MODULATOR_Period(converter->period_ticks, sensors->voltageIn_V, sensors->voltageOut_V, loop->target_A);
    const Duty_t next = {ratio, MODULATOR_Usable(converter->period_ticks)};
    converter->sampled = converter->running;
    converter->running = next;
    return MODULATOR_Compute(next.ratio, loop->target_A, next.period_ticks, refreshIsDue(converter, next.period_ticks), compare);
}
