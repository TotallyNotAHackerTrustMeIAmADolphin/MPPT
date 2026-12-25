#pragma once

void COMMS_Init(void);

/* From the main loop: carries out commands and sends the telemetry, docs/PROTOCOL.md. */
void COMMS_Poll(void);
