/**
 * @file    scope_trigger.c
 * @brief   Hardware trigger, DAC1 outputs and frame alignment.
 *
 * Trigger path: post-M4 CH1 -> 10k -> MCP6561 +IN (3.3M hysteresis, ~10 mV);
 * DAC1_OUT1 (PA4) -> MCP6561 -IN; comparator output -> PA8 = TIM1_CH1 input capture.
 *
 * Alignment against the free-running ADC DMA ring:
 *  1. TIM1 latches its 170 MHz counter in CCR1 at the comparator edge.
 *  2. The CC1 interrupt reads the current DMA sample total and TIM1->CNT; the
 *     interrupt latency (CNT - CCR1) is converted to samples and subtracted, so the
 *     trigger index is accurate to +/-1 sample regardless of interrupt latency.
 *  3. The anti-aliasing filter delays the ADC copy of the edge relative to the
 *     comparator tap (SCOPE_AAF_GROUP_DELAY_NS); the index is moved forward by that.
 *  4. Once enough post-trigger samples have been written, the frame
 *     [trigger - pre, trigger + post) is copied out of the ring, wrapping as needed.
 *
 * Servicing runs from TIM7 at 5 kHz (and the DMA half/full interrupts) at the same
 * NVIC priority as the ADC DMA, so it never races the DMA bookkeeping and finishes a
 * frame long before the 8192-sample ring overwrites its oldest sample.
 */
#include "scope_trigger.h"

#include <math.h>
#include <string.h>

#include "main.h"
#include "scope_adc.h"

DAC_HandleTypeDef hdac1;
DMA_HandleTypeDef hdma_dac1_ch2;
TIM_HandleTypeDef htim1;   /* trigger capture */
TIM_HandleTypeDef htim6;   /* test-tone sample clock */
TIM_HandleTypeDef htim7;   /* 5 kHz trigger service tick */

#define RING_GUARD_SAMPLES   64U
#define TONE_TABLE_LEN       64U

static volatile acq_state_t s_state = ACQ_STATE_STOPPED;
static volatile uint32_t s_trig_total;      /* absolute sample index of the trigger point */
static volatile bool     s_trig_hw;
static volatile bool     s_irq_armed;       /* TIM1 CC1 interrupt enabled */
static uint32_t s_arm_tick;
static uint32_t s_pre = SCOPE_RECORD_LEN / 2U;
static uint32_t s_pos_pct = 50U;
static uint32_t s_delay_samples;
static trig_mode_t  s_mode = TRIG_MODE_AUTO;
static trig_slope_t s_slope = TRIG_SLOPE_RISING;
static float s_level_v = SCOPE_LS_VMID_V;

static scope_frame_t s_frame;
static uint32_t s_tone_table[TONE_TABLE_LEN];
static bool s_tone_on;

/* ------------------------------------------------------------------ helpers */

static inline uint32_t irq_save(void)
{
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    return primask;
}

static inline void irq_restore(uint32_t primask)
{
    __set_PRIMASK(primask);
}

static uint32_t volts_to_dac(float v)
{
    if (v < 0.0f) {
        v = 0.0f;
    }
    if (v > SCOPE_VREF_V) {
        v = SCOPE_VREF_V;
    }
    return (uint32_t)lroundf(v / SCOPE_VREF_V * 4095.0f);
}

static void capture_irq_enable(bool on)
{
    if (on) {
        (void)TIM1->CCR1;                                  /* clears CC1IF */
        __HAL_TIM_CLEAR_FLAG(&htim1, TIM_FLAG_CC1 | TIM_FLAG_CC1OF);
        __HAL_TIM_ENABLE_IT(&htim1, TIM_IT_CC1);
    } else {
        __HAL_TIM_DISABLE_IT(&htim1, TIM_IT_CC1);
    }
    s_irq_armed = on;
}

static void arm(void)
{
    uint64_t d = (uint64_t)SCOPE_AAF_GROUP_DELAY_NS * scope_adc_get_rate() + 500000000ULL;
    s_delay_samples = (uint32_t)(d / 1000000000ULL);
    s_arm_tick = HAL_GetTick();
    capture_irq_enable(false);          /* enabled by service() once pre-trigger is filled */
    s_state = ACQ_STATE_ARMED;
}

static uint32_t auto_timeout_ms(void)
{
    uint32_t rate = scope_adc_get_rate();
    return 50U + (uint32_t)((2ULL * SCOPE_RECORD_LEN * 1000ULL) / rate);
}

/* ------------------------------------------------------------------ init */

static void dac_init(void)
{
    DAC_ChannelConfTypeDef ch = {0};

    hdac1.Instance = DAC1;
    if (HAL_DAC_Init(&hdac1) != HAL_OK) {
        Error_Handler();
    }

    ch.DAC_HighFrequency = DAC_HIGH_FREQUENCY_INTERFACE_MODE_AUTOMATIC;
    ch.DAC_DMADoubleDataMode = DISABLE;
    ch.DAC_SignedFormat = DISABLE;
    ch.DAC_SampleAndHold = DAC_SAMPLEANDHOLD_DISABLE;
    ch.DAC_Trigger = DAC_TRIGGER_NONE;
    ch.DAC_Trigger2 = DAC_TRIGGER_NONE;
    ch.DAC_OutputBuffer = DAC_OUTPUTBUFFER_ENABLE;   /* drives the MCP6561 input / BNC */
    ch.DAC_ConnectOnChipPeripheral = DAC_CHIPCONNECT_EXTERNAL;
    ch.DAC_UserTrimming = DAC_TRIMMING_FACTORY;
    if (HAL_DAC_ConfigChannel(&hdac1, &ch, TRG_DAC_CHANNEL) != HAL_OK) {
        Error_Handler();
    }
    if (HAL_DAC_ConfigChannel(&hdac1, &ch, CAL_DAC_CHANNEL) != HAL_OK) {
        Error_Handler();
    }

    (void)HAL_DAC_SetValue(&hdac1, TRG_DAC_CHANNEL, DAC_ALIGN_12B_R, volts_to_dac(s_level_v));
    (void)HAL_DAC_SetValue(&hdac1, CAL_DAC_CHANNEL, DAC_ALIGN_12B_R, 0U);
    (void)HAL_DAC_Start(&hdac1, TRG_DAC_CHANNEL);
    (void)HAL_DAC_Start(&hdac1, CAL_DAC_CHANNEL);

    for (uint32_t i = 0; i < TONE_TABLE_LEN; i++) {
        /* 1.65 V +/- 1.0 V: stays inside the DAC buffer's linear 0.2..3.1 V range */
        float v = 1.65f + 1.0f * sinf(2.0f * 3.14159265f * (float)i / (float)TONE_TABLE_LEN);
        s_tone_table[i] = volts_to_dac(v);
    }
}

static void tim1_capture_init(void)
{
    TIM_IC_InitTypeDef ic = {0};
    TIM_MasterConfigTypeDef master = {0};

    htim1.Instance = TIM1;
    htim1.Init.Prescaler = 0;                    /* 170 MHz timestamp */
    htim1.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim1.Init.Period = 0xFFFFU;
    htim1.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim1.Init.RepetitionCounter = 0;
    htim1.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
    if (HAL_TIM_IC_Init(&htim1) != HAL_OK) {
        Error_Handler();
    }

    master.MasterOutputTrigger = TIM_TRGO_RESET;
    master.MasterOutputTrigger2 = TIM_TRGO2_RESET;
    master.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
    (void)HAL_TIMEx_MasterConfigSynchronization(&htim1, &master);

    ic.ICPolarity = TIM_ICPOLARITY_RISING;
    ic.ICSelection = TIM_ICSELECTION_DIRECTTI;
    ic.ICPrescaler = TIM_ICPSC_DIV1;
    ic.ICFilter = 0x2;                           /* fCK_INT, N=4: rejects < 24 ns glitches */
    if (HAL_TIM_IC_ConfigChannel(&htim1, &ic, TIM_CHANNEL_1) != HAL_OK) {
        Error_Handler();
    }
    if (HAL_TIM_IC_Start(&htim1, TIM_CHANNEL_1) != HAL_OK) {
        Error_Handler();
    }
}

static void tim7_service_init(void)
{
    htim7.Instance = TIM7;
    htim7.Init.Prescaler = (SCOPE_TIMCLK_HZ / 1000000UL) - 1U;   /* 1 MHz */
    htim7.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim7.Init.Period = 200U - 1U;                                  /* 5 kHz */
    htim7.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_Base_Init(&htim7) != HAL_OK) {
        Error_Handler();
    }
    if (HAL_TIM_Base_Start_IT(&htim7) != HAL_OK) {
        Error_Handler();
    }
}

static void tim6_tone_init(void)
{
    TIM_MasterConfigTypeDef master = {0};

    htim6.Instance = TIM6;
    htim6.Init.Prescaler = 0;
    htim6.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim6.Init.Period = 1000U;
    htim6.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_Base_Init(&htim6) != HAL_OK) {
        Error_Handler();
    }
    master.MasterOutputTrigger = TIM_TRGO_UPDATE;
    master.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
    if (HAL_TIMEx_MasterConfigSynchronization(&htim6, &master) != HAL_OK) {
        Error_Handler();
    }
}

void scope_trigger_init(void)
{
    dac_init();
    tim1_capture_init();
    tim6_tone_init();
    tim7_service_init();
    memset(&s_frame, 0, sizeof(s_frame));
    for (uint32_t i = 0; i < SCOPE_RECORD_LEN; i++) {
        s_frame.samples[i] = 2048U;
    }
}

/* ------------------------------------------------------------------ settings */

float scope_trigger_set_level(float volts)
{
    if (volts < SCOPE_TRIG_LEVEL_MIN_V) {
        volts = SCOPE_TRIG_LEVEL_MIN_V;
    }
    if (volts > SCOPE_TRIG_LEVEL_MAX_V) {
        volts = SCOPE_TRIG_LEVEL_MAX_V;
    }
    s_level_v = volts;
    (void)HAL_DAC_SetValue(&hdac1, TRG_DAC_CHANNEL, DAC_ALIGN_12B_R, volts_to_dac(volts));
    return s_level_v;
}

float scope_trigger_get_level(void)
{
    return s_level_v;
}

void scope_trigger_set_slope(trig_slope_t slope)
{
    /* The whole chain (inverting PGA + inverting level shifter) is non-inverting,
     * so a rising input edge is a rising edge at the comparator. */
    s_slope = slope;
    __HAL_TIM_SET_CAPTUREPOLARITY(&htim1, TIM_CHANNEL_1,
                                  slope == TRIG_SLOPE_RISING ? TIM_ICPOLARITY_RISING : TIM_ICPOLARITY_FALLING);
}

trig_slope_t scope_trigger_get_slope(void)
{
    return s_slope;
}

void scope_trigger_set_mode(trig_mode_t mode)
{
    uint32_t pm = irq_save();
    s_mode = mode;
    if (s_state != ACQ_STATE_STOPPED) {
        arm();
    }
    irq_restore(pm);
}

trig_mode_t scope_trigger_get_mode(void)
{
    return s_mode;
}

void scope_trigger_set_position(uint32_t percent)
{
    if (percent > 100U) {
        percent = 100U;
    }
    uint32_t pm = irq_save();
    s_pos_pct = percent;
    s_pre = (SCOPE_RECORD_LEN * percent) / 100U;
    if (s_pre >= SCOPE_RECORD_LEN) {
        s_pre = SCOPE_RECORD_LEN - 1U;
    }
    if (s_state != ACQ_STATE_STOPPED) {
        arm();
    }
    irq_restore(pm);
}

uint32_t scope_trigger_get_position(void)
{
    return s_pos_pct;
}

/* ------------------------------------------------------------------ acquisition */

void scope_acq_start(void)
{
    uint32_t pm = irq_save();
    scope_adc_stop();
    scope_adc_start();
    arm();
    irq_restore(pm);
}

void scope_acq_stop(void)
{
    uint32_t pm = irq_save();
    capture_irq_enable(false);
    s_state = ACQ_STATE_STOPPED;
    scope_adc_stop();
    irq_restore(pm);
}

acq_state_t scope_acq_state(void)
{
    return s_state;
}

void scope_trigger_force(void)
{
    uint32_t pm = irq_save();
    if (s_state == ACQ_STATE_ARMED) {
        uint32_t total = scope_adc_sample_total();
        capture_irq_enable(false);
        s_trig_total = (total > s_pre) ? total : s_pre;
        s_trig_hw = false;
        s_state = ACQ_STATE_TRIGGERED;
    }
    irq_restore(pm);
}

void scope_trigger_irq(void)
{
    if ((TIM1->SR & TIM_SR_CC1IF) == 0U) {
        return;
    }
    uint16_t ccr = (uint16_t)TIM1->CCR1;      /* reading CCR1 clears CC1IF */
    uint16_t cnt = (uint16_t)TIM1->CNT;
    uint32_t total = scope_adc_sample_total();
    TIM1->SR = ~TIM_SR_CC1OF;

    if (s_state != ACQ_STATE_ARMED) {
        capture_irq_enable(false);
        return;
    }

    uint32_t late_samples = (uint32_t)(uint16_t)(cnt - ccr) / scope_adc_ticks_per_sample();
    uint32_t trig = total - late_samples + s_delay_samples;
    if (trig < s_pre) {
        return;                                /* not enough pre-trigger history yet */
    }

    s_trig_total = trig;
    s_trig_hw = true;
    __DMB();
    s_state = ACQ_STATE_TRIGGERED;
    capture_irq_enable(false);
}

static void finish_frame(uint32_t total)
{
    uint32_t pre = s_pre;
    uint32_t oldest = s_trig_total - pre;

    if (total - oldest > SCOPE_ADC_RING_LEN - RING_GUARD_SAMPLES) {
        arm();                                 /* ring overwrote part of it: drop, re-arm */
        return;
    }

    uint32_t start = oldest % SCOPE_ADC_RING_LEN;
    uint32_t first = SCOPE_ADC_RING_LEN - start;
    if (first > SCOPE_RECORD_LEN) {
        first = SCOPE_RECORD_LEN;
    }
    memcpy(s_frame.samples, (const void *)&scope_adc_ring[start], first * sizeof(uint16_t));
    if (first < SCOPE_RECORD_LEN) {
        memcpy(&s_frame.samples[first], (const void *)&scope_adc_ring[0],
               (SCOPE_RECORD_LEN - first) * sizeof(uint16_t));
    }
    s_frame.rate_hz = scope_adc_get_rate();
    s_frame.pre_samples = pre;
    s_frame.triggered = s_trig_hw;
    s_frame.frame_count++;

    if (s_mode == TRIG_MODE_SINGLE) {
        capture_irq_enable(false);
        s_state = ACQ_STATE_STOPPED;
        scope_adc_stop();
    } else {
        arm();
    }
}

void scope_trigger_service(void)
{
    uint32_t pm = irq_save();   /* no-op cost inside ISRs, required from the main loop */
    acq_state_t st = s_state;

    if (st == ACQ_STATE_ARMED) {
        uint32_t total = scope_adc_sample_total();
        if (total >= s_pre) {
            if (!s_irq_armed) {
                capture_irq_enable(true);
            }
            if (s_mode == TRIG_MODE_AUTO && (HAL_GetTick() - s_arm_tick) > auto_timeout_ms()) {
                capture_irq_enable(false);
                s_trig_total = total;
                s_trig_hw = false;
                s_state = ACQ_STATE_TRIGGERED;
            }
        }
    } else if (st == ACQ_STATE_TRIGGERED) {
        uint32_t total = scope_adc_sample_total();
        uint32_t post = SCOPE_RECORD_LEN - s_pre;
        if ((int32_t)(total - s_trig_total) >= (int32_t)post) {
            finish_frame(total);
        }
    }
    irq_restore(pm);
}

void scope_adc_on_half_buffer(void)
{
    scope_trigger_service();
}

void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
    if (htim->Instance == TIM7) {
        scope_trigger_service();
    }
}

void scope_trigger_copy_frame(scope_frame_t *dst)
{
    uint32_t pm = irq_save();
    memcpy(dst, &s_frame, sizeof(*dst));
    irq_restore(pm);
}

uint32_t scope_trigger_frame_count(void)
{
    return s_frame.frame_count;
}

/* ------------------------------------------------------------------ DAC1_OUT2 (PA5) */

static void cal_channel_config(uint32_t trigger)
{
    DAC_ChannelConfTypeDef ch = {0};
    ch.DAC_HighFrequency = DAC_HIGH_FREQUENCY_INTERFACE_MODE_AUTOMATIC;
    ch.DAC_DMADoubleDataMode = DISABLE;
    ch.DAC_SignedFormat = DISABLE;
    ch.DAC_SampleAndHold = DAC_SAMPLEANDHOLD_DISABLE;
    ch.DAC_Trigger = trigger;
    ch.DAC_Trigger2 = DAC_TRIGGER_NONE;
    ch.DAC_OutputBuffer = DAC_OUTPUTBUFFER_ENABLE;
    ch.DAC_ConnectOnChipPeripheral = DAC_CHIPCONNECT_EXTERNAL;
    ch.DAC_UserTrimming = DAC_TRIMMING_FACTORY;
    (void)HAL_DAC_ConfigChannel(&hdac1, &ch, CAL_DAC_CHANNEL);
}

static void tone_stop(void)
{
    if (s_tone_on) {
        (void)HAL_TIM_Base_Stop(&htim6);
        (void)HAL_DAC_Stop_DMA(&hdac1, CAL_DAC_CHANNEL);
        cal_channel_config(DAC_TRIGGER_NONE);
        (void)HAL_DAC_Start(&hdac1, CAL_DAC_CHANNEL);
        s_tone_on = false;
    }
}

float scope_cal_set_dc(float volts)
{
    tone_stop();
    if (volts < 0.0f) {
        volts = 0.0f;
    }
    if (volts > SCOPE_VREF_V) {
        volts = SCOPE_VREF_V;
    }
    (void)HAL_DAC_SetValue(&hdac1, CAL_DAC_CHANNEL, DAC_ALIGN_12B_R, volts_to_dac(volts));
    return volts;
}

uint32_t scope_cal_set_tone(uint32_t hz)
{
    if (hz == 0U) {
        tone_stop();
        return 0U;
    }
    if (hz < 10U) {
        hz = 10U;
    }
    if (hz > 15000U) {
        hz = 15000U;
    }
    tone_stop();

    uint32_t ticks = SCOPE_TIMCLK_HZ / (hz * TONE_TABLE_LEN);
    uint32_t psc = (ticks - 1U) / 65536U;
    uint32_t arr = ticks / (psc + 1U) - 1U;
    __HAL_TIM_SET_PRESCALER(&htim6, psc);
    __HAL_TIM_SET_AUTORELOAD(&htim6, arr);
    htim6.Instance->EGR = TIM_EGR_UG;

    (void)HAL_DAC_Stop(&hdac1, CAL_DAC_CHANNEL);
    cal_channel_config(DAC_TRIGGER_T6_TRGO);
    if (HAL_DAC_Start_DMA(&hdac1, CAL_DAC_CHANNEL, s_tone_table, TONE_TABLE_LEN, DAC_ALIGN_12B_R) != HAL_OK) {
        return 0U;
    }
    (void)HAL_TIM_Base_Start(&htim6);
    s_tone_on = true;
    return SCOPE_TIMCLK_HZ / ((psc + 1U) * (arr + 1U) * TONE_TABLE_LEN);
}
