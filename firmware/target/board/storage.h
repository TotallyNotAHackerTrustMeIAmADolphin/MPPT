#pragma once
#include "protocol.h"
#include <stdbool.h>

typedef struct {
    Settings_t settings;
    Calibration_t calibration;
} Stored_t;

/* Settings and calibration in flash. They survive a supply that fails at any moment: the last saved ones stay until the new ones are
   written and checked. */

typedef enum {
    STORAGE_EMPTY,  /* never saved */
    STORAGE_LOADED,
    STORAGE_BROKEN, /* something was saved, but it is not readable any more */
} StorageResult_t;

/* Changes stored only with STORAGE_LOADED. */
StorageResult_t STORAGE_Load(Stored_t *stored);

/* Takes about 50 ms, writes nothing when nothing has changed. Only while the outputs are off. */
bool STORAGE_Save(const Stored_t *stored);

/* For the NMI. Returns true if STORAGE_Load or STORAGE_Save has caused it: then the program can go on. */
bool STORAGE_CausedNmi(void);
