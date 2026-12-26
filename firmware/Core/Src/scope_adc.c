/**
 * @file    scope_adc.c
 * @brief   Sample clock, ADC and circular DMA for CH1.
 *
 * Data path:  TIM8 update -> TRGO -> ADC1 regular conversion of IN2 (PA1, 12-bit,
 * 12.5-cycle sampling at 56.67 MHz) -> DMA1 Channel 1 (DMAMUX request ADC1),
 * circular, half-word, into a 8192-sample ring. The ADC never stops between frames;
 * the trigger module carves frames out of the ring.
 *
 * Sample counting: a 32-bit "total samples since start" is derived from the number
 * of completed ring wraps (incremented in the transfer-complete interrupt) plus the
 * DMA write index. The DMA interrupt has the highest priority in the system, so the
 * only race is the few cycles between the hardware setting TCIF and the NVIC running
 * the handler; scope_adc_sample_total() checks the pending TCIF flag to cover it.
 */
#include "scope_adc.h"

#include "main.h"

ADC_HandleTypeDef hadc1;
DMA_HandleTypeDef hdma_adc1;
TIM_HandleTypeDef htim8;

volatile uint16_t scope_adc_ring[SCOPE_ADC_RING_LEN];

static volatile uint32_t s_wraps;
static uint32_t s_rate_hz = SCOPE_RATE_DEFAULT_HZ;
static uint32_t s_ticks_per_sample = SCOPE_TIMCLK_HZ / SCOPE_RATE_DEFAULT_HZ;
static bool s_running;

static void adc1_init(void)
{
    ADC_ChannelConfTypeDef ch = {0};
    ADC_MultiModeTypeDef multi = {0};

    hadc1.Instance = ADC1;
    hadc1.Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV1;          /* PLLP 56.67 MHz */
    hadc1.Init.Resolution = ADC_RESOLUTION_12B;
    hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
    hadc1.Init.GainCompensation = 0;
    hadc1.Init.ScanConvMode = ADC_SCAN_DISABLE;
    hadc1.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
    hadc1.Init.LowPowerAutoWait = DISABLE;
    hadc1.Init.ContinuousConvMode = DISABLE;                   /* one conversion per TRGO */
    hadc1.Init.NbrOfConversion = 1;
    hadc1.Init.DiscontinuousConvMode = DISABLE;
    hadc1.Init.ExternalTrigConv = ADC_EXTERNALTRIG_T8_TRGO;
    hadc1.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_RISING;
    hadc1.Init.SamplingMode = ADC_SAMPLING_MODE_NORMAL;
    hadc1.Init.DMAContinuousRequests = ENABLE;                 /* required for circular DMA */
    hadc1.Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
    hadc1.Init.OversamplingMode = DISABLE;
    if (HAL_ADC_Init(&hadc1) != HAL_OK) {
        Error_Handler();
    }

    multi.Mode = ADC_MODE_INDEPENDENT;  /* Rev 2: ADC2 (PC4) runs in parallel, same TRGO */
    if (HAL_ADCEx_MultiModeConfigChannel(&hadc1, &multi) != HAL_OK) {
        Error_Handler();
    }

    ch.Channel = CH1_ADC_CHANNEL;
    ch.Rank = ADC_REGULAR_RANK_1;
    ch.SamplingTime = ADC_SAMPLETIME_12CYCLES_5;   /* 220 ns = 10 tau of the 47R/470p RC */
    ch.SingleDiff = ADC_SINGLE_ENDED;
    ch.OffsetNumber = ADC_OFFSET_NONE;
    ch.Offset = 0;
    if (HAL_ADC_ConfigChannel(&hadc1, &ch) != HAL_OK) {
        Error_Handler();
    }

    if (HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED) != HAL_OK) {
        Error_Handler();
    }
}

static void tim8_init(void)
{
    TIM_MasterConfigTypeDef master = {0};

    htim8.Instance = TIM8;
    htim8.Init.Prescaler = 0;
    htim8.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim8.Init.Period = s_ticks_per_sample - 1U;
    htim8.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim8.Init.RepetitionCounter = 0;
    htim8.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_Base_Init(&htim8) != HAL_OK) {
        Error_Handler();
    }

    master.MasterOutputTrigger = TIM_TRGO_UPDATE;
    master.MasterOutputTrigger2 = TIM_TRGO2_RESET;
    master.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
    if (HAL_TIMEx_MasterConfigSynchronization(&htim8, &master) != HAL_OK) {
        Error_Handler();
    }
}

void scope_adc_init(void)
{
    /* DMA clocks and the DMA <-> ADC link are set up in HAL_ADC_MspInit(). */
    adc1_init();
    tim8_init();
    (void)scope_adc_set_rate(SCOPE_RATE_DEFAULT_HZ);
}

uint32_t scope_adc_set_rate(uint32_t hz)
{
    if (hz < SCOPE_RATE_MIN_HZ) {
        hz = SCOPE_RATE_MIN_HZ;
    }
    if (hz > SCOPE_RATE_MAX_HZ) {
        hz = SCOPE_RATE_MAX_HZ;
    }

    uint32_t ticks = (SCOPE_TIMCLK_HZ + hz / 2U) / hz;           /* rounded */
    uint32_t psc = (ticks - 1U) / 65536U;                         /* keep ARR in 16 bits */
    uint32_t arr = (ticks + (psc + 1U) / 2U) / (psc + 1U) - 1U;

    bool was_running = s_running;
    if (was_running) {
        scope_adc_stop();
    }

    __HAL_TIM_SET_PRESCALER(&htim8, psc);
    __HAL_TIM_SET_AUTORELOAD(&htim8, arr);
    __HAL_TIM_SET_COUNTER(&htim8, 0);
    htim8.Instance->EGR = TIM_EGR_UG;          /* load preloaded PSC/ARR now */
    __HAL_TIM_CLEAR_FLAG(&htim8, TIM_FLAG_UPDATE);

    s_ticks_per_sample = (psc + 1U) * (arr + 1U);
    s_rate_hz = SCOPE_TIMCLK_HZ / s_ticks_per_sample;

    if (was_running) {
        scope_adc_start();
    }
    return s_rate_hz;
}

uint32_t scope_adc_get_rate(void)
{
    return s_rate_hz;
}

uint32_t scope_adc_ticks_per_sample(void)
{
    return s_ticks_per_sample;
}

void scope_adc_start(void)
{
    if (s_running) {
        return;
    }
    s_wraps = 0;
    if (HAL_ADC_Start_DMA(&hadc1, (uint32_t *)scope_adc_ring, SCOPE_ADC_RING_LEN) != HAL_OK) {
        Error_Handler();
    }
    __HAL_TIM_SET_COUNTER(&htim8, 0);
    if (HAL_TIM_Base_Start(&htim8) != HAL_OK) {
        Error_Handler();
    }
    s_running = true;
}

void scope_adc_stop(void)
{
    if (!s_running) {
        return;
    }
    (void)HAL_TIM_Base_Stop(&htim8);
    (void)HAL_ADC_Stop_DMA(&hadc1);
    s_running = false;
}

bool scope_adc_running(void)
{
    return s_running;
}

uint32_t scope_adc_write_index(void)
{
    uint32_t remaining = DMA1_Channel1->CNDTR;
    uint32_t idx = SCOPE_ADC_RING_LEN - remaining;
    return (idx >= SCOPE_ADC_RING_LEN) ? 0U : idx;
}

uint32_t scope_adc_sample_total(void)
{
    uint32_t w1, w2, idx;
    bool tc_pending;
    do {
        w1 = s_wraps;
        idx = scope_adc_write_index();
        tc_pending = (DMA1->ISR & DMA_ISR_TCIF1) != 0U;
        w2 = s_wraps;
    } while (w1 != w2);

    /* Wrapped in hardware but the TC handler has not run yet. */
    if (tc_pending && idx < SCOPE_ADC_RING_LEN / 2U) {
        w1++;
    }
    return w1 * SCOPE_ADC_RING_LEN + idx;
}

/* ---- HAL callbacks (DMA1 Channel 1 interrupt context, highest priority) ---- */

void HAL_ADC_ConvHalfCpltCallback(ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1) {
        scope_adc_on_half_buffer();
    }
}

void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1) {
        s_wraps++;
        scope_adc_on_half_buffer();
    }
}
