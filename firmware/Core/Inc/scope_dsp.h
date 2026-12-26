/**
 * @file    scope_dsp.h
 * @brief   CMSIS-DSP Hann-windowed real FFT (1024/2048/4096 points) and waveform metrics.
 */
#ifndef SCOPE_DSP_H
#define SCOPE_DSP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    float vpp;        /* peak-to-peak, volts at the buffer input */
    float vrms;       /* AC RMS (mean removed)                    */
    float vmean;      /* DC mean                                  */
    float vmin;
    float vmax;
    float freq_hz;    /* zero-crossing estimate, 0 if none        */
    float fft_peak_hz;/* strongest non-DC FFT bin (interpolated)  */
} scope_meas_t;

/** Select FFT length (1024, 2048 or 4096). Returns false for unsupported sizes. */
bool     scope_dsp_init(uint32_t fft_len);
uint32_t scope_dsp_fft_len(void);

/**
 * FFT of the first fft_len samples of a frame. Output: fft_len/2 bins in dBFS
 * (0 dBFS = full-scale sine at the ADC), bin spacing rate_hz / fft_len.
 * Returns a pointer to an internal buffer valid until the next call.
 */
const float *scope_dsp_fft_dbfs(const uint16_t *frame, size_t n, size_t *n_bins);

/** Measurements. volts_per_code / mid_code convert ADC codes to buffer-input volts. */
void scope_dsp_measure(const uint16_t *frame, size_t n, float rate_hz,
                       float volts_per_code, float mid_code, scope_meas_t *out);

/** Mean ADC code of a frame (used for CAL:ZERO). */
float scope_dsp_mean_code(const uint16_t *frame, size_t n);

#endif /* SCOPE_DSP_H */
