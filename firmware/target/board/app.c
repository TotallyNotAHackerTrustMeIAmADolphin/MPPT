#include "app.h"
#include "comparators.h"
#include "converter.h"
#include "outputs.h"
#include "registers.h"
#include "st.h"
#include <math.h>

#define mV_PER_V 1000.0f

/* A slot of the start test in periods of 5 us: the pulse comes in the third one, after one idle period that brings the
   references to rest. The slot then goes on for longer than START_TEST_SLOT_us, so that the current can die. */
enum { SLOT_DECIDE, SLOT_PULSE_IS_NEXT, SLOT_PULSE, SLOT_AFTER_PULSE, SLOT_PERIODS = 7 };

/* 32 kHz / 4 / 8 = 1 ms */
#define WATCHDOG_RELOAD 7u

/* About 0.5 us. The second current sample can end just after the period. */
#define ADC_PATIENCE 20u

App_t app;

static TripCodes_t codes;
static Converter_t converter;
static StartTest_t startTest;
static struct {
    uint32_t phase;
    Fet_t fet;
    float pulse_A;
} slot;

static void stop(AppStop_t reason)
{
    OUTPUTS_Disable();
    app.trips = COMPARATORS_Trips();
    app.lastStop = reason;
    app.state = APP_OFF;
}

static bool readSample(AdcSample_t *sample)
{
    for (uint32_t i = 0; i < ADC_PATIENCE && (ADC1->ISR & ADC_ISR_EOC) == 0u; i++) {
    }
    const bool complete = (ADC1->ISR & ADC_ISR_EOC) != 0u && (ADC1->ISR & ADC_ISR_JEOS) != 0u &&
                          (ADC2->ISR & ADC_ISR_JEOS) != 0u && (ADC3->ISR & ADC_ISR_JEOS) != 0u;
    *sample = (AdcSample_t){
        .currentL = (uint16_t)ADC1->JDR1,
        .currentOut = (uint16_t)ADC1->JDR2,
        .currentLRipple = (uint16_t)ADC1->DR,
        .voltageOut = (uint16_t)ADC2->JDR1,
        .voltageIn = (uint16_t)ADC3->JDR1,
    };
    ADC1->ISR = ADC_ISR_EOC | ADC_ISR_JEOC | ADC_ISR_JEOS;
    ADC2->ISR = ADC_ISR_JEOC | ADC_ISR_JEOS;
    ADC3->ISR = ADC_ISR_JEOC | ADC_ISR_JEOS;
    return complete;
}

static void writeOrStop(const TimerEdges_t *edges)
{
    if (!OUTPUTS_Write(edges)) {
        stop(APP_STOP_TOO_SLOW);
    }
}

static void startConverter(const Sensors_t *measured)
{
    /* An empty output reads 0 V, but a ratio of 0 is refused. */
    const float voltageOut_V = fmaxf(measured->voltageOut_V, 0.1f);
    PwmCompare_t compare;
    if (!CONVERTER_Start(&converter, voltageOut_V / measured->voltageIn_V, PWM_PERIOD_MIN_TICKS, &compare)) {
        stop(APP_STOP_VOLTAGE);
        return;
    }
    const TimerEdges_t edges = EDGES_Run(&compare);
    app.state = APP_STARTING;
    writeOrStop(&edges);
}

static void testFets(const Sensors_t *measured)
{
    TimerEdges_t edges = EDGES_Idle(slot.fet);

    if (slot.phase == SLOT_DECIDE) {
        const StartTestResult_t result = START_TEST_Step(&startTest, slot.pulse_A, measured->currentL_A, measured->voltageIn_V,
                                                         measured->voltageOut_V, &slot.fet);
        if (result == START_TEST_FAILED) {
            stop(APP_STOP_SHORTED_FET);
            return;
        }
        if (result == START_TEST_PASSED) {
            startConverter(measured);
            return;
        }
        edges = EDGES_Idle(slot.fet);
    } else if (slot.phase == SLOT_PULSE_IS_NEXT) {
        edges = EDGES_Pulse(slot.fet);
    } else if (slot.phase == SLOT_PULSE) {
        OUTPUTS_EnableOnly(slot.fet);
    } else if (slot.phase == SLOT_AFTER_PULSE) {
        OUTPUTS_Disable();
        slot.pulse_A = measured->currentL_A;
    }
    slot.phase = (slot.phase + 1u) % SLOT_PERIODS;
    writeOrStop(&edges);
}

static void control(const AdcSample_t *sample)
{
    PwmCompare_t compare;
    if (!CONVERTER_Step(&converter, sample, &app.limits, app.request_A, &compare)) {
        stop(APP_STOP_CONTROL);
        return;
    }
    const TimerEdges_t edges = EDGES_Run(&compare);
    writeOrStop(&edges);
}

/* What the ADCs see while the converter is off. */
static Sensors_t measure(const AdcSample_t *sample)
{
    Sensors_t sensors = {0};
    SENSORS_Update(&sensors, sample, 0.0f, PWM_PERIOD_MIN_TICKS);
    return sensors;
}

/* At the start of every period, when all samples of the last one are there. What it calculates starts with the next period. */
void HRTIM1_TIMA_IRQHandler(void)
{
    HRTIM1_TIMA->TIMxICR = HRTIM_TIMICR_REPC;
    IWDG->KR = IWDG_KEY_RELOAD;

    AdcSample_t sample;
    const bool complete = readSample(&sample);
    if (app.state == APP_OFF) {
        return;
    }
    if (!complete) {
        stop(APP_STOP_NO_SAMPLE);
    } else if (COMPARATORS_Trips() != 0u || (app.state == APP_RUNNING && !OUTPUTS_AllEnabled())) {
        stop(APP_STOP_TRIP);
    } else if (app.state == APP_TESTING_FETS) {
        const Sensors_t measured = measure(&sample);
        testFets(&measured);
    } else if (app.state == APP_STARTING) {
        OUTPUTS_EnableAll();
        app.state = APP_RUNNING;
    } else {
        control(&sample);
    }
}

static void startWatchdog(void)
{
    IWDG->KR = IWDG_KEY_ENABLE;
    IWDG->KR = IWDG_KEY_WRITE_ACCESS_ENABLE;
    IWDG->PR = 0u; /* / 4 */
    IWDG->RLR = WATCHDOG_RELOAD;
}

static void startAdc(ADC_HandleTypeDef *adc)
{
    if (HAL_ADCEx_Calibration_Start(adc, ADC_SINGLE_ENDED) != HAL_OK || HAL_ADCEx_InjectedStart(adc) != HAL_OK) {
        Error_Handler();
    }
}

void APP_Init(void)
{
    /* A stop in the debugger switches the outputs off and holds the watchdog. */
    DBGMCU->APB2FZ |= DBGMCU_APB2FZ_DBG_HRTIM1_STOP;
    DBGMCU->APB1FZR1 |= DBGMCU_APB1FZR1_DBG_IWDG_STOP;

    codes = TRIPS_Compute(80000u, 80000u);
    COMPARATORS_Init(&codes);

    startAdc(&hadc1);
    startAdc(&hadc2);
    startAdc(&hadc3);
    if (HAL_ADC_Start(&hadc1) != HAL_OK) {
        Error_Handler();
    }

    __HAL_HRTIM_TIMER_ENABLE_IT(&hhrtim1, HRTIM_TIMERINDEX_TIMER_A, HRTIM_TIM_IT_REP);
    HAL_HRTIM_WaveformCountStart(&hhrtim1, HRTIM_TIMERID_TIMER_A | HRTIM_TIMERID_TIMER_E);
    startWatchdog();
}

static bool refuse(AppStop_t reason)
{
    stop(reason);
    return false;
}

/* The settings that must be right before and while the FETs switch. */
static AppStop_t settingsFault(void)
{
    app.wrongRegister = REGISTERS_FirstWrong();
    if (app.wrongRegister != 0u) {
        return APP_STOP_REGISTER;
    }
    return COMPARATORS_HasCodes(&codes) ? APP_STOP_NONE : APP_STOP_TRIP_CODES;
}

bool APP_Start(const PortLimits_t *limits, float request_A)
{
    if (app.state != APP_OFF) {
        return false;
    }
    codes = TRIPS_Compute((uint32_t)(limits->voltageInMax_V * mV_PER_V),
                          (uint32_t)(limits->voltageOutMax_V * mV_PER_V));

    const TimerEdges_t referencesLow = EDGES_Idle(FET_NONE);
    OUTPUTS_Write(&referencesLow);
    HAL_Delay(1);

    if (!COMPARATORS_Test(&codes)) {
        return refuse(APP_STOP_TRIP_TEST);
    }
    const AppStop_t fault = settingsFault();
    if (fault != APP_STOP_NONE) {
        return refuse(fault);
    }
    if (!COMPARATORS_Lock()) {
        return refuse(APP_STOP_LOCK);
    }

    app.limits = *limits;
    app.request_A = request_A;
    app.lastStop = APP_STOP_NONE;
    app.trips = 0u;
    startTest = (StartTest_t){0};
    slot.phase = SLOT_DECIDE + 1u;
    slot.fet = FET_NONE;
    slot.pulse_A = 0.0f;
    app.state = APP_TESTING_FETS; /* last: from here on the interrupt takes over */
    return true;
}

void APP_Stop(void)
{
    __disable_irq();
    if (app.state != APP_OFF) {
        stop(APP_STOP_REQUESTED);
    }
    __enable_irq();
}

void APP_Poll(void)
{
    if (app.state == APP_OFF) {
        return;
    }
    const AppStop_t fault = settingsFault();
    if (fault != APP_STOP_NONE) {
        __disable_irq();
        stop(fault);
        __enable_irq();
    }
}
