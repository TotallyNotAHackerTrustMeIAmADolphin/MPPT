#include "comparators.h"
#include "outputs.h"
#include "st.h"

#define ALL_FAULT_INPUTS (HRTIM_FAULT_1 | HRTIM_FAULT_3 | HRTIM_FAULT_4 | HRTIM_FAULT_6)
#define ALL_TRIPS (HRTIM_ISR_FLT1 | HRTIM_ISR_FLT3 | HRTIM_ISR_FLT4 | HRTIM_ISR_FLT6)

/* The highest and lowest threshold. LOWEST is 50 mV, above the offset of a comparator. */
#define HIGHEST 4095u
#define LOWEST 62u

typedef struct {
    volatile uint32_t *threshold;
    uint32_t trip;
    uint32_t provoking, quiet;
} Trip_t;

static const Trip_t trips[] = {
    {&DAC3->DHR12R1, HRTIM_ISR_FLT4, HIGHEST, LOWEST}, /* forward current: trips below the threshold */
    {&DAC4->DHR12R2, HRTIM_ISR_FLT3, LOWEST, HIGHEST}, /* reverse current */
    {&DAC3->DHR12R2, HRTIM_ISR_FLT1, LOWEST, HIGHEST}, /* V_OUT */
    {&DAC4->DHR12R1, HRTIM_ISR_FLT6, LOWEST, HIGHEST}, /* V_IN */
};
#define TRIP_COUNT (sizeof trips / sizeof trips[0])

static void setCodes(const TripCodes_t *codes)
{
    DAC3->DHR12R1 = codes->currentForward;
    DAC4->DHR12R2 = codes->currentReverse;
    DAC3->DHR12R2 = codes->voltageOut;
    DAC4->DHR12R1 = codes->voltageIn;
}

bool COMPARATORS_HasCodes(const TripCodes_t *codes)
{
    /* What the DACs put out, not what was written to them. */
    return DAC3->DOR1 == codes->currentForward && DAC4->DOR2 == codes->currentReverse && DAC3->DOR2 == codes->voltageOut &&
           DAC4->DOR1 == codes->voltageIn;
}

uint32_t COMPARATORS_Trips(void)
{
    return HRTIM1_COMMON->ISR & (ALL_TRIPS | HRTIM_ISR_SYSFLT);
}

void COMPARATORS_ClearTrips(void)
{
    HRTIM1_COMMON->ICR = ALL_TRIPS | HRTIM_ISR_SYSFLT; /* same bit positions */
}

void COMPARATORS_Init(const TripCodes_t *codes)
{
    /* CubeMX always switches the blanking of the fault inputs on: V_OUT's trip would be deaf from the start of every period
       to compare 3. These registers take a value only while the fault input is off. */
    HAL_HRTIM_FaultModeCtl(&hhrtim1, ALL_FAULT_INPUTS, HRTIM_FAULTMODECTL_DISABLED);
    HRTIM1_COMMON->FLTINR3 = 0u;
    HRTIM1_COMMON->FLTINR4 = 0u;
    HAL_HRTIM_FaultModeCtl(&hhrtim1, ALL_FAULT_INPUTS, HRTIM_FAULTMODECTL_ENABLED);

    /* A crash of the CPU and a flash error also switch the outputs off. A parity error of the SRAM too, but only if the option
       bit SRAM_PE turns the check on, and chips are delivered without it. */
    SYSCFG->CFGR2 |= SYSCFG_CFGR2_CLL | SYSCFG_CFGR2_SPL | SYSCFG_CFGR2_ECCL;

    setCodes(codes);
    DAC3->CR |= DAC_CR_EN1 | DAC_CR_EN2;
    DAC4->CR |= DAC_CR_EN1 | DAC_CR_EN2;
    COMP1->CSR |= COMP_CSR_EN;
    COMP2->CSR |= COMP_CSR_EN;
    COMP5->CSR |= COMP_CSR_EN;
    COMP6->CSR |= COMP_CSR_EN;
}

/* An empty output leaves the pin of V_OUT at 0 V, where no threshold can provoke its trip. The pull-up lifts it to about 0.3 V.
   It works only while the pin is not analog. */
static void liftVoltageOut(bool lift)
{
    GPIO_InitTypeDef pin = {
        .Pin = V_OUT_SENSE_Pin,
        .Mode = lift ? GPIO_MODE_INPUT : GPIO_MODE_ANALOG,
        .Pull = lift ? GPIO_PULLUP : GPIO_NOPULL,
    };
    HAL_GPIO_Init(V_OUT_SENSE_GPIO_Port, &pin);
}

/* The outputs of the high sides stay low, because both references are low. */
static bool outputsRefuse(void)
{
    HRTIM1_COMMON->OENR = HRTIM_OENR_TA1OEN | HRTIM_OENR_TE1OEN;
    __DSB();
    for (volatile uint32_t wait = 0; wait < 10u; wait++) {
    }
    const bool refused = OUTPUTS_AllDisabled();
    OUTPUTS_Disable();
    return refused;
}

static bool provoke(const Trip_t *trip)
{
    COMPARATORS_ClearTrips();
    const bool quietBefore = COMPARATORS_Trips() == 0u;
    *trip->threshold = trip->provoking;
    HAL_Delay(1);
    const bool tripped = COMPARATORS_Trips() == trip->trip && outputsRefuse();
    *trip->threshold = trip->quiet;
    HAL_Delay(1);
    return quietBefore && tripped;
}

bool COMPARATORS_Test(const TripCodes_t *codes)
{
    bool passed = true;
    liftVoltageOut(true);
    for (uint32_t i = 0; i < TRIP_COUNT; i++) {
        *trips[i].threshold = trips[i].quiet;
    }
    HAL_Delay(1);
    for (uint32_t i = 0; i < TRIP_COUNT; i++) {
        passed = provoke(&trips[i]) && passed;
    }
    liftVoltageOut(false);
    setCodes(codes);
    HAL_Delay(1);
    COMPARATORS_ClearTrips();
    return passed && COMPARATORS_Trips() == 0u;
}

static bool setAndCheck(volatile uint32_t *reg, uint32_t bits)
{
    *reg |= bits;
    return (*reg & bits) == bits;
}

bool COMPARATORS_Lock(void)
{
    const uint32_t deadTime = HRTIM_DTR_DTRLK | HRTIM_DTR_DTFLK | HRTIM_DTR_DTRSLK | HRTIM_DTR_DTFSLK;
    bool locked = setAndCheck(&HRTIM1_COMMON->FLTINR1, HRTIM_FLTINR1_FLT1LCK | HRTIM_FLTINR1_FLT3LCK | HRTIM_FLTINR1_FLT4LCK);
    locked &= setAndCheck(&HRTIM1_COMMON->FLTINR2, HRTIM_FLTINR2_FLT6LCK);
    locked &= setAndCheck(&HRTIM1_TIMA->FLTxR, HRTIM_FLTR_FLTLCK);
    locked &= setAndCheck(&HRTIM1_TIME->FLTxR, HRTIM_FLTR_FLTLCK);
    locked &= setAndCheck(&HRTIM1_TIMA->DTxR, deadTime);
    locked &= setAndCheck(&HRTIM1_TIME->DTxR, deadTime);
    locked &= setAndCheck(&COMP1->CSR, COMP_CSR_LOCK);
    locked &= setAndCheck(&COMP2->CSR, COMP_CSR_LOCK);
    locked &= setAndCheck(&COMP5->CSR, COMP_CSR_LOCK);
    locked &= setAndCheck(&COMP6->CSR, COMP_CSR_LOCK);
    return locked;
}
