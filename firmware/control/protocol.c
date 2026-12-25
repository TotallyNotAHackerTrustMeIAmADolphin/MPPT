#include "protocol.h"
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Below this the efficiency is mostly measurement error. */
#define EFFICIENCY_FROM_W 5.0f

/* For a board that has never saved any. Low enough to hurt nothing. */
const Settings_t PROTOCOL_DEFAULTS = {
    .mode = MODE_SUPPLY,
    .voltageOutMax_mV = 24000,
    .voltageInMin_mV = 14000,
    .voltageInMax_mV = 80000,
    .currentOutMax_mA = 2000,
    .currentOutMin_mA = -500,
    .currentInMin_mA = -500,
    .currentInMax_mA = 20000,
};

typedef struct {
    const char *name;
    size_t setting;
    int32_t min, max;
} SettingCommand_t;

static const SettingCommand_t settingCommands[] = {
    {"SET_MODE", offsetof(Settings_t, mode), MODE_SOLAR, MODE_SOLAR_CLASSIC},
    {"SET_V_MAX", offsetof(Settings_t, voltageOutMax_mV), 0, 80000},
    {"SET_V_MIN", offsetof(Settings_t, voltageInMin_mV), 12500, 80000},
    {"SET_VIN_MAX", offsetof(Settings_t, voltageInMax_mV), 12500, 80000},
    {"SET_I_MAX", offsetof(Settings_t, currentOutMax_mA), -20000, 20000},
    {"SET_I_MIN", offsetof(Settings_t, currentOutMin_mA), -20000, 0},
    {"SET_I_IN_MIN", offsetof(Settings_t, currentInMin_mA), -20000, 0},
    {"SET_V_OUT_MIN", offsetof(Settings_t, voltageOutMin_mV), 0, 80000},
    {"SET_I_IN_MAX", offsetof(Settings_t, currentInMax_mA), 0, 20000},
    {"SET_AUTOSTART", offsetof(Settings_t, startsAlone), 0, 1},
};

static const struct {
    const char *name;
    CommandId_t id;
} plainCommands[] = {
    {"GET_LIMITS", COMMAND_GET_LIMITS},
    {"START", COMMAND_START},
    {"STOP", COMMAND_STOP},
    {"RESET_FAULT", COMMAND_RESET_FAULT},
    {"LIMITS_SAVE", COMMAND_LIMITS_SAVE},
    {"CAL_ENTER", COMMAND_CAL_ENTER},
    {"CAL_EXIT", COMMAND_CAL_EXIT},
    {"CAL_MODE_V", COMMAND_CAL_MODE_V},
    {"CAL_MODE_I", COMMAND_CAL_MODE_I},
    {"CAL_SAVE", COMMAND_CAL_SAVE},
    {"COUNTER_RESET", COMMAND_COUNTER_RESET},
};

static const struct {
    const char *name;
    size_t point;
    int32_t max;
} pointCommands[] = {
    {"CAL_V_LOW", POINT_VOLTAGE_LOW, 80000},
    {"CAL_V_HIGH", POINT_VOLTAGE_HIGH, 80000},
    {"CAL_I_LOW", POINT_CURRENT_LOW, 20000},
    {"CAL_I_HIGH", POINT_CURRENT_HIGH, 20000},
};

#define COUNT(array) (sizeof(array) / sizeof((array)[0]))

bool PROTOCOL_Receive(Line_t *line, char character)
{
    if (character == '\n' || character == '\r') {
        return line->length > 0u || line->unreadable;
    }
    if (character < ' ' || character > '~' || line->length >= sizeof line->text - 1u) {
        line->unreadable = true;
        return false;
    }
    line->text[line->length++] = character;
    return false;
}

static bool parseNumber(const char *text, int32_t *number)
{
    char *end;
    errno = 0;
    const long value = strtol(text, &end, 10);
    if (end == text || *end != '\0' || errno != 0 || value < INT32_MIN || value > INT32_MAX) {
        return false;
    }
    *number = (int32_t)value;
    return true;
}

static int32_t clamp(int32_t value, int32_t min, int32_t max)
{
    return value < min ? min : value > max ? max : value;
}

Command_t PROTOCOL_Parse(const char *line)
{
    static const char prefix[] = "CMD:";
    Command_t command = {.id = COMMAND_UNKNOWN, .name = "COMMAND"};

    if (strncmp(line, prefix, sizeof prefix - 1u) != 0) {
        return command;
    }
    line += sizeof prefix - 1u;
    const size_t length = strcspn(line, ":");
    const char *value = line[length] == ':' ? &line[length + 1u] : NULL;
    if (length == 0u || length >= sizeof command.name) {
        return command;
    }
    memcpy(command.name, line, length);
    command.name[length] = '\0';

    for (size_t i = 0; value == NULL && i < COUNT(plainCommands); i++) {
        if (strcmp(command.name, plainCommands[i].name) == 0) {
            command.id = plainCommands[i].id;
        }
    }
    for (size_t i = 0; i < COUNT(settingCommands); i++) {
        const SettingCommand_t *known = &settingCommands[i];
        if (strcmp(command.name, known->name) != 0) {
            continue;
        }
        const bool isNumber = value != NULL && parseNumber(value, &command.value);
        const int32_t possible = clamp(command.value, known->min, known->max);
        /* The nearest limit is what was meant, the nearest choice is not. */
        const bool isChoice = known->setting == offsetof(Settings_t, mode) || known->setting == offsetof(Settings_t, startsAlone);
        const bool valid = isNumber && (!isChoice || possible == command.value);
        command.id = valid ? COMMAND_SET : COMMAND_INVALID;
        command.setting = known->setting;
        command.value = possible;
    }
    for (size_t i = 0; i < COUNT(pointCommands); i++) {
        if (strcmp(command.name, pointCommands[i].name) == 0) {
            const bool isNumber = value != NULL && parseNumber(value, &command.value);
            command.id = isNumber && command.value >= 0 && command.value <= pointCommands[i].max ? COMMAND_CAL_POINT : COMMAND_INVALID;
            command.point = pointCommands[i].point;
        }
    }
    return command;
}

int32_t *PROTOCOL_Setting(Settings_t *settings, const Command_t *command)
{
    return (int32_t *)(void *)((char *)settings + command->setting);
}

#define nC_PER_mAh 3600000000LL
#define uJ_PER_mWh 3600000LL

static int32_t milli(float value)
{
    return (int32_t)(value * 1000.0f + (value < 0.0f ? -0.5f : 0.5f));
}

int PROTOCOL_WriteTelemetry(char *text, size_t size, const Telemetry_t *telemetry)
{
    const Counter_t *counter = telemetry->counter;
    const float powerIn_W = telemetry->voltageIn_V * telemetry->currentIn_A;
    const float powerOut_W = telemetry->voltageOut_V * telemetry->currentOut_A;
    const float efficiency = powerIn_W > EFFICIENCY_FROM_W ? 100.0f * powerOut_W / powerIn_W : 0.0f;

    return snprintf(text, size,
                    "{\"type\":\"telemetry\",\"Vin_mV\":%" PRId32 ",\"Vout_mV\":%" PRId32 ",\"Ain_mA\":%" PRId32
                    ",\"Aout_mA\":%" PRId32 ",\"Win_mW\":%" PRId32 ",\"Wout_mW\":%" PRId32 ",\"duty_x100\":%" PRId32
                    ",\"mppt_step\":%" PRId32 ",\"eff\":%d,\"temp_C\":%d,\"state\":\"%s\",\"fault_reason\":\"%s\""
                    ",\"Qin_mAh\":%" PRId32 ",\"Qout_mAh\":%" PRId32 ",\"Ein_mWh\":%" PRId32 ",\"Eout_mWh\":%" PRId32 "}\n",
                    milli(telemetry->voltageIn_V), milli(telemetry->voltageOut_V), milli(telemetry->currentIn_A),
                    milli(telemetry->currentOut_A), milli(powerIn_W), milli(powerOut_W), (int32_t)(telemetry->ratio * 10000.0f),
                    milli(telemetry->trackerStep_V), (int)efficiency, (int)telemetry->temperature_C, telemetry->state, telemetry->fault,
                    (int32_t)(counter->chargeIn_nC / nC_PER_mAh), (int32_t)(counter->chargeOut_nC / nC_PER_mAh),
                    (int32_t)(counter->energyIn_uJ / uJ_PER_mWh), (int32_t)(counter->energyOut_uJ / uJ_PER_mWh));
}

int PROTOCOL_WriteLimits(char *text, size_t size, const Settings_t *settings)
{
    return snprintf(text, size,
                    "{\"type\":\"limits\",\"mode\":%" PRId32 ",\"Vmax\":%" PRId32 ",\"Vmin\":%" PRId32 ",\"VinMax\":%" PRId32
                    ",\"Imax\":%" PRId32 ",\"Imin\":%" PRId32 ",\"IinMin\":%" PRId32 ",\"Autostart\":%" PRId32
                    ",\"VoutMin\":%" PRId32 ",\"IinMax\":%" PRId32 "}\n",
                    settings->mode, settings->voltageOutMax_mV, settings->voltageInMin_mV, settings->voltageInMax_mV,
                    settings->currentOutMax_mA, settings->currentOutMin_mA, settings->currentInMin_mA,
                    settings->startsAlone, settings->voltageOutMin_mV, settings->currentInMax_mA);
}

int PROTOCOL_WriteRaw(char *text, size_t size, const MeanSample_t *counts)
{
    return snprintf(text, size, "{\"type\":\"cal_raw\",\"Vin_raw\":%d,\"Vout_raw\":%d,\"Ain_raw\":%d,\"Aout_raw\":%d}\n",
                    (int)counts->voltageIn / (int)VOLTAGE_OVERSAMPLING, (int)counts->voltageOut / (int)VOLTAGE_OVERSAMPLING,
                    (int)counts->currentL, (int)counts->currentOut);
}
