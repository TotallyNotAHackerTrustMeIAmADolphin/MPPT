#include "registers.h"
#include "st.h"

typedef struct {
    const volatile uint32_t *reg;
    uint32_t mask, expected;
} Setting_t;

#define ALL 0xFFFFFFFFu

/* Fault inputs: on, source = comparator (SRC = 01), no filter. Active high, only forward current (4) is active low. */
#define FAULTS_1_TO_4                                                                                                             \
    (HRTIM_FLTINR1_FLT1E | HRTIM_FLTINR1_FLT1P | HRTIM_FLTINR1_FLT1SRC_0 | HRTIM_FLTINR1_FLT3E | HRTIM_FLTINR1_FLT3P |               \
     HRTIM_FLTINR1_FLT3SRC_0 | HRTIM_FLTINR1_FLT4E | HRTIM_FLTINR1_FLT4SRC_0)
#define FAULT_6 (HRTIM_FLTINR2_FLT6E | HRTIM_FLTINR2_FLT6P | HRTIM_FLTINR2_FLT6SRC_0)
#define FAULT_LOCKS_1_TO_4 (HRTIM_FLTINR1_FLT1LCK | HRTIM_FLTINR1_FLT3LCK | HRTIM_FLTINR1_FLT4LCK)
#define FAULTS_OF_LEG (HRTIM_FLTR_FLT1EN | HRTIM_FLTR_FLT3EN | HRTIM_FLTR_FLT4EN | HRTIM_FLTR_FLT6EN)

/* Active high, off when idle (IDLES = 0) and after a fault (FAULT = 10), dead time on, nothing else. */
#define OUTPUTS_OF_LEG (HRTIM_OUTR_DTEN | (2u << HRTIM_OUTR_FAULT1_Pos) | (2u << HRTIM_OUTR_FAULT2_Pos))
/* 0x6D x 0.735 ns = 80 ns on both edges, prescaler 000 = x8 */
#define DEAD_TIME ((0x6Du << HRTIM_DTR_DTR_Pos) | (0x6Du << HRTIM_DTR_DTF_Pos))
#define DEAD_TIME_LOCKS (HRTIM_DTR_DTRLK | HRTIM_DTR_DTFLK | HRTIM_DTR_DTRSLK | HRTIM_DTR_DTFSLK)

/* On, plus = the first pin, minus = the DAC (INMSEL = 100), no hysteresis, no blanking. The polarity bit does not matter. */
#define COMPARATOR (COMP_CSR_EN | COMP_CSR_INMSEL_2)
#define COMPARATOR_MASK (COMP_CSR_EN | COMP_CSR_INMSEL | COMP_CSR_INPSEL | COMP_CSR_HYST | COMP_CSR_BLANKING)

/* DAC without buffer to the comparators inside the chip (MODE = 011), no trigger, no wave. */
#define DAC_ON (DAC_CR_EN1 | DAC_CR_EN2)
#define DAC_INTERNAL (DAC_MCR_MODE1_1 | DAC_MCR_MODE1_0 | DAC_MCR_MODE2_1 | DAC_MCR_MODE2_0)

/* Injected conversions on a rising edge of HRTIM trigger 2 (input 19) or 4 (input 20), without a queue. */
#define INJECTED(input, count, first, second)                                                                                     \
    (((count) - 1u) << ADC_JSQR_JL_Pos | (input) << ADC_JSQR_JEXTSEL_Pos | ADC_JSQR_JEXTEN_0 | (first) << ADC_JSQR_JSQ1_Pos |     \
     (second) << ADC_JSQR_JSQ2_Pos)
#define ADC_PLAIN (ADC_CFGR_JQDIS | ADC_CFGR_OVRMOD)
/* The regular conversion of ADC1 on a rising edge of HRTIM trigger 1 (input 21). */
#define ADC1_CONFIGURATION (ADC_PLAIN | 21u << ADC_CFGR_EXTSEL_Pos | ADC_CFGR_EXTEN_0)
#define SINGLE_ENDED_WITHOUT_OFFSET(adc)                                                                                          \
    {&(adc)->DIFSEL, ALL, 0u}, {&(adc)->OFR1, ADC_OFR1_OFFSET1_EN, 0u}, {&(adc)->OFR2, ADC_OFR2_OFFSET2_EN, 0u},                  \
        {&(adc)->OFR3, ADC_OFR3_OFFSET3_EN, 0u}, {&(adc)->OFR4, ADC_OFR4_OFFSET4_EN, 0u}
#define ADC_CLOCK_MASK (ADC_CCR_CKMODE | ADC_CCR_DUAL)
#define ADC_CLOCK (ADC_CCR_CKMODE_0 | ADC_CCR_CKMODE_1)

/* The two bits of a pin in MODER and PUPDR. A pull resistor also works on an analog pin and would shift the dividers by 10 %. */
#define PIN(number) (3u << (2u * (number)))
#define SENSE_PINS_A (PIN(0) | PIN(1) | PIN(7))
#define SENSE_PINS_B (PIN(1) | PIN(11) | PIN(13))
#define SENSE_PINS_C PIN(4)

/* PA8, PA9 = HRTIM (alternate function 13), PC8, PC9 = HRTIM (3) */
#define PINS_8_9_MODE (0xFu << 16u)
#define PINS_8_9_ALTERNATE (0xAu << 16u)

static const Setting_t settings[] = {
    {&HRTIM1_COMMON->FLTINR1, ALL & ~FAULT_LOCKS_1_TO_4, FAULTS_1_TO_4},
    {&HRTIM1_COMMON->FLTINR2, ALL & ~HRTIM_FLTINR2_FLT6LCK, FAULT_6},
    {&HRTIM1_COMMON->FLTINR3, ALL, 0u}, /* no blanking, the first event counts */
    {&HRTIM1_COMMON->FLTINR4, ALL, 0u},
    {&HRTIM1_TIMA->FLTxR, ALL & ~HRTIM_FLTR_FLTLCK, FAULTS_OF_LEG},
    {&HRTIM1_TIME->FLTxR, ALL & ~HRTIM_FLTR_FLTLCK, FAULTS_OF_LEG},
    {&HRTIM1_TIMA->OUTxR, ALL, OUTPUTS_OF_LEG},
    {&HRTIM1_TIME->OUTxR, ALL, OUTPUTS_OF_LEG},
    {&HRTIM1_TIMA->DTxR, ALL & ~DEAD_TIME_LOCKS, DEAD_TIME},
    {&HRTIM1_TIME->DTxR, ALL & ~DEAD_TIME_LOCKS, DEAD_TIME},

    {&HRTIM1_TIMA->SETx1R, ALL, HRTIM_SET1R_CMP4},
    {&HRTIM1_TIMA->RSTx1R, ALL, HRTIM_RST1R_CMP1},
    {&HRTIM1_TIMA->SETx2R, ALL, 0u},
    {&HRTIM1_TIMA->RSTx2R, ALL, 0u},
    {&HRTIM1_TIME->SETx1R, ALL, HRTIM_SET1R_CMP1},
    {&HRTIM1_TIME->RSTx1R, ALL, HRTIM_RST1R_CMP4},
    {&HRTIM1_TIME->SETx2R, ALL, 0u},
    {&HRTIM1_TIME->RSTx2R, ALL, 0u},
    /* 5.44 GHz, continuous, preload. Leg A takes new values at its period start, leg B together with leg A. */
    {&HRTIM1_TIMA->TIMxCR, ALL, HRTIM_TIMCR_CONT | HRTIM_TIMCR_PREEN | HRTIM_TIMCR_TREPU},
    {&HRTIM1_TIME->TIMxCR, ALL, HRTIM_TIMCR_CONT | HRTIM_TIMCR_PREEN | HRTIM_TIMCR_TAU},
    {&HRTIM1_TIMA->RSTxR, ALL, 0u},
    {&HRTIM1_TIME->RSTxR, ALL, 0u},
    {&HRTIM1_TIMA->REPxR, ALL, 0u},
    /* No swapped outputs, no other way of counting or comparing. */
    {&HRTIM1_COMMON->CR2, HRTIM_CR2_SWPA | HRTIM_CR2_SWPE, 0u},
    {&HRTIM1_TIMA->TIMxCR2, ALL, 0u},
    {&HRTIM1_TIME->TIMxCR2, ALL, 0u},
    {&HRTIM1_COMMON->BMCR, HRTIM_BMCR_BME, 0u},
    {&HRTIM1->sMasterRegs.MCR, HRTIM_MCR_TACEN | HRTIM_MCR_TECEN, HRTIM_MCR_TACEN | HRTIM_MCR_TECEN},

    {&COMP1->CSR, COMPARATOR_MASK, COMPARATOR},
    {&COMP2->CSR, COMPARATOR_MASK, COMPARATOR},
    {&COMP5->CSR, COMPARATOR_MASK, COMPARATOR},
    {&COMP6->CSR, COMPARATOR_MASK, COMPARATOR},
    {&DAC3->CR, ALL, DAC_ON},
    {&DAC4->CR, ALL, DAC_ON},
    {&DAC3->MCR, DAC_MCR_MODE1 | DAC_MCR_MODE2 | DAC_MCR_SINFORMAT1 | DAC_MCR_SINFORMAT2, DAC_INTERNAL},
    {&DAC4->MCR, DAC_MCR_MODE1 | DAC_MCR_MODE2 | DAC_MCR_SINFORMAT1 | DAC_MCR_SINFORMAT2, DAC_INTERNAL},

    /* When and what the ADCs measure. */
    {&HRTIM1_COMMON->ADC1R, ALL, HRTIM_ADC1R_AD1TAC3},
    {&HRTIM1_COMMON->ADC2R, ALL, HRTIM_ADC2R_AD2TAC2},
    {&HRTIM1_COMMON->ADC4R, ALL, HRTIM_ADC4R_AD4TAPER},
    {&ADC1->SQR1, ALL, 2u << ADC_SQR1_SQ1_Pos},
    {&ADC2->SQR1, ALL, 5u << ADC_SQR1_SQ1_Pos}, /* NTC of leg B */
    {&ADC3->SQR1, ALL, 1u << ADC_SQR1_SQ1_Pos}, /* NTC of leg A */
    {&ADC5->SQR1, ALL, 4u << ADC_SQR1_SQ1_Pos}, /* sensor in the chip */
    {&ADC1->JSQR, ALL, INJECTED(19u, 2u, 2u, 1u)},
    {&ADC2->JSQR, ALL, INJECTED(20u, 1u, 4u, 0u)},
    {&ADC3->JSQR, ALL, INJECTED(20u, 1u, 5u, 0u)},
    {&ADC1->CFGR, ALL, ADC1_CONFIGURATION},
    {&ADC2->CFGR, ALL, ADC_PLAIN},
    {&ADC3->CFGR, ALL, ADC_PLAIN},
    {&ADC5->CFGR, ALL, ADC_PLAIN},
    /* Clocks of 170 MHz / 4 per sample: 2.5 (code 0), 12.5 for the NTCs (2), 247.5 for the sensor in the chip (6). */
    {&ADC1->SMPR1, ADC_SMPR1_SMP1 | ADC_SMPR1_SMP2 | ADC_SMPR1_SMPPLUS, 0u},
    {&ADC2->SMPR1, ADC_SMPR1_SMP4 | ADC_SMPR1_SMP5 | ADC_SMPR1_SMPPLUS, 2u << ADC_SMPR1_SMP5_Pos},
    {&ADC3->SMPR1, ADC_SMPR1_SMP5 | ADC_SMPR1_SMP1 | ADC_SMPR1_SMPPLUS, 2u << ADC_SMPR1_SMP1_Pos},
    {&ADC5->SMPR1, ADC_SMPR1_SMP4 | ADC_SMPR1_SMPPLUS, 6u << ADC_SMPR1_SMP4_Pos},
    {&ADC12_COMMON->CCR, ADC_CLOCK_MASK, ADC_CLOCK},
    {&ADC345_COMMON->CCR, ADC_CLOCK_MASK | ADC_CCR_VSENSESEL, ADC_CLOCK | ADC_CCR_VSENSESEL},
    SINGLE_ENDED_WITHOUT_OFFSET(ADC1),
    SINGLE_ENDED_WITHOUT_OFFSET(ADC2),
    SINGLE_ENDED_WITHOUT_OFFSET(ADC3),
    SINGLE_ENDED_WITHOUT_OFFSET(ADC5),
    {&ADC1->CFGR2, ALL, 0u},
    {&ADC5->CFGR2, ALL, 0u},
    /* Injected conversions: sum of 8 (OVSR = 010), no shift. */
    {&ADC2->CFGR2, ALL, ADC_CFGR2_JOVSE | (2u << ADC_CFGR2_OVSR_Pos)},
    {&ADC3->CFGR2, ALL, ADC_CFGR2_JOVSE | (2u << ADC_CFGR2_OVSR_Pos)},

    {&GPIOA->MODER, SENSE_PINS_A, SENSE_PINS_A}, /* analog */
    {&GPIOB->MODER, SENSE_PINS_B, SENSE_PINS_B},
    {&GPIOC->MODER, SENSE_PINS_C, SENSE_PINS_C},
    {&GPIOA->PUPDR, SENSE_PINS_A, 0u},
    {&GPIOB->PUPDR, SENSE_PINS_B, 0u},
    {&GPIOC->PUPDR, SENSE_PINS_C, 0u},
    {&GPIOA->MODER, PINS_8_9_MODE, PINS_8_9_ALTERNATE},
    {&GPIOC->MODER, PINS_8_9_MODE, PINS_8_9_ALTERNATE},
    {&GPIOA->AFR[1], 0xFFu, 0xDDu},
    {&GPIOC->AFR[1], 0xFFu, 0x33u},
    {&SYSCFG->CFGR2, SYSCFG_CFGR2_CLL | SYSCFG_CFGR2_SPL | SYSCFG_CFGR2_ECCL, SYSCFG_CFGR2_CLL | SYSCFG_CFGR2_SPL | SYSCFG_CFGR2_ECCL},
    /* The watchdog: 32 kHz / 4 / 8 = 1 ms */
    {&IWDG->PR, ALL, 0u},
    {&IWDG->RLR, ALL, 7u},
};

uint32_t REGISTERS_FirstWrong(void)
{
    for (uint32_t i = 0; i < sizeof settings / sizeof settings[0]; i++) {
        if ((*settings[i].reg & settings[i].mask) != settings[i].expected) {
            return (uint32_t)settings[i].reg;
        }
    }
    return 0u;
}
