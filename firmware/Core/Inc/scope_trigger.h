/**
 * @file    scope_trigger.h
 * @brief   Hardware trigger (MCP6561 -> PA8 TIM1_CH1), DAC1 threshold/cal outputs and
 *          frame alignment against the ADC DMA ring.
 */
#ifndef SCOPE_TRIGGER_H
#define SCOPE_TRIGGER_H

#include <stdbool.h>
#include <stdint.h>

#include "scope_config.h"

typedef enum {
    TRIG_MODE_AUTO = 0,   /* free-run if no edge within the auto timeout */
    TRIG_MODE_NORMAL,     /* wait for an edge, re-arm after every frame   */
    TRIG_MODE_SINGLE,     /* one frame then stop                          */
} trig_mode_t;

typedef enum {
    TRIG_SLOPE_RISING = 0,
    TRIG_SLOPE_FALLING,
} trig_slope_t;

typedef enum {
    ACQ_STATE_STOPPED = 0,
    ACQ_STATE_ARMED,       /* waiting for pre-trigger fill / an edge */
    ACQ_STATE_TRIGGERED,   /* edge seen, collecting post-trigger samples */
} acq_state_t;

/** Most recent complete frame, written only by scope_trigger_service(). */
typedef struct {
    uint16_t samples[SCOPE_RECORD_LEN];
    uint32_t frame_count;    /* increments for every new frame               */
    uint32_t rate_hz;        /* sample rate the frame was taken at            */
    uint32_t pre_samples;    /* trigger point index inside samples[]          */
    bool     triggered;      /* false = AUTO timeout (untriggered) frame     */
} scope_frame_t;

void        scope_trigger_init(void);

/* Threshold (DAC1_OUT1 on PA4), in volts at the comparator (post-M4 domain). */
float       scope_trigger_set_level(float volts);
float       scope_trigger_get_level(void);
void        scope_trigger_set_slope(trig_slope_t slope);
trig_slope_t scope_trigger_get_slope(void);
void        scope_trigger_set_mode(trig_mode_t mode);
trig_mode_t scope_trigger_get_mode(void);
/** Pre-trigger share of the record in percent (0..100, default 50). */
void        scope_trigger_set_position(uint32_t percent);
uint32_t    scope_trigger_get_position(void);

/** Start/stop acquisition (ADC + trigger state machine). */
void        scope_acq_start(void);
void        scope_acq_stop(void);
acq_state_t scope_acq_state(void);
/** Force a trigger at the current sample (like the FORCE button on a bench scope). */
void        scope_trigger_force(void);

/**
 * Finish a pending frame if enough post-trigger samples exist, handle AUTO timeout.
 * Called from the DMA half/full interrupts and from the main loop.
 */
void        scope_trigger_service(void);

/** Copy the latest frame with interrupts masked (about 10 us). */
void        scope_trigger_copy_frame(scope_frame_t *dst);
uint32_t    scope_trigger_frame_count(void);

/** TIM1 capture/compare interrupt entry point. */
void        scope_trigger_irq(void);

/* Calibration / test output on DAC1_OUT2 (PA5) */
float       scope_cal_set_dc(float volts);
/** Start a sine test tone (10 Hz .. 15 kHz); hz = 0 returns to DC mode. Returns actual Hz. */
uint32_t    scope_cal_set_tone(uint32_t hz);

#endif /* SCOPE_TRIGGER_H */
