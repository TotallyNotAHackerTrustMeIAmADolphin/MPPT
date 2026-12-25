#include "comms.h"
#include "app.h"
#include "protocol.h"
#include "serial.h"
#include "st.h"
#include "storage.h"
#include "tracker.h"
#include <stdio.h>
#include <string.h>

#define TELEMETRY_ms 100u
/* A plug that is just going in bounces, and a supply that the start pulls down again must not do so many times a second. */
#define INPUT_STEADY_ms 1000u
/* shortcut: guessed until the losses are measured. A panel that gives less than the converter needs drains the battery. */
#define USEFUL_W 2.0f
/* The mean of so long a time: every step of the tracker takes some watts out of the bank for a moment, even in the dark. */
#define DARK_ms 10000u
#define SLEEP_ms 60000u
#define V_PER_mV 0.001f
#define A_PER_mA 0.001f
/* Near 1 both legs switch and the two currents are not exactly the same. */
#define STEPS_DOWN_BELOW 0.9f

static Settings_t requested;
static Stored_t stored;
/* The defaults may be too high for the battery that the lost ones were for. */
static bool settingsLost;

/* It will start without a command as soon as there is an input voltage. */
static bool startIsDue;
static uint32_t waitingSince_ms, wait_ms = INPUT_STEADY_ms;
/* A solar mode has switched off because it was dark, and goes on when the light comes back. */
static bool asleep;

static Tracker_t tracker;

static enum { NOT_CALIBRATING, CALIBRATING_VOLTAGE, CALIBRATING_CURRENT } calibrating;
static CalibrationPoint_t points[POINT_COUNT];

static Counter_t counter;

static char text[400];

static const char *const stopNames[] = {
    [APP_STOP_NONE] = "NONE",
    [APP_STOP_REQUESTED] = "NONE",
    [APP_STOP_REGISTER] = "REGISTER",
    [APP_STOP_TRIP_CODES] = "TRIP_THRESHOLD",
    [APP_STOP_TRIP_TEST] = "TRIP_TEST",
    [APP_STOP_LOCK] = "LOCK",
    [APP_STOP_LIMITS] = "LIMITS",
    [APP_STOP_VOLTAGE] = "VOLTAGE",
    [APP_STOP_TEMPERATURE] = "OVERTEMPERATURE",
    [APP_STOP_SHORTED_FET] = "SHORTED_FET",
    [APP_STOP_OUT_OF_PHASE] = "OUT_OF_PHASE",
    [APP_STOP_TRIP] = "TRIP",
    [APP_STOP_CONTROL] = "SENSOR",
    [APP_STOP_NO_SAMPLE] = "NO_SAMPLE",
    [APP_STOP_TOO_SLOW] = "TOO_SLOW",
    [APP_STOP_MAIN_LOOP] = "MAIN_LOOP",
};

static const char *const limitNames[] = {
    [LIMIT_CURRENT_OUT_MAX] = "CC",
    [LIMIT_CURRENT_IN_MAX] = "CC_IN",
    [LIMIT_VOLTAGE_OUT_MAX] = "CV",
    [LIMIT_VOLTAGE_IN_MIN] = "BROWNOUT",
    [LIMIT_CURRENT_OUT_MIN] = "REV_I_OUT",
    [LIMIT_CURRENT_IN_MIN] = "REV_I_IN",
    [LIMIT_VOLTAGE_OUT_MIN] = "REV_BROWNOUT",
    [LIMIT_VOLTAGE_IN_MAX] = "REV_V",
};

static const char *faultName(void)
{
    if (app.lastStop == APP_STOP_TRIP) {
        /* The voltages first: a voltage that runs away takes the current with it. */
        return (app.trips & HRTIM_ISR_FLT1) != 0u   ? "OUTPUT_OVERVOLTAGE"
               : (app.trips & HRTIM_ISR_FLT6) != 0u ? "INPUT_OVERVOLTAGE"
               : (app.trips & HRTIM_ISR_FLT4) != 0u ? "OUTPUT_OVERCURRENT"
               : (app.trips & HRTIM_ISR_FLT3) != 0u ? "BACKFLOW"
                                                    : "TRIP";
    }
    return stopNames[app.lastStop];
}

static bool isSolar(void)
{
    return requested.mode == MODE_SOLAR || requested.mode == MODE_SOLAR_NO_SWEEP || requested.mode == MODE_SOLAR_CLASSIC;
}

static const char *stateName(const AppReading_t *reading)
{
    switch (app.state) {
    case APP_RUNNING:
        break;
    case APP_OFF:
        if (startIsDue) {
            return "WAITING";
        }
        return app.lastStop == APP_STOP_NONE || app.lastStop == APP_STOP_REQUESTED ? "IDLE" : "FAULT";
    default:
        return "STARTING";
    }
    if (isSolar() && reading->limit == LIMIT_VOLTAGE_IN_MIN) {
        return tracker.phase == TRACKER_FOLLOWS ? "MPPT" : "SWEEPING";
    }
    return limitNames[reading->limit];
}

static PortCurrents_t portCurrents(const AppReading_t *reading)
{
    return COUNTER_PortCurrents(reading->currentL_A - counter.zero_A, reading->ratio, reading->period_ticks);
}

static void waitForInput(uint32_t time_ms)
{
    startIsDue = true;
    waitingSince_ms = HAL_GetTick();
    wait_ms = time_ms;
}

static void track(const AppReading_t *reading, float currentIn_A, uint32_t elapsed_ms)
{
    static bool tracking;
    static uint32_t looked_ms;
    static float energy_mJ;

    if (app.state != APP_RUNNING || !isSolar()) {
        tracking = false;
        return;
    }
    if (!tracking) {
        tracking = true;
        looked_ms = 0u;
        energy_mJ = 0.0f;
        TRACKER_Start(&tracker, requested.mode == MODE_SOLAR            ? TRACKER_SWEEP
                                : requested.mode == MODE_SOLAR_NO_SWEEP ? TRACKER_NO_SWEEP
                                                                        : TRACKER_CLASSIC, reading->voltageIn_V);
    }
    const TrackerInput_t input = {
        .voltage_V = reading->voltageIn_V,
        .current_A = currentIn_A,
        .lowest_V = (float)requested.voltageInMin_mV * V_PER_mV,
        .highest_V = (float)requested.voltageInMax_mV * V_PER_mV,
        .throttled = reading->limit != LIMIT_VOLTAGE_IN_MIN,
        .time_ms = elapsed_ms,
    };
    APP_HoldInput(TRACKER_Step(&tracker, &input));

    looked_ms += elapsed_ms;
    energy_mJ += input.voltage_V * input.current_A * (float)elapsed_ms;
    if (looked_ms < DARK_ms && !input.throttled) {
        return;
    }
    asleep = !input.throttled && energy_mJ < USEFUL_W * (float)looked_ms;
    looked_ms = 0u;
    energy_mJ = 0.0f;
    if (asleep) {
        APP_Stop();
        waitForInput(SLEEP_ms);
    }
}

static void count(void)
{
    static uint32_t countedAt_ms;
    const uint32_t now_ms = HAL_GetTick();
    const uint32_t elapsed_ms = now_ms - countedAt_ms;
    if (elapsed_ms == 0u) {
        return;
    }
    countedAt_ms = now_ms;

    const AppReading_t reading = APP_Read();
    const PortCurrents_t currents = portCurrents(&reading);
    if (app.state == APP_OFF) {
        COUNTER_Rest(&counter, reading.currentL_A, elapsed_ms);
    } else {
        COUNTER_Add(&counter, currents, reading.voltageIn_V, reading.voltageOut_V, elapsed_ms);
    }
    track(&reading, currents.in_A, elapsed_ms);
}

static void sendTelemetry(void)
{
    const AppReading_t reading = APP_Read();
    const Telemetry_t telemetry = {
        .voltageIn_V = reading.voltageIn_V,
        .voltageOut_V = reading.voltageOut_V,
        .currentIn_A = portCurrents(&reading).in_A,
        .currentOut_A = reading.currentOut_A,
        .ratio = reading.ratio,
        .temperature_C = app.temperatures.mcu_C,
        .trackerStep_V = app.state == APP_RUNNING && isSolar() ? tracker.step_V : 0.0f,
        .state = stateName(&reading),
        .fault = faultName(),
        .counter = &counter,
    };
    PROTOCOL_WriteTelemetry(text, sizeof text, &telemetry);
    SERIAL_Write(text);
    if (calibrating != NOT_CALIBRATING) {
        const MeanSample_t mean = APP_MeanSample();
        PROTOCOL_WriteRaw(text, sizeof text, &mean);
        SERIAL_Write(text);
    }
}

/* Returns NULL when the start test has begun. Its result comes with the telemetry. */
static const char *start(void)
{
    if (app.state != APP_OFF) {
        return "RUNNING";
    }
    if (settingsLost) {
        return "SETTINGS_LOST";
    }
    if (calibrating == CALIBRATING_VOLTAGE) {
        return "CALIBRATING"; /* a wire connects input and output */
    }
    const bool mayFlowBack = requested.mode == MODE_BIDIRECTIONAL;
    const PortLimits_t limits = {
        .voltageInMin_V = (float)requested.voltageInMin_mV * V_PER_mV,
        .voltageInMax_V = (float)requested.voltageInMax_mV * V_PER_mV,
        .voltageOutMin_V = (float)requested.voltageOutMin_mV * V_PER_mV,
        .voltageOutMax_V = (float)requested.voltageOutMax_mV * V_PER_mV,
        .currentMax_A = CURRENT_MAX_A,
        .currentOutMin_A = mayFlowBack ? (float)requested.currentOutMin_mA * A_PER_mA : 0.0f,
        .currentOutMax_A = (float)requested.currentOutMax_mA * A_PER_mA,
        .currentInMin_A = mayFlowBack ? (float)requested.currentInMin_mA * A_PER_mA : 0.0f,
        .currentInMax_A = (float)requested.currentInMax_mA * A_PER_mA,
    };
    return APP_Start(&limits) ? NULL : faultName();
}

/* These return NULL when it is done, otherwise the reason why not. */

static const char *store(const Stored_t *next)
{
    if (!STORAGE_Save(next)) {
        return "FAILED";
    }
    stored = *next;
    settingsLost = false;
    return NULL;
}

static const char *saveLimits(void)
{
    APP_Stop();
    const Stored_t next = {requested, stored.calibration};
    return store(&next);
}

static const char *saveCalibration(void)
{
    if (calibrating == NOT_CALIBRATING) {
        return "NOT_CALIBRATING";
    }
    APP_Stop();
    if (settingsLost) {
        return "SETTINGS_LOST"; /* else the defaults would be stored as if somebody had chosen them */
    }
    Stored_t next = stored;
    if (!CALIBRATION_Compute(&next.calibration, points)) {
        return "INCOMPLETE";
    }
    if (!APP_SetCalibration(&next.calibration)) {
        return "IMPLAUSIBLE";
    }
    const char *refused = store(&next);
    if (refused != NULL) {
        APP_SetCalibration(&stored.calibration);
    }
    return refused;
}

static const char *calibrate(const Command_t *command)
{
    if (command->id == COMMAND_CAL_ENTER) {
        memset(points, 0, sizeof points);
    } else if (calibrating == NOT_CALIBRATING) {
        return "NOT_CALIBRATING";
    }
    /* Only the currents need a running converter. */
    if (command->id == COMMAND_CAL_MODE_I) {
        calibrating = CALIBRATING_CURRENT;
        return NULL;
    }
    APP_Stop();
    calibrating = command->id == COMMAND_CAL_EXIT ? NOT_CALIBRATING : CALIBRATING_VOLTAGE;
    return NULL;
}

/* Is the current what the two sensors see? Without a switching bridge none flows. When it steps up, the output gets less than
   the inductor. */
static const char *currentsDiffer(const AppReading_t *reading, int32_t actual_mA)
{
    if (app.state == APP_OFF) {
        return actual_mA == 0 ? NULL : "NOT_RUNNING";
    }
    return reading->ratio > 0.0f && reading->ratio < STEPS_DOWN_BELOW ? NULL : "NOT_STEPPING_DOWN";
}

static bool isVoltage(const Command_t *command)
{
    return command->point == POINT_VOLTAGE_LOW || command->point == POINT_VOLTAGE_HIGH;
}

static const char *takePoint(const Command_t *command)
{
    const AppReading_t reading = APP_Read();

    if (calibrating != (isVoltage(command) ? CALIBRATING_VOLTAGE : CALIBRATING_CURRENT)) {
        return "NOT_CALIBRATING";
    }
    const char *refused = isVoltage(command) ? NULL : currentsDiffer(&reading, command->value);
    if (refused == NULL) {
        points[command->point] = (CalibrationPoint_t){APP_MeanSample(), (float)command->value * 0.001f, true};
    }
    return refused;
}

static void answer(const char *kind, const char *name, const char *result)
{
    snprintf(text, sizeof text, "%s:%s_%s\n", kind, name, result);
    SERIAL_Write(text);
}

/* The trips are set at the start and the start test has checked them. So a voltage limit cannot change while it runs. */
static void set(const Command_t *command)
{
    int32_t *setting = PROTOCOL_Setting(&requested, command);
    if (app.state != APP_OFF && setting != &requested.currentOutMax_mA) {
        answer("NACK", command->name, "RUNNING");
        return;
    }
    if (app.state != APP_OFF && (float)command->value * A_PER_mA < app.limits.currentOutMin_A) {
        answer("NACK", command->name, "BELOW_MINIMUM");
        return;
    }
    *setting = command->value;
    app.limits.currentOutMax_A = (float)requested.currentOutMax_mA * A_PER_mA;
    snprintf(text, sizeof text, "ACK:%s_OK:%ld\n", command->name, (long)command->value);
    SERIAL_Write(text);
}

static void answerPoint(const Command_t *command)
{
    const MeanSample_t *counts = &points[command->point].counts;
    const float first = isVoltage(command) ? counts->voltageIn / (float)VOLTAGE_OVERSAMPLING : counts->currentL;
    const float second = isVoltage(command) ? counts->voltageOut / (float)VOLTAGE_OVERSAMPLING : counts->currentOut;
    snprintf(text, sizeof text, "ACK:%s_OK:%d,%d\n", command->name, (int)first, (int)second);
    SERIAL_Write(text);
}

static void execute(const char *line)
{
    const Command_t command = PROTOCOL_Parse(line);
    const char *refused = NULL;

    if (command.id != COMMAND_GET_LIMITS) {
        startIsDue = false; /* somebody is working on the board */
        asleep = false;
    }
    switch (command.id) {
    case COMMAND_SET:
        set(&command);
        return;
    case COMMAND_GET_LIMITS:
        PROTOCOL_WriteLimits(text, sizeof text, &requested);
        SERIAL_Write(text);
        return;
    case COMMAND_START:
        refused = start();
        break;
    case COMMAND_STOP:
        APP_Stop();
        break;
    case COMMAND_RESET_FAULT:
        APP_ClearFault();
        break;
    case COMMAND_COUNTER_RESET:
        COUNTER_Reset(&counter);
        break;
    case COMMAND_LIMITS_SAVE:
        refused = saveLimits();
        break;
    case COMMAND_CAL_ENTER:
    case COMMAND_CAL_EXIT:
    case COMMAND_CAL_MODE_V:
    case COMMAND_CAL_MODE_I:
        refused = calibrate(&command);
        break;
    case COMMAND_CAL_POINT:
        refused = takePoint(&command);
        if (refused == NULL) {
            answerPoint(&command);
            return;
        }
        break;
    case COMMAND_CAL_SAVE:
        refused = saveCalibration();
        break;
    case COMMAND_INVALID:
        refused = "INVALID";
        break;
    default:
        refused = "UNKNOWN";
        break;
    }
    answer(refused == NULL ? "ACK" : "NACK", command.name, refused == NULL ? "OK" : refused);
}

void COMMS_Init(void)
{
    stored = (Stored_t){PROTOCOL_DEFAULTS, CALIBRATION_NOMINAL};
    settingsLost = STORAGE_Load(&stored) == STORAGE_BROKEN || !APP_SetCalibration(&stored.calibration);
    requested = stored.settings;
    /* Not after a reset by the watchdog or a debugger: a fault that causes one would start again and again. */
    startIsDue = requested.startsAlone != 0 && __HAL_RCC_GET_FLAG(RCC_FLAG_BORRST);
    __HAL_RCC_CLEAR_RESET_FLAGS();
    SERIAL_Init();
}

static void startWhenInputIsSteady(void)
{
    const int32_t voltageIn_mV = (int32_t)(APP_Read().voltageIn_V * 1000.0f);

    if (voltageIn_mV <= requested.voltageInMin_mV || voltageIn_mV >= requested.voltageInMax_mV) {
        waitingSince_ms = HAL_GetTick();
    } else if (HAL_GetTick() - waitingSince_ms >= wait_ms) {
        startIsDue = false;
        const char *refused = start();
        answer(refused == NULL ? "ACK" : "NACK", "START", refused == NULL ? "OK" : refused);
    }
}

void COMMS_Poll(void)
{
    static Line_t line;
    static uint32_t sentAt_ms;

    count();
    SERIAL_Poll();
    for (int character = SERIAL_Read(); character >= 0; character = SERIAL_Read()) {
        if (!PROTOCOL_Receive(&line, (char)character)) {
            continue;
        }
        if (line.unreadable) {
            answer("NACK", "LINE", "UNREADABLE");
        } else {
            execute(line.text);
        }
        line = (Line_t){0};
        break; /* one command per round, the main loop has other things to do */
    }
    if (startIsDue) {
        startWhenInputIsSteady();
    } else if (asleep && app.state == APP_OFF && app.lastStop == APP_STOP_VOLTAGE) {
        waitForInput(SLEEP_ms); /* the test of the FETs was already too much for the panel at dawn */
    }
    if (HAL_GetTick() - sentAt_ms >= TELEMETRY_ms) {
        sentAt_ms = HAL_GetTick();
        sendTelemetry();
    }
}
