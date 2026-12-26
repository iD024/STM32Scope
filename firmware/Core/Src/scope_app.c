/**
 * @file    scope_app.c
 * @brief   Main-loop logic and the SCPI backend implementation for the target.
 */
#include "scope_app.h"

#include <stdio.h>
#include <string.h>

#include "main.h"
#include "scope_adc.h"
#include "scope_dsp.h"
#include "scope_pga.h"
#include "scope_trigger.h"
#include "scpi_backend.h"
#include "scpi_parser.h"
#include "usbd_cdc_if.h"

/* Snapshot of the latest frame used for transfer/FFT, so the trigger can keep
 * producing new frames while a WAVE:GET? response is in flight. */
static scope_frame_t s_snap;
/* Set by WAVE:PRE? so the following WAVE:GET? sends exactly the frame it described. */
static bool s_snap_pending;

static void set_defaults(void)
{
    scope_acq_stop();
    (void)scope_pga_set_gain(1U);
    (void)scope_trigger_set_level(SCOPE_LS_VMID_V);   /* 0 V at the input */
    scope_trigger_set_slope(TRIG_SLOPE_RISING);
    scope_trigger_set_mode(TRIG_MODE_AUTO);
    scope_trigger_set_position(50U);
    (void)scope_cal_set_dc(0.0f);
    (void)scope_adc_set_rate(SCOPE_RATE_DEFAULT_HZ);
    (void)scope_dsp_init(SCOPE_FFT_DEFAULT_LEN);
    scope_acq_start();
}

void scope_app_init(void)
{
    scpi_init();
    set_defaults();
}

static void led_set(bool on)
{
    HAL_GPIO_WritePin(LED_GPIO_Port, LED_Pin, (on == (LED_ACTIVE_HIGH != 0)) ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static void poll_key(void)
{
    static uint32_t last_change;
    static bool last_state;
    bool pressed = (HAL_GPIO_ReadPin(KEY_GPIO_Port, KEY_Pin) == GPIO_PIN_SET) == (KEY_ACTIVE_HIGH != 0);
    uint32_t now = HAL_GetTick();
    if (pressed != last_state && (now - last_change) > 30U) {
        last_change = now;
        last_state = pressed;
        if (pressed) {   /* KEY toggles run/stop */
            if (scope_acq_state() == ACQ_STATE_STOPPED) {
                scope_acq_start();
            } else {
                scope_acq_stop();
            }
        }
    }
}

void scope_app_poll(void)
{
    uint8_t buf[64];
    size_t n = cdc_rx_read(buf, sizeof(buf));
    if (n) {
        scpi_feed(buf, n);
    }

    scope_trigger_service();
    poll_key();

    /* LED: slow blink when stopped, toggles per frame while acquiring. */
    static uint32_t last_frame;
    uint32_t fc = scope_trigger_frame_count();
    if (scope_acq_state() == ACQ_STATE_STOPPED) {
        led_set(((HAL_GetTick() / 500U) & 1U) != 0U);
    } else if (fc != last_frame) {
        last_frame = fc;
        led_set((fc & 1U) != 0U);
    }
}

/* ======================================================================= backend */

void scpi_be_write(const void *data, size_t len)
{
    (void)cdc_write(data, len);
}

void scpi_be_reset(void)
{
    set_defaults();
}

void scpi_be_acq_start(void)
{
    scope_acq_start();
}

void scpi_be_acq_stop(void)
{
    scope_acq_stop();
}

uint32_t scpi_be_acq_set_rate(uint32_t hz)
{
    bool running = scope_acq_state() != ACQ_STATE_STOPPED;
    uint32_t actual = scope_adc_set_rate(hz);
    if (running) {
        scope_acq_start();    /* restart ring + re-arm at the new rate */
    }
    return actual;
}

uint32_t scpi_be_acq_get_rate(void)
{
    return scope_adc_get_rate();
}

const char *scpi_be_acq_state(void)
{
    switch (scope_acq_state()) {
    case ACQ_STATE_ARMED: return "ARMED";
    case ACQ_STATE_TRIGGERED: return "TRIGGERED";
    default: return "STOPPED";
    }
}

bool scpi_be_set_gain(uint32_t gain)
{
    return scope_pga_set_gain(gain);
}

uint32_t scpi_be_get_gain(void)
{
    return scope_pga_get_gain();
}

float scpi_be_trig_set_level(float volts)
{
    return scope_trigger_set_level(volts);
}

float scpi_be_trig_get_level(void)
{
    return scope_trigger_get_level();
}

void scpi_be_trig_set_slope(int slope)
{
    scope_trigger_set_slope(slope ? TRIG_SLOPE_FALLING : TRIG_SLOPE_RISING);
}

int scpi_be_trig_get_slope(void)
{
    return scope_trigger_get_slope() == TRIG_SLOPE_FALLING;
}

void scpi_be_trig_set_mode(int mode)
{
    scope_trigger_set_mode((trig_mode_t)mode);
    if (mode == TRIG_MODE_SINGLE && scope_acq_state() == ACQ_STATE_STOPPED) {
        scope_acq_start();   /* SINGLE arms immediately, like a bench scope */
    }
}

int scpi_be_trig_get_mode(void)
{
    return (int)scope_trigger_get_mode();
}

void scpi_be_trig_set_pos(uint32_t percent)
{
    scope_trigger_set_position(percent);
}

uint32_t scpi_be_trig_get_pos(void)
{
    return scope_trigger_get_position();
}

void scpi_be_trig_force(void)
{
    scope_trigger_force();
}

const uint16_t *scpi_be_wave_snapshot(size_t *n)
{
    if (!s_snap_pending) {
        scope_trigger_copy_frame(&s_snap);
    }
    s_snap_pending = false;
    *n = SCOPE_RECORD_LEN;
    return s_snap.samples;
}

int scpi_be_wave_preamble(char *buf, size_t len)
{
    scope_frame_t *f = &s_snap;
    scope_trigger_copy_frame(f);
    s_snap_pending = true;
    return snprintf(buf, len,
                    "FMT=U16,NPTS=%u,RATE=%lu,PRE=%lu,FRAME=%lu,TRIGD=%u,GAIN=%lu,"
                    "VPC=%.7g,MID=%.2f,VREF=%.3f",
                    (unsigned)SCOPE_RECORD_LEN, (unsigned long)f->rate_hz, (unsigned long)f->pre_samples,
                    (unsigned long)f->frame_count, f->triggered ? 1U : 0U,
                    (unsigned long)scope_pga_get_gain(), (double)scope_pga_volts_per_code(),
                    (double)scope_pga_mid_code(), (double)SCOPE_VREF_V);
}

bool scpi_be_fft_set_size(uint32_t n)
{
    return scope_dsp_init(n);
}

uint32_t scpi_be_fft_get_size(void)
{
    return scope_dsp_fft_len();
}

const float *scpi_be_fft(size_t *n_bins)
{
    s_snap_pending = false;
    scope_trigger_copy_frame(&s_snap);
    return scope_dsp_fft_dbfs(s_snap.samples, SCOPE_RECORD_LEN, n_bins);
}

void scpi_be_measure(scpi_meas_t *m)
{
    scope_meas_t r;
    s_snap_pending = false;
    scope_trigger_copy_frame(&s_snap);
    scope_dsp_measure(s_snap.samples, SCOPE_RECORD_LEN, (float)s_snap.rate_hz,
                      scope_pga_volts_per_code(), scope_pga_mid_code(), &r);
    m->vpp = r.vpp;
    m->vrms = r.vrms;
    m->vmean = r.vmean;
    m->vmin = r.vmin;
    m->vmax = r.vmax;
    m->freq_hz = r.freq_hz;
    m->fft_peak_hz = r.fft_peak_hz;
}

float scpi_be_cal_dac(float volts)
{
    return scope_cal_set_dc(volts);
}

uint32_t scpi_be_cal_tone(uint32_t hz)
{
    return scope_cal_set_tone(hz);
}

bool scpi_be_cal_zero(void)
{
    s_snap_pending = false;
    scope_trigger_copy_frame(&s_snap);
    if (s_snap.frame_count == 0U) {
        return false;
    }
    scope_pga_cal_zero(scope_dsp_mean_code(s_snap.samples, SCOPE_RECORD_LEN));
    return true;
}
