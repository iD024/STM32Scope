/**
 * @file    scope_config.h
 * @brief   Compile-time constants shared by the STM32Scope firmware modules.
 */
#ifndef SCOPE_CONFIG_H
#define SCOPE_CONFIG_H

#include <stdint.h>

#define SCOPE_IDN_STRING        "STM32SCOPE,STM32G474,V2.1,FW1.0"

/* Clocks (see SystemClock_Config in main.c) */
#define SCOPE_SYSCLK_HZ         170000000UL   /* HSE 8 MHz /2 *85 /2               */
#define SCOPE_TIMCLK_HZ         170000000UL   /* APB1/APB2 prescaler 1 -> x1        */
#define SCOPE_ADCCLK_HZ          56666667UL   /* PLLP = VCO 340 MHz / 6 (max 60 MHz) */

/* Acquisition */
#define SCOPE_ADC_RING_LEN      8192U         /* 2x 4096 half-words ping-pong = 16 KiB */
#define SCOPE_RECORD_LEN        4096U         /* samples per transferred frame          */
#define SCOPE_RATE_MIN_HZ       1000UL
#define SCOPE_RATE_MAX_HZ       2000000UL     /* 85 timer ticks @ 170 MHz               */
#define SCOPE_RATE_DEFAULT_HZ   1000000UL

/* Analog front-end constants (V2.1 section 3.5) */
#define SCOPE_VREF_V            3.300f        /* VDDA / VREF+ of the core board */
#define SCOPE_LS_VMID_V         1.6705f       /* V1 * (1 + R7/R6)               */
#define SCOPE_LS_K              0.76923f      /* R7 / R6 = 10k / 13k            */

/* Group delay of the M5 anti-aliasing filter at low frequency. The trigger comparator
 * taps the signal BEFORE the filter (post-M4), so the ADC sees each edge this much
 * later than PA8 does; the trigger index is shifted forward by the same amount.
 * Rev 1 Option A (4.7k/180p/470p): 2560 ns. V2.0 Option B: 1370 ns.
 * Values from simulations/filter_sim.py. */
#ifndef SCOPE_AAF_GROUP_DELAY_NS
#define SCOPE_AAF_GROUP_DELAY_NS 2560U
#endif

/* Trigger DAC window at the comparator: post-M4 signal spans 0.132 .. 3.209 V */
#define SCOPE_TRIG_LEVEL_MIN_V  0.13f
#define SCOPE_TRIG_LEVEL_MAX_V  3.21f

/* FFT */
#define SCOPE_FFT_MAX_LEN       4096U
#define SCOPE_FFT_DEFAULT_LEN   4096U

/* Interrupt priorities (lower number = higher priority). The ADC DMA must outrank
 * the trigger capture so sample counters are always consistent (see scope_adc.c). */
#define SCOPE_IRQ_PRIO_ADC_DMA  1U
#define SCOPE_IRQ_PRIO_TRIGGER  2U
#define SCOPE_IRQ_PRIO_DAC_DMA  4U
#define SCOPE_IRQ_PRIO_USB      5U

#endif /* SCOPE_CONFIG_H */
