#pragma once
#include "protocol.h"
#include <stdbool.h>

/* The settings in flash. They survive a supply that fails at any moment: the last saved ones stay until the new ones are
   written and checked. */

typedef enum {
    STORAGE_EMPTY,  /* never saved */
    STORAGE_LOADED,
    STORAGE_BROKEN, /* something was saved, but it is not readable any more */
} StorageResult_t;

/* Changes the settings only with STORAGE_LOADED. */
StorageResult_t STORAGE_Load(Settings_t *settings);

/* Takes about 50 ms. Only while the outputs are off. */
bool STORAGE_Save(const Settings_t *settings);

/* For the NMI. Returns true if reading the settings has caused it: then the program can go on. */
bool STORAGE_CausedNmi(void);
