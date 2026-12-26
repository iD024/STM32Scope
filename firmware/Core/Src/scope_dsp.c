/**
 * @file    scope_dsp.c
 * @brief   CMSIS-DSP spectrum and time-domain metrics.
 *
 * The FFT working buffers (2 x 16 KiB of float) live in CCM SRAM: the CPU reaches it with
 * zero wait states and the DMA never needs it, which keeps SRAM1/2 free for DMA buffers.
 */
#include "scope_dsp.h"

#include <math.h>
#include <string.h>

#include "arm_math.h"
#include "scope_config.h"

#define CCMRAM __attribute__((section(".ccmram")))

/* CCM (32 KiB) holds exactly the FFT input and output; the window lives in SRAM1.
 * The magnitude spectrum is written back into s_in once the FFT has consumed it. */
static float s_in[SCOPE_FFT_MAX_LEN] CCMRAM;
static float s_out[SCOPE_FFT_MAX_LEN] CCMRAM;
static float s_window[SCOPE_FFT_MAX_LEN];
static float *const s_mag = s_in;

static arm_rfft_fast_instance_f32 s_rfft;
static uint32_t s_len;

bool scope_dsp_init(uint32_t fft_len)
{
    if (fft_len != 1024U && fft_len != 2048U && fft_len != 4096U) {
        return false;
    }
    if (arm_rfft_fast_init_f32(&s_rfft, (uint16_t)fft_len) != ARM_MATH_SUCCESS) {
        return false;
    }
    for (uint32_t i = 0; i < fft_len; i++) {
        s_window[i] = 0.5f - 0.5f * arm_cos_f32(2.0f * PI * (float)i / (float)fft_len);
    }
    s_len = fft_len;
    return true;
}

uint32_t scope_dsp_fft_len(void)
{
    return s_len;
}

float scope_dsp_mean_code(const uint16_t *frame, size_t n)
{
    uint32_t acc = 0;
    for (size_t i = 0; i < n; i++) {
        acc += frame[i];
    }
    return n ? (float)acc / (float)n : 0.0f;
}

const float *scope_dsp_fft_dbfs(const uint16_t *frame, size_t n, size_t *n_bins)
{
    uint32_t len = s_len;
    if (n < len) {
        *n_bins = 0;
        return s_mag;
    }

    float mean = scope_dsp_mean_code(frame, len);
    for (uint32_t i = 0; i < len; i++) {
        s_in[i] = ((float)frame[i] - mean) * s_window[i];
    }
    arm_rfft_fast_f32(&s_rfft, s_in, s_out, 0);

    /* s_out = [DC, Nyquist, re1, im1, re2, im2, ...] */
    s_mag[0] = fabsf(s_out[0]);
    arm_cmplx_mag_f32(&s_out[2], &s_mag[1], len / 2U - 1U);

    /* Full-scale sine (2047.5 codes peak) through a Hann window peaks at A*N/4. */
    const float ref = 2047.5f * (float)len * 0.25f;
    for (uint32_t k = 0; k < len / 2U; k++) {
        float m = s_mag[k] / ref;
        s_mag[k] = 20.0f * log10f(m > 1e-9f ? m : 1e-9f);
    }
    *n_bins = len / 2U;
    return s_mag;
}

static float zero_cross_freq(const uint16_t *x, size_t n, float mean, float hyst, float rate_hz)
{
    enum { UNKNOWN, LOW, HIGH } state = UNKNOWN;
    float cand = -1.0f, first = -1.0f, last = -1.0f;
    uint32_t count = 0;

    for (size_t i = 1; i < n; i++) {
        float a = (float)x[i - 1];
        float b = (float)x[i];
        if (b < mean - hyst) {
            state = LOW;
            cand = -1.0f;
        } else if (state == LOW) {
            if (a < mean && b >= mean) {
                cand = (float)(i - 1) + (mean - a) / (b - a);
            }
            if (b > mean + hyst && cand >= 0.0f) {
                state = HIGH;
                if (first < 0.0f) {
                    first = cand;
                }
                last = cand;
                count++;
            }
        }
    }
    if (count < 2U || last <= first) {
        return 0.0f;
    }
    return (float)(count - 1U) * rate_hz / (last - first);
}

void scope_dsp_measure(const uint16_t *frame, size_t n, float rate_hz,
                       float volts_per_code, float mid_code, scope_meas_t *out)
{
    memset(out, 0, sizeof(*out));
    if (n == 0U) {
        return;
    }

    uint16_t mn = 0xFFFFU, mx = 0U;
    uint64_t acc = 0, acc2 = 0;
    for (size_t i = 0; i < n; i++) {
        uint16_t v = frame[i];
        mn = v < mn ? v : mn;
        mx = v > mx ? v : mx;
        acc += v;
        acc2 += (uint64_t)v * v;
    }
    float mean = (float)acc / (float)n;
    float var = (float)acc2 / (float)n - mean * mean;
    if (var < 0.0f) {
        var = 0.0f;
    }

    out->vmean = (mean - mid_code) * volts_per_code;
    out->vmin = ((float)mn - mid_code) * volts_per_code;
    out->vmax = ((float)mx - mid_code) * volts_per_code;
    out->vpp = (float)(mx - mn) * volts_per_code;
    out->vrms = sqrtf(var) * volts_per_code;

    float pp = (float)(mx - mn);
    float hyst = pp * 0.05f > 4.0f ? pp * 0.05f : 4.0f;
    out->freq_hz = (pp > 16.0f) ? zero_cross_freq(frame, n, mean, hyst, rate_hz) : 0.0f;

    /* Spectral peak with parabolic interpolation on the dB bins. */
    size_t bins = 0;
    const float *db = scope_dsp_fft_dbfs(frame, n, &bins);
    if (bins > 8U) {
        size_t k = 3U;   /* skip DC and Hann leakage of the mean */
        for (size_t i = 4U; i < bins - 1U; i++) {
            if (db[i] > db[k]) {
                k = i;
            }
        }
        float a = db[k - 1U], b = db[k], c = db[k + 1U];
        float den = a - 2.0f * b + c;
        float delta = (fabsf(den) > 1e-9f) ? 0.5f * (a - c) / den : 0.0f;
        out->fft_peak_hz = ((float)k + delta) * rate_hz / (float)s_len;
    }
}
