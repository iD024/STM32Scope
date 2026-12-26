/**
 * @file    scope_pga.c
 * @brief   PB7/PB9 gain select and per-range calibration.
 *
 * Signal chain (V2.1 sections 3.4/3.5):
 *   V_PGA = -G * V_buf                         (inverting PGA)
 *   V_ADC = 1.6705 V - 0.76923 * V_PGA        (inverting level shifter)
 *         = 1.6705 V + 0.76923 * G * V_buf    (net non-inverting)
 * so  V_buf = (code - mid_code) * (VREF / 4095) / (0.76923 * G).
 */
#include "scope_pga.h"

#include "main.h"

/* Nominal gains include the typical 70 ohm CD74HCT4052 Ron in series with Rf. */
static scope_pga_cal_t s_cal[SCOPE_PGA_NUM_GAINS] = {
    {(10.0e3f + 70.0f) / 10.0e3f,  SCOPE_LS_VMID_V / SCOPE_VREF_V * 4095.0f},
    {(20.0e3f + 70.0f) / 10.0e3f,  SCOPE_LS_VMID_V / SCOPE_VREF_V * 4095.0f},
    {(49.9e3f + 70.0f) / 10.0e3f,  SCOPE_LS_VMID_V / SCOPE_VREF_V * 4095.0f},
    {(100.0e3f + 70.0f) / 10.0e3f, SCOPE_LS_VMID_V / SCOPE_VREF_V * 4095.0f},
};

static const uint32_t k_gain_values[SCOPE_PGA_NUM_GAINS] = {1U, 2U, 5U, 10U};
static uint32_t s_index;

static void apply(uint32_t index)
{
    HAL_GPIO_WritePin(PGA_S0_GPIO_Port, PGA_S0_Pin, (index & 1U) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(PGA_S1_GPIO_Port, PGA_S1_Pin, (index & 2U) ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

void scope_pga_init(void)
{
    s_index = 0U;   /* safe default: lowest gain, widest range */
    apply(s_index);
}

bool scope_pga_set_gain(uint32_t gain)
{
    for (uint32_t i = 0; i < SCOPE_PGA_NUM_GAINS; i++) {
        if (k_gain_values[i] == gain) {
            s_index = i;
            apply(i);
            return true;
        }
    }
    return false;
}

uint32_t scope_pga_get_gain(void)
{
    return k_gain_values[s_index];
}

uint32_t scope_pga_get_index(void)
{
    return s_index;
}

const scope_pga_cal_t *scope_pga_get_cal(uint32_t index)
{
    return (index < SCOPE_PGA_NUM_GAINS) ? &s_cal[index] : 0;
}

void scope_pga_set_cal(uint32_t index, float gain, float mid_code)
{
    if (index < SCOPE_PGA_NUM_GAINS && gain > 0.1f && gain < 20.0f && mid_code > 0.0f && mid_code < 4095.0f) {
        s_cal[index].gain = gain;
        s_cal[index].mid_code = mid_code;
    }
}

void scope_pga_cal_zero(float mean_code)
{
    if (mean_code > 0.0f && mean_code < 4095.0f) {
        s_cal[s_index].mid_code = mean_code;
    }
}

float scope_pga_volts_per_code(void)
{
    return (SCOPE_VREF_V / 4095.0f) / (SCOPE_LS_K * s_cal[s_index].gain);
}

float scope_pga_mid_code(void)
{
    return s_cal[s_index].mid_code;
}

float scope_pga_code_to_volts(float code)
{
    return (code - s_cal[s_index].mid_code) * scope_pga_volts_per_code();
}
