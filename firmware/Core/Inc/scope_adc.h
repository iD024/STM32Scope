/**
 * @file    scope_adc.h
 * @brief   TIM8 TRGO -> ADC1_IN2 (PA1) -> DMA1 Channel 1 circular ping-pong acquisition.
 */
#ifndef SCOPE_ADC_H
#define SCOPE_ADC_H

#include <stdbool.h>
#include <stdint.h>

#include "scope_config.h"

/** Circular DMA ring: two 4096-sample halves (16 KiB). Lives in SRAM1 (DMA-reachable). */
extern volatile uint16_t scope_adc_ring[SCOPE_ADC_RING_LEN];

void     scope_adc_init(void);

/** Program TIM8 for the nearest achievable rate; returns the actual rate in Hz. */
uint32_t scope_adc_set_rate(uint32_t hz);
uint32_t scope_adc_get_rate(void);
/** TIM8 ticks (170 MHz) per sample, used for trigger latency correction. */
uint32_t scope_adc_ticks_per_sample(void);

/** Restart the DMA ring from index 0 and start the sample clock. */
void     scope_adc_start(void);
void     scope_adc_stop(void);
bool     scope_adc_running(void);

/** Next DMA write position in the ring (0 .. SCOPE_ADC_RING_LEN-1). */
uint32_t scope_adc_write_index(void);

/**
 * Number of samples written since scope_adc_start(). Safe from any context whose
 * priority is not higher than the ADC DMA interrupt. May under-report by one ring
 * length only transiently, never over-report (see implementation).
 */
uint32_t scope_adc_sample_total(void);

/** Hook called from the DMA half/full-transfer interrupts (implemented by the trigger). */
void     scope_adc_on_half_buffer(void);

#endif /* SCOPE_ADC_H */
