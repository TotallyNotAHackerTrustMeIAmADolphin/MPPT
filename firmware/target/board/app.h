#pragma once
#include "current_loop.h"
#include "temperature.h"
#include "trips.h"

typedef enum { APP_OFF, APP_TESTING_FETS, APP_STARTING, APP_RUNNING } AppState_t;

typedef enum {
    APP_STOP_NONE,
    APP_STOP_REQUESTED,
    APP_STOP_REGISTER,    /* see wrongRegister */
    APP_STOP_TRIP_CODES,  /* a DAC does not hold its trip threshold */
    APP_STOP_TRIP_TEST,   /* a trip does not work, or comes although nothing is wrong */
    APP_STOP_LOCK,
    APP_STOP_LIMITS,      /* the limits given to APP_Start go beyond those of the board */
    APP_STOP_VOLTAGE,     /* V_IN or V_OUT outside the limits before the start */
    APP_STOP_TEMPERATURE, /* too hot, or a sensor is broken */
    APP_STOP_SHORTED_FET, /* or the current sensor */
    APP_STOP_OUT_OF_PHASE, /* the timers of the two legs do not run together */
    APP_STOP_TRIP,        /* see trips */
    APP_STOP_CONTROL,     /* the sensors contradict each other, or the current does not follow */
    APP_STOP_NO_SAMPLE,   /* an ADC did not deliver in time */
    APP_STOP_TOO_SLOW,    /* the interrupt took longer than a period */
    APP_STOP_MAIN_LOOP,   /* nobody called APP_Poll for 20 ms */
} AppStop_t;

typedef struct {
    volatile AppState_t state;
    volatile AppStop_t lastStop;
    volatile uint32_t wrongRegister; /* its address */
    volatile uint32_t trips;         /* HRTIM_ISR_FLTx: 1 = V_OUT, 3 = reverse, 4 = forward current, 6 = V_IN */
    PortLimits_t limits; /* currentMax_A falls when it gets hot, currentOutMax_A may change while it runs */
    Temperatures_t temperatures;
} App_t;

extern App_t app;

/* What a PC may ask for, see hardware/docs. */
#define CURRENT_MAX_A 20.0f

typedef struct {
    float voltageIn_V, voltageOut_V;
    float currentL_A, currentOut_A;
    float ratio; /* V_OUT / V_IN that the FETs are set to, 0 = not running */
    uint16_t period_ticks;
    Limit_t limit; /* in control while it runs */
} AppReading_t;

/* After CubeMX's set-up. Measures from here on, all FETs stay off. */
void APP_Init(void);

/* Checks everything and switches on. Takes about 11 ms, the test of the FETs then runs in the interrupt.
   Returns false when a check fails, app.lastStop says which. A trip never restarts by itself.
   Only from the main loop, like APP_Stop. */
bool APP_Start(const PortLimits_t *limits);
void APP_Stop(void);

/* Returns false for a calibration that makes no sense, and unless the converter is off. It moves the trips as well, from the
   next start on. */
bool APP_SetCalibration(const Calibration_t *wanted);

/* ADC counts for the calibration, averaged over the last calls of APP_Poll. */
MeanSample_t APP_MeanSample(void);

/* Moves the lower limit of V_IN while the converter runs, but never below the one given to APP_Start. */
void APP_HoldInput(float voltage_V);

/* Forgets why it stopped. Does not start anything. */
void APP_ClearFault(void);

/* The mean of the measurements since the last call, or that one again when there is no new one. Also while it is off.
   ratio and limit are the last ones. */
AppReading_t APP_Read(void);

/* From the main loop, at least every 20 ms: temperatures, and the registers while the converter runs. */
void APP_Poll(void);
