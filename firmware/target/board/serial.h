#pragma once

/* The virtual COM port on USB. Without a PC, or with one that does not read, everything here still returns at once. */
void SERIAL_Init(void);

/* From the main loop, as often as possible. */
void SERIAL_Poll(void);

/* The next character, or -1. */
int SERIAL_Read(void);

/* The whole text or nothing: half a line would be worse than a missing one. */
void SERIAL_Write(const char *text);
