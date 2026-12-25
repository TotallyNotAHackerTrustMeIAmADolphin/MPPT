#include "app.h"
#include "comparators.h"
#include "converter.h"
#include "outputs.h"
#include "registers.h"
#include "st.h"
#include <math.h>
#include <string.h>

#define mV_PER_V 1000.0f

/* A slot of the start test, one interrupt per step. What one step writes happens in the next one: the legs come to rest, the
   output goes on while they rest, then comes the pulse. The next steps let the current of a healthy bridge die, START_TEST_REST_us, but no
   longer: after 35 us the one that shows a short is gone as well. Deciding takes longer than one period, so the last step and
   the decision have two. */
enum { SLOT_DECIDE, SLOT_COME_TO_REST, SLOT_ENABLE, SLOT_PULSE, SLOT_AFTER_PULSE, SLOT_LAST = 6, SLOT_STEPS };

/* The same way into operation: both low sides conduct for the rest of the time in which the outputs go on. Calculating the
   first values takes longer than one period, so here every step has two. */
enum { START_COME_TO_REST, START_ENABLE, START_FIRST_PERIOD };

/* Below this the test of the FETs misses some shorts. An output that was lower at the start is tested again when it gets here. */
#define TEST_NEEDS_V 10.0f

/* The design limits of the board. */
#define VOLTAGE_IN_MIN_V 12.5f
#define VOLTAGE_MAX_V 80.0f

/* In operation an interrupt comes every 8.8 to 12 us, and every 5 us before. */

/* A temperature sample every 0.3 to 0.8 ms: an ADC that pauses for more than 1 ms may get the next value wrong (ES0430 2.7.9). */
#define TEMPERATURE_INTERRUPTS 64u
#define TEMPERATURE_PATIENCE_ms 20u

/* 20 to 48 ms. Without the main loop nobody checks the registers and the temperatures. */
#define MAIN_LOOP_PATIENCE 4000u

/* 32 kHz / 4 / 8 = 1 ms */
#define WATCHDOG_RELOAD 7u

/* About 1 ms in the main loop, several while the converter runs. */
#define MEAN_SAMPLES 64u

/* About 0.5 us. The second current sample can end just after the period. */
#define ADC_PATIENCE 20u

App_t app;

static Calibration_t calibration;
static TripCodes_t codes;
static Converter_t converter;
static StartTest_t startTest;
static AdcSample_t lastSample;
typedef struct {
    uint32_t currentL, currentOut, voltageIn, voltageOut, count;
} Sums_t;
static Sums_t calibrationSums, readingSums;
static MeanSample_t mean;
static uint32_t phase; /* within a slot of the test, or of the way into operation */
static StartPulse_t pulse;
static float pulse_A;
static bool testAgain; /* the FETs, as soon as the output has enough voltage */
static volatile uint32_t interruptsWithoutMainLoop;
static uint32_t interruptsWithoutTemperature;
static float currentMax_A; /* as asked for, without the temperature */
static float voltageInMin_V; /* as asked for, without APP_HoldInput */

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

/* Call it at the start of a period. The ADCs of the two NTCs then still measure the port voltages, and the conversion started
   here follows directly. Later it could meet the next voltage measurement and turn that into 0 (ES0430 2.7.10). */
static void measureTemperatures(void)
{
    if (++interruptsWithoutTemperature < TEMPERATURE_INTERRUPTS) {
        return;
    }
    interruptsWithoutTemperature = 0u;
    LL_ADC_REG_StartConversion(ADC2);
    LL_ADC_REG_StartConversion(ADC3);
    LL_ADC_REG_StartConversion(ADC5);
}

static void writeOrStop(const TimerEdges_t *edges)
{
    if (!OUTPUTS_Write(edges)) {
        stop(APP_STOP_TOO_SLOW);
    }
}

static void beginFetTest(void)
{
    startTest = (StartTest_t){0};
    pulse = (StartPulse_t){FET_NONE, 0.0f};
    pulse_A = 0.0f;
    phase = SLOT_COME_TO_REST; /* a first slot without a pulse */
}

typedef struct {
    float currentL_A, currentOut_A, voltageIn_V, voltageOut_V;
} Measured_t;

static Measured_t convert(const MeanSample_t *counts)
{
    return (Measured_t){
        .currentL_A = CALIBRATION_Value(&calibration.currentL, counts->currentL),
        .currentOut_A = CALIBRATION_Value(&calibration.currentOut, counts->currentOut),
        .voltageIn_V = CALIBRATION_Value(&calibration.voltageIn, counts->voltageIn),
        .voltageOut_V = CALIBRATION_Value(&calibration.voltageOut, counts->voltageOut),
    };
}

static bool voltagesFit(const Measured_t *measured)
{
    return measured->voltageIn_V >= app.limits.voltageInMin_V && measured->voltageIn_V <= app.limits.voltageInMax_V &&
           measured->voltageOut_V <= app.limits.voltageOutMax_V;
}

static void testFets(const Measured_t *measured)
{
    TimerEdges_t edges = EDGES_Idle(pulse.fet);

    if (phase == SLOT_DECIDE) {
        if (!voltagesFit(measured)) {
            stop(APP_STOP_VOLTAGE);
            return;
        }
        const StartTestResult_t result = START_TEST_Step(&startTest, pulse_A, measured->currentL_A, measured->voltageIn_V,
                                                         measured->voltageOut_V, &pulse);
        if (result == START_TEST_FAILED) {
            stop(APP_STOP_SHORTED_FET);
            return;
        }
        edges = EDGES_Idle(pulse.fet);
        if (result == START_TEST_PASSED) {
            testAgain = testAgain && measured->voltageOut_V < TEST_NEEDS_V;
            app.state = APP_STARTING;
            phase = START_COME_TO_REST;
            edges.repetition = 1u;
            writeOrStop(&edges);
            return;
        }
    } else if (phase == SLOT_ENABLE) {
        OUTPUTS_Enable(pulse.fet);
        edges = EDGES_Pulse(&pulse);
    } else if (phase == SLOT_AFTER_PULSE) {
        pulse_A = measured->currentL_A;
        if (pulse.fet != FET_BOTH_LOW) {
            OUTPUTS_Disable();
        }
    } else if (phase == SLOT_LAST) {
        OUTPUTS_Disable(); /* the bootstraps had about 20 us */
    }
    if (phase > SLOT_AFTER_PULSE) {
        edges.repetition = 1u;
    }
    phase = (phase + 1u) % SLOT_STEPS;
    writeOrStop(&edges);
}

static void startConverter(const Measured_t *measured)
{
    if (phase == START_FIRST_PERIOD) {
        app.state = APP_RUNNING;
        return;
    }
    TimerEdges_t edges = EDGES_Idle(FET_BOTH_LOW);
    edges.repetition = 1u;
    if (phase == START_ENABLE) {
        /* An empty output reads 0 V, but a ratio of 0 is refused. */
        const float voltageOut_V = fmaxf(measured->voltageOut_V, 0.1f);
        PwmCompare_t compare;
        if (!CONVERTER_Start(&converter, voltageOut_V / measured->voltageIn_V, PWM_PERIOD_MIN_TICKS, &compare)) {
            stop(APP_STOP_VOLTAGE);
            return;
        }
        OUTPUTS_EnableAll();
        edges = EDGES_Run(&compare);
    }
    phase++;
    writeOrStop(&edges);
}

static void control(const AdcSample_t *sample)
{
    PwmCompare_t compare;
    if (!CONVERTER_Step(&converter, &calibration, sample, &app.limits, &compare)) {
        stop(APP_STOP_CONTROL);
        return;
    }
    if (testAgain && converter.sensors.voltageOut_V > TEST_NEEDS_V) {
        testAgain = false;
        app.limits.voltageInMin_V = voltageInMin_V; /* the test needs it again */
        OUTPUTS_Disable();
        beginFetTest();
        app.state = APP_TESTING_FETS;
        return;
    }
    const TimerEdges_t edges = EDGES_Run(&compare);
    writeOrStop(&edges);
}

/* At the start of a period, when all samples of the last one are there. What it calculates starts with the next interrupt, one
   or two periods later (TimerEdges_t.repetition). */
void HRTIM1_TIMA_IRQHandler(void)
{
    HRTIM1_TIMA->TIMxICR = HRTIM_TIMICR_REPC;
    IWDG->KR = IWDG_KEY_RELOAD;

    AdcSample_t sample;
    const bool complete = readSample(&sample);
    measureTemperatures();
    lastSample = sample;
    if (app.state == APP_OFF) {
        return;
    }
    interruptsWithoutMainLoop++;
    if (!OUTPUTS_InPhase()) {
        stop(APP_STOP_OUT_OF_PHASE);
    } else if (!complete) {
        stop(APP_STOP_NO_SAMPLE);
    } else if (interruptsWithoutMainLoop > MAIN_LOOP_PATIENCE) {
        stop(APP_STOP_MAIN_LOOP);
    } else if (COMPARATORS_Trips() != 0u || (app.state == APP_RUNNING && !OUTPUTS_AllEnabled())) {
        stop(APP_STOP_TRIP);
    } else if (app.state == APP_RUNNING) {
        control(&sample);
    } else {
        const MeanSample_t counts = {sample.currentL, sample.currentOut, sample.voltageIn, sample.voltageOut};
        const Measured_t measured = convert(&counts);
        (app.state == APP_TESTING_FETS ? testFets : startConverter)(&measured);
    }
}

static void startWatchdog(void)
{
    IWDG->KR = IWDG_KEY_ENABLE;
    IWDG->KR = IWDG_KEY_WRITE_ACCESS_ENABLE;
    IWDG->PR = 0u; /* / 4 */
    IWDG->RLR = WATCHDOG_RELOAD;
}

static void startAdc(ADC_HandleTypeDef *adc, HAL_StatusTypeDef (*start)(ADC_HandleTypeDef *))
{
    if (HAL_ADCEx_Calibration_Start(adc, ADC_SINGLE_ENDED) != HAL_OK || start(adc) != HAL_OK) {
        Error_Handler();
    }
}

void APP_Init(void)
{
    /* A stop in the debugger switches the outputs off and holds the watchdog. */
    DBGMCU->APB2FZ |= DBGMCU_APB2FZ_DBG_HRTIM1_STOP;
    DBGMCU->APB1FZR1 |= DBGMCU_APB1FZR1_DBG_IWDG_STOP;

    calibration = CALIBRATION_NOMINAL;
    codes = TRIPS_Compute(&calibration, 80000u, 80000u);
    COMPARATORS_Init(&codes);

    startAdc(&hadc1, HAL_ADCEx_InjectedStart);
    startAdc(&hadc2, HAL_ADCEx_InjectedStart);
    startAdc(&hadc3, HAL_ADCEx_InjectedStart);
    startAdc(&hadc5, HAL_ADC_Start);
    if (HAL_ADC_Start(&hadc1) != HAL_OK) {
        Error_Handler();
    }

    __HAL_HRTIM_TIMER_ENABLE_IT(&hhrtim1, HRTIM_TIMERINDEX_TIMER_A, HRTIM_TIM_IT_REP);
    startWatchdog(); /* before the interrupt: feeding it in between would lock its registers again */
    OUTPUTS_StartTimers();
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

/* Returns the share of the maximum current that the temperatures allow, 0 = none. */
static float temperatureShare(void)
{
    static uint32_t sampledAt_ms;
    const McuCalibration_t factory = {*TEMPSENSOR_CAL1_ADDR, *TEMPSENSOR_CAL2_ADDR};

    if ((ADC2->ISR & ADC3->ISR & ADC5->ISR & ADC_ISR_EOC) != 0u) {
        const TemperatureSample_t sample = {
            .fetA = (uint16_t)ADC3->DR,
            .fetB = (uint16_t)ADC2->DR,
            .mcu = (uint16_t)ADC5->DR,
        };
        TEMPERATURE_Update(&app.temperatures, &sample, &factory);
        sampledAt_ms = HAL_GetTick();
    }
    return HAL_GetTick() - sampledAt_ms < TEMPERATURE_PATIENCE_ms ? TEMPERATURE_CurrentShare(&app.temperatures) : 0.0f;
}

/* Written so that NaN is refused. */
static bool allowed(const PortLimits_t *limits)
{
    return limits->voltageInMin_V >= VOLTAGE_IN_MIN_V && limits->voltageInMin_V < limits->voltageInMax_V &&
           limits->voltageInMax_V <= VOLTAGE_MAX_V && limits->voltageOutMin_V >= 0.0f &&
           limits->voltageOutMin_V < limits->voltageOutMax_V && limits->voltageOutMax_V <= VOLTAGE_MAX_V &&
           limits->currentMax_A > 0.0f && limits->currentMax_A <= CURRENT_MAX_A &&
           limits->currentOutMin_A >= -CURRENT_MAX_A && limits->currentOutMin_A <= 0.0f &&
           limits->currentOutMin_A <= limits->currentOutMax_A && limits->currentOutMax_A <= CURRENT_MAX_A &&
           limits->currentInMin_A >= -CURRENT_MAX_A && limits->currentInMin_A <= 0.0f && limits->currentInMax_A >= 0.0f &&
           limits->currentInMax_A <= CURRENT_MAX_A;
}

bool APP_Start(const PortLimits_t *limits)
{
    if (app.state != APP_OFF) {
        return false;
    }
    if (!allowed(limits)) {
        return refuse(APP_STOP_LIMITS);
    }
    const float share = temperatureShare();
    if (share <= 0.0f) {
        return refuse(APP_STOP_TEMPERATURE);
    }
    codes = TRIPS_Compute(&calibration, (uint32_t)(limits->voltageInMax_V * mV_PER_V),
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
    currentMax_A = limits->currentMax_A;
    voltageInMin_V = limits->voltageInMin_V;
    app.limits.currentMax_A = currentMax_A * share;
    app.lastStop = APP_STOP_NONE;
    app.trips = 0u;
    beginFetTest();
    testAgain = true;
    interruptsWithoutMainLoop = 0u;
    __DMB();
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

bool APP_SetCalibration(const Calibration_t *wanted)
{
    if (app.state != APP_OFF || !CALIBRATION_IsPlausible(wanted)) {
        return false;
    }
    calibration = *wanted;
    return true;
}

MeanSample_t APP_MeanSample(void)
{
    return mean;
}

void APP_HoldInput(float voltage_V)
{
    __disable_irq();
    if (app.state == APP_RUNNING) {
        app.limits.voltageInMin_V = fmaxf(voltage_V, voltageInMin_V);
    }
    __enable_irq();
}

void APP_ClearFault(void)
{
    if (app.state == APP_OFF) {
        app.lastStop = APP_STOP_NONE;
    }
}

static void add(Sums_t *sums, const AdcSample_t *sample)
{
    sums->currentL += sample->currentL;
    sums->currentOut += sample->currentOut;
    sums->voltageIn += sample->voltageIn;
    sums->voltageOut += sample->voltageOut;
    sums->count++;
}

static MeanSample_t takeMean(Sums_t *sums)
{
    const float share = 1.0f / (float)sums->count;
    const MeanSample_t result = {
        .currentL = (float)sums->currentL * share,
        .currentOut = (float)sums->currentOut * share,
        .voltageIn = (float)sums->voltageIn * share,
        .voltageOut = (float)sums->voltageOut * share,
    };
    *sums = (Sums_t){0};
    return result;
}

/* Here and not in the interrupt, which has no time left for it. The main loop sees a part of the samples, about 8 per ms. */
static void collectSample(void)
{
    __disable_irq();
    const AdcSample_t sample = lastSample;
    __enable_irq();

    add(&readingSums, &sample);
    add(&calibrationSums, &sample);
    if (calibrationSums.count >= MEAN_SAMPLES) {
        mean = takeMean(&calibrationSums);
    }
}

AppReading_t APP_Read(void)
{
    static MeanSample_t counts;
    if (readingSums.count > 0u) {
        counts = takeMean(&readingSums);
    }
    const Measured_t measured = convert(&counts);
    __disable_irq();
    const bool running = app.state == APP_RUNNING;
    const Duty_t duty = converter.running;
    const Limit_t limit = converter.loop.limit;
    __enable_irq();

    return (AppReading_t){
        .voltageIn_V = measured.voltageIn_V,
        .voltageOut_V = measured.voltageOut_V,
        .currentL_A = measured.currentL_A,
        .currentOut_A = measured.currentOut_A,
        .ratio = running ? duty.ratio : 0.0f,
        .period_ticks = duty.period_ticks,
        .limit = limit,
    };
}

void APP_Poll(void)
{
    interruptsWithoutMainLoop = 0u;
    collectSample();
    const float share = temperatureShare();
    if (app.state == APP_OFF) {
        return;
    }
    const AppStop_t fault = share > 0.0f ? settingsFault() : APP_STOP_TEMPERATURE;
    __disable_irq();
    app.limits.currentMax_A = currentMax_A * share;
    if (fault != APP_STOP_NONE && app.state != APP_OFF) {
        stop(fault);
    }
    __enable_irq();
}
