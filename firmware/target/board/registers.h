#pragma once
#include <stdint.h>

/* Compares every setting that keeps the FETs safe with what it should be, written down here a second time and independent
   of CubeMX. Returns the address of the first wrong register, 0 = all right. */
uint32_t REGISTERS_FirstWrong(void);
