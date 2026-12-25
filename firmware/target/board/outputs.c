#include "outputs.h"
#include "st.h"

#define ALL_OUTPUTS (HRTIM_OENR_TA1OEN | HRTIM_OENR_TA2OEN | HRTIM_OENR_TE1OEN | HRTIM_OENR_TE2OEN)

/* The two counters are read a few cycles apart, 32 ticks each. */
#define PHASE_TOLERANCE_TICKS 1088u

void OUTPUTS_StartTimers(void)
{
    const TimerEdges_t idle = EDGES_Idle(FET_NONE);
    OUTPUTS_Write(&idle);
    /* CubeMX leaves the period of leg B in the preload register. Without this update its timer starts with the longest period
       and never gets into step with leg A. */
    HRTIM1_COMMON->CR2 = HRTIM_CR2_TASWU | HRTIM_CR2_TESWU;
    HAL_HRTIM_WaveformCountStart(&hhrtim1, HRTIM_TIMERID_TIMER_A | HRTIM_TIMERID_TIMER_E);
}

bool OUTPUTS_InPhase(void)
{
    const uint32_t legA_ticks = HRTIM1_TIMA->CNTxR;
    const uint32_t legB_ticks = HRTIM1_TIME->CNTxR;
    return legB_ticks - legA_ticks < PHASE_TOLERANCE_TICKS; /* unsigned: also wrong when leg B is behind */
}

bool OUTPUTS_Write(const TimerEdges_t *edges)
{
    /* All values take effect together: no transfer while they are being written. */
    HRTIM1_COMMON->CR1 |= HRTIM_CR1_TAUDIS | HRTIM_CR1_TEUDIS;
    HRTIM1_TIMA->REPxR = edges->repetition;
    HRTIM1_TIMA->PERxR = edges->period_ticks;
    HRTIM1_TIMA->CMP4xR = edges->riseA_ticks;
    HRTIM1_TIMA->CMP1xR = edges->fallA_ticks;
    HRTIM1_TIMA->CMP2xR = edges->sample_ticks;
    HRTIM1_TIMA->CMP3xR = edges->rippleSample_ticks;
    HRTIM1_TIME->PERxR = edges->period_ticks;
    HRTIM1_TIME->CMP1xR = edges->riseB_ticks;
    HRTIM1_TIME->CMP4xR = edges->fallB_ticks;
    HRTIM1_COMMON->CR1 &= ~(HRTIM_CR1_TAUDIS | HRTIM_CR1_TEUDIS);
    return (HRTIM1_TIMA->TIMxISR & HRTIM_TIMISR_REP) == 0u;
}

void OUTPUTS_EnableAll(void)
{
    HRTIM1_COMMON->OENR = ALL_OUTPUTS;
}

void OUTPUTS_Enable(Fet_t fet)
{
    static const uint32_t output[] = {
        [FET_HIGH_A] = HRTIM_OENR_TA1OEN, [FET_LOW_A] = HRTIM_OENR_TA2OEN, [FET_HIGH_B] = HRTIM_OENR_TE1OEN,
        [FET_LOW_B] = HRTIM_OENR_TE2OEN,  [FET_BOTH_LOW] = ALL_OUTPUTS,    [FET_NONE] = 0u,
    };
    HRTIM1_COMMON->OENR = output[fet];
}

bool OUTPUTS_AllEnabled(void)
{
    return (HRTIM1_COMMON->OENR & ALL_OUTPUTS) == ALL_OUTPUTS;
}

bool OUTPUTS_AllDisabled(void)
{
    return (HRTIM1_COMMON->OENR & ALL_OUTPUTS) == 0u;
}

void OUTPUTS_Disable(void)
{
    HRTIM1_COMMON->ODISR = ALL_OUTPUTS;
}

static void driveLow(GPIO_TypeDef *port, uint32_t pins)
{
    port->BSRR = pins << 16u;
    for (uint32_t pin = 0; pin < 16u; pin++) {
        if (pins & (1u << pin)) {
            port->MODER = (port->MODER & ~(3u << (2u * pin))) | (1u << (2u * pin));
        }
    }
}

void OUTPUTS_Kill(void)
{
    OUTPUTS_Disable();
    driveLow(PWM_AH_GPIO_Port, PWM_AH_Pin | PWM_AL_Pin);
    driveLow(PWM_BH_GPIO_Port, PWM_BH_Pin | PWM_BL_Pin);
}
