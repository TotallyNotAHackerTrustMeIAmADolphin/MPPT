#include "temperature.h"
#include <math.h>

#define FULL_SCALE_COUNTS 4096.0f
#define KELVIN 273.15f

/* NCP18XH103F03RB: 10 k at 25 C like the resistor above it, so the resistance cancels out. */
#define NTC_BETA_K 3380.0f
#define NTC_NOMINAL_K (KELVIN + 25.0f)

#define VREF_V 3.32f
#define CALIBRATION_VREF_V 3.0f

#define FILTER (1.0f / 16.0f)

/* shortcut: guessed until the FETs are measured. The NTC sits about 5 mm beside its FET and is much cooler. */
#define FET_REDUCE_C 80.0f
#define FET_OFF_C 100.0f
/* 85 C is the design limit of the board. */
#define MCU_REDUCE_C 75.0f
#define MCU_OFF_C 85.0f
/* An open NTC reads about -100 C. A shorted one reads far too hot. */
#define SENSOR_MIN_C (-40.0f)

static float ntc_C(uint16_t counts)
{
    const float relativeResistance = (float)counts / (FULL_SCALE_COUNTS - (float)counts);
    return 1.0f / (1.0f / NTC_NOMINAL_K + logf(relativeResistance) / NTC_BETA_K) - KELVIN;
}

static float mcu_C(uint16_t counts, const McuCalibration_t *calibration)
{
    const float calibratedCounts = (float)counts * (VREF_V / CALIBRATION_VREF_V);
    const float at30C = calibration->at30C, at130C = calibration->at130C;
    return 30.0f + 100.0f * (calibratedCounts - at30C) / (at130C - at30C);
}

void TEMPERATURE_Update(Temperatures_t *temperatures, const TemperatureSample_t *sample, const McuCalibration_t *calibration)
{
    const float weight = temperatures->started ? FILTER : 1.0f;
    temperatures->fetA_C += weight * (ntc_C(sample->fetA) - temperatures->fetA_C);
    temperatures->fetB_C += weight * (ntc_C(sample->fetB) - temperatures->fetB_C);
    temperatures->mcu_C += weight * (mcu_C(sample->mcu, calibration) - temperatures->mcu_C);
    temperatures->started = true;
}

/* Written so that NaN gives 0. */
static float share(float temperature_C, float reduce_C, float off_C)
{
    if (!(temperature_C > SENSOR_MIN_C && temperature_C < off_C)) {
        return 0.0f;
    }
    return fminf(1.0f, (off_C - temperature_C) / (off_C - reduce_C));
}

float TEMPERATURE_CurrentShare(const Temperatures_t *temperatures)
{
    if (!temperatures->started) {
        return 0.0f;
    }
    const float legA = share(temperatures->fetA_C, FET_REDUCE_C, FET_OFF_C);
    const float legB = share(temperatures->fetB_C, FET_REDUCE_C, FET_OFF_C);
    return fminf(fminf(legA, legB), share(temperatures->mcu_C, MCU_REDUCE_C, MCU_OFF_C));
}
