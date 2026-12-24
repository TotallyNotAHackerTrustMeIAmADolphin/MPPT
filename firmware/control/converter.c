#include "converter.h"

bool CONVERTER_Start(Converter_t *converter, float ratio, uint16_t period_ticks, PwmCompare_t *compare)
{
    const Duty_t duty = {ratio, period_ticks};
    *converter = (Converter_t){.sampled = duty, .running = duty};
    return ratio > 0.0f && MODULATOR_Compute(ratio, period_ticks, converter->periodIndex, compare);
}

bool CONVERTER_Step(Converter_t *converter, const AdcSample_t *sample, const PortLimits_t *limits, float request_A,
                    PwmCompare_t *compare)
{
    Sensors_t *sensors = &converter->sensors;
    CurrentLoop_t *loop = &converter->loop;
    const uint16_t running_ticks = converter->running.period_ticks;

    if (!SENSORS_Update(sensors, sample, converter->sampled.ratio, converter->sampled.period_ticks)) {
        return false;
    }
    const Duty_t next = {
        .ratio = CURRENT_LOOP_Step(loop, sensors, limits, request_A, running_ticks),
        .period_ticks = MODULATOR_Period(running_ticks, sensors->voltageIn_V, sensors->voltageOut_V, loop->target_A),
    };
    converter->sampled = converter->running;
    converter->running = next;
    converter->periodIndex++;
    return MODULATOR_Compute(next.ratio, next.period_ticks, converter->periodIndex, compare);
}
