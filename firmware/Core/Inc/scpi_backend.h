/**
 * @file    scpi_backend.h
 * @brief   Hardware-facing functions the SCPI parser calls. Implemented by scope_app.c on
 *          the target and by firmware/tests/test_scpi.c on the host, so the parser can be
 *          unit-tested without hardware.
 */
#ifndef SCPI_BACKEND_H
#define SCPI_BACKEND_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    float vpp, vrms, vmean, vmin, vmax, freq_hz, fft_peak_hz;
} scpi_meas_t;

/* Transport */
void            scpi_be_write(const void *data, size_t len);

/* Acquisition */
void            scpi_be_reset(void);
void            scpi_be_acq_start(void);
void            scpi_be_acq_stop(void);
uint32_t        scpi_be_acq_set_rate(uint32_t hz);
uint32_t        scpi_be_acq_get_rate(void);
const char     *scpi_be_acq_state(void);

/* Channel 1 */
bool            scpi_be_set_gain(uint32_t gain);
uint32_t        scpi_be_get_gain(void);

/* Trigger: slope 0 = rising, 1 = falling; mode 0 = AUTO, 1 = NORMAL, 2 = SINGLE */
float           scpi_be_trig_set_level(float volts);
float           scpi_be_trig_get_level(void);
void            scpi_be_trig_set_slope(int slope);
int             scpi_be_trig_get_slope(void);
void            scpi_be_trig_set_mode(int mode);
int             scpi_be_trig_get_mode(void);
void            scpi_be_trig_set_pos(uint32_t percent);
uint32_t        scpi_be_trig_get_pos(void);
void            scpi_be_trig_force(void);

/* Data */
const uint16_t *scpi_be_wave_snapshot(size_t *n);
int             scpi_be_wave_preamble(char *buf, size_t len);
bool            scpi_be_fft_set_size(uint32_t n);
uint32_t        scpi_be_fft_get_size(void);
const float    *scpi_be_fft(size_t *n_bins);
void            scpi_be_measure(scpi_meas_t *m);

/* Calibration outputs */
float           scpi_be_cal_dac(float volts);
uint32_t        scpi_be_cal_tone(uint32_t hz);
bool            scpi_be_cal_zero(void);

#endif /* SCPI_BACKEND_H */
