#include "comms.h"
#include "app.h"
#include "protocol.h"
#include "serial.h"
#include "st.h"
#include "storage.h"
#include <math.h>
#include <stdio.h>

#define TELEMETRY_ms 100u
/* A port voltage reduces the current only when it is this close to its limit, see current_loop.c. */
#define LIMIT_ACTS_V 2.0f
#define V_PER_mV 0.001f
#define A_PER_mA 0.001f

static Settings_t requested;
/* The defaults may be too high for the battery that the lost ones were for. */
static bool settingsLost;
static char text[320];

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

static const char *stateName(const AppReading_t *reading)
{
    switch (app.state) {
    case APP_RUNNING:
        break;
    case APP_OFF:
        return app.lastStop == APP_STOP_NONE || app.lastStop == APP_STOP_REQUESTED ? "IDLE" : "FAULT";
    default:
        return "STARTING";
    }
    const float roomOut_V = app.limits.voltageOutMax_V - reading->voltageOut_V;
    const float roomIn_V = reading->voltageIn_V - app.limits.voltageInMin_V;
    /* A current below the request is not always a voltage limit: it may still be rising. */
    if (reading->target_A >= app.request_A || fminf(roomOut_V, roomIn_V) > LIMIT_ACTS_V) {
        return "CC";
    }
    return roomOut_V < roomIn_V ? "CV" : "BROWNOUT";
}

static void sendTelemetry(void)
{
    const AppReading_t reading = APP_Read();
    const Telemetry_t telemetry = {
        .voltageIn_V = reading.voltageIn_V,
        .voltageOut_V = reading.voltageOut_V,
        .currentL_A = reading.currentL_A,
        .currentOut_A = reading.currentOut_A,
        .ratio = reading.ratio,
        .temperature_C = app.temperatures.mcu_C,
        .state = stateName(&reading),
        .fault = faultName(),
    };
    PROTOCOL_WriteTelemetry(text, sizeof text, &telemetry);
    SERIAL_Write(text);
}

/* The inductor current is never below the current of either port. So with the output limit as inductor current neither port
   gets more. shortcut: in boost the output gets less than it may, V_IN / V_OUT of it. Convert when that matters. */
static float request_A(void)
{
    return (float)requested.currentOutMax_mA * A_PER_mA;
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
    if (requested.mode != MODE_SUPPLY) {
        return "MODE_NOT_BUILT";
    }
    const PortLimits_t limits = {
        .voltageInMin_V = (float)requested.voltageInMin_mV * V_PER_mV,
        .voltageInMax_V = (float)requested.voltageInMax_mV * V_PER_mV,
        .voltageOutMin_V = 0.0f,
        .voltageOutMax_V = (float)requested.voltageOutMax_mV * V_PER_mV,
        .currentMax_A = CURRENT_MAX_A,
    };
    return APP_Start(&limits, request_A()) ? NULL : faultName();
}

/* Returns NULL when they are saved. */
static const char *save(void)
{
    APP_Stop();
    if (!STORAGE_Save(&requested)) {
        return "FAILED";
    }
    settingsLost = false;
    return NULL;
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
    *setting = command->value;
    app.request_A = request_A();
    snprintf(text, sizeof text, "ACK:%s_OK:%ld\n", command->name, (long)command->value);
    SERIAL_Write(text);
}

static void execute(const char *line)
{
    const Command_t command = PROTOCOL_Parse(line);
    const char *refused = NULL;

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
    case COMMAND_LIMITS_SAVE:
        refused = save();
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
    requested = PROTOCOL_DEFAULTS;
    settingsLost = STORAGE_Load(&requested) == STORAGE_BROKEN;
    SERIAL_Init();
}

void COMMS_Poll(void)
{
    static Line_t line;
    static uint32_t sentAt_ms;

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
    if (HAL_GetTick() - sentAt_ms >= TELEMETRY_ms) {
        sentAt_ms = HAL_GetTick();
        sendTelemetry();
    }
}
