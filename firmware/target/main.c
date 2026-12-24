/* Not a controller yet: measures on a Nucleo how many cycles one step of the control code takes. No pin is driven.
   Read cyclesMax with the debugger. Budget: 850 cycles = one period at 200 kHz. */
#include "current_loop.h"
#include "modulator.h"
#include "sensors.h"
/* ST's headers do not pass our warnings. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#pragma GCC diagnostic ignored "-Wsign-conversion"
#include "stm32g4xx_hal.h"
#pragma GCC diagnostic pop

#if !defined(__ARM_FP) || defined(__SOFTFP__)
#error "Built without the floating point unit, the control loop would be far too slow. See fpu.py."
#endif

volatile uint32_t cyclesMax;
volatile PwmCompare_t lastCompare; /* keeps the compiler from dropping the work */
volatile bool lastValid;

void SysTick_Handler(void)
{
    HAL_IncTick();
}

int main(void)
{
    HAL_Init();
    /* The cycle count hardly depends on the clock, except for flash wait states: set those as for 170 MHz. */
    __HAL_FLASH_SET_LATENCY(FLASH_LATENCY_4);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

    static Sensors_t sensors;
    static CurrentLoop_t loop;
    const PortLimits_t limits = {12.5f, 82.0f, 12.5f, 57.0f, 20.0f};
    uint16_t period_ticks = PWM_PERIOD_MIN_TICKS;
    float ratio = 0.6f;
    for (uint32_t period = 0;; period++) {
        /* 80 V to 48 V, inductor current moving between 0 and 10 A */
        const uint16_t current = (uint16_t)(2048u - (period % 512u));
        const volatile AdcSample_t raw = {current, (uint16_t)(current + 90u), current, 2266u * VOLTAGE_OVERSAMPLING, 1360u * VOLTAGE_OVERSAMPLING};

        __disable_irq();
        const uint32_t start = DWT->CYCCNT;
        const AdcSample_t sample = {raw.currentL, raw.currentLRipple, raw.currentOut, raw.voltageIn, raw.voltageOut};
        PwmCompare_t compare = {0};
        bool valid = SENSORS_Update(&sensors, &sample, ratio, period_ticks);
        ratio = CURRENT_LOOP_Step(&loop, &sensors, &limits, 10.0f, period_ticks);
        period_ticks = MODULATOR_Period(period_ticks, sensors.voltageIn_V, sensors.voltageOut_V, loop.target_A);
        valid = MODULATOR_Compute(ratio, period_ticks, period, &compare) && valid;
        const uint32_t cycles = DWT->CYCCNT - start;
        __enable_irq();

        lastCompare = compare;
        lastValid = valid;
        if (cycles > cyclesMax) {
            cyclesMax = cycles;
        }
    }
}
