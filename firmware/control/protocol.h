#pragma once
#include "calibration.h"
#include "counter.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* The text side of docs/PROTOCOL.md: one message per line, in both directions. */

typedef struct {
    char text[64];
    uint8_t length;
    bool unreadable;
} Line_t;

/* Collects one character. Returns true when a line is complete: read it, then set the whole Line_t to zero.
   A line that is too long or holds anything but printable ASCII is unreadable as a whole. Half a number must not become a limit. */
bool PROTOCOL_Receive(Line_t *line, char character);

typedef enum { MODE_SOLAR, MODE_BIDIRECTIONAL, MODE_SUPPLY, MODE_SOLAR_NO_SWEEP, MODE_SOLAR_CLASSIC } Mode_t;

typedef struct {
    int32_t mode; /* Mode_t */
    int32_t voltageOutMax_mV;
    int32_t voltageInMin_mV, voltageInMax_mV;
    int32_t currentOutMax_mA; /* below 0: the power has to flow back */
    int32_t currentOutMin_mA, currentInMin_mA; /* reverse, negative */
    int32_t startsAlone; /* 1 = once after the supply came up */
    int32_t voltageOutMin_mV;
    int32_t currentInMax_mA;
} Settings_t;

extern const Settings_t PROTOCOL_DEFAULTS;

typedef enum {
    COMMAND_UNKNOWN,
    COMMAND_SET, /* setting, value */
    COMMAND_INVALID, /* no whole number behind it, a choice that does not exist, or a calibration point that the board cannot measure */
    COMMAND_GET_LIMITS,
    COMMAND_START,
    COMMAND_STOP,
    COMMAND_RESET_FAULT,
    COMMAND_LIMITS_SAVE,
    COMMAND_CAL_ENTER,
    COMMAND_CAL_EXIT,
    COMMAND_CAL_MODE_V,
    COMMAND_CAL_MODE_I,
    COMMAND_CAL_POINT, /* point, value */
    COMMAND_CAL_SAVE,
    COMMAND_COUNTER_RESET,
} CommandId_t;

typedef struct {
    CommandId_t id;
    char name[32]; /* for the answer */
    size_t setting; /* offset in Settings_t */
    size_t point;   /* POINT_... in calibration.h */
    int32_t value;  /* inside what the board can do */
} Command_t;

Command_t PROTOCOL_Parse(const char *line);

int32_t *PROTOCOL_Setting(Settings_t *settings, const Command_t *command);

typedef struct {
    float voltageIn_V, voltageOut_V;
    float currentIn_A, currentOut_A;
    float ratio; /* V_OUT / V_IN that the FETs are set to, 0 = off */
    float temperature_C;
    float trackerStep_V;
    const char *state;
    const char *fault;
    const Counter_t *counter;
} Telemetry_t;

/* Each writes one line with its end and return its length. */
int PROTOCOL_WriteTelemetry(char *text, size_t size, const Telemetry_t *telemetry);
int PROTOCOL_WriteLimits(char *text, size_t size, const Settings_t *settings);
int PROTOCOL_WriteRaw(char *text, size_t size, const MeanSample_t *counts);
