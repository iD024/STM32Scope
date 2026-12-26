/**
 * Host unit test for the hardware-independent SCPI parser and CRC16.
 *   make -C firmware/tests
 */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "crc16.h"
#include "scpi_backend.h"
#include "scpi_parser.h"

/* ------------------------------------------------------------------ mock backend */

static unsigned char out[65536];
static size_t out_len;
static uint32_t rate = 1000000, gain = 1, pos = 50, fft = 4096, tone;
static float level = 1.6705f, caldac;
static int slope, mode, started, stopped, forced, resets;
static uint16_t wave[4096];
static float bins[2048];

void scpi_be_write(const void *d, size_t n) { memcpy(out + out_len, d, n); out_len += n; }
void scpi_be_reset(void) { resets++; }
void scpi_be_acq_start(void) { started++; }
void scpi_be_acq_stop(void) { stopped++; }
uint32_t scpi_be_acq_set_rate(uint32_t hz) { rate = hz; return hz; }
uint32_t scpi_be_acq_get_rate(void) { return rate; }
const char *scpi_be_acq_state(void) { return "ARMED"; }
bool scpi_be_set_gain(uint32_t g) { if (g == 1 || g == 2 || g == 5 || g == 10) { gain = g; return true; } return false; }
uint32_t scpi_be_get_gain(void) { return gain; }
float scpi_be_trig_set_level(float v) { level = v; return v; }
float scpi_be_trig_get_level(void) { return level; }
void scpi_be_trig_set_slope(int s) { slope = s; }
int scpi_be_trig_get_slope(void) { return slope; }
void scpi_be_trig_set_mode(int m) { mode = m; }
int scpi_be_trig_get_mode(void) { return mode; }
void scpi_be_trig_set_pos(uint32_t p) { pos = p; }
uint32_t scpi_be_trig_get_pos(void) { return pos; }
void scpi_be_trig_force(void) { forced++; }
const uint16_t *scpi_be_wave_snapshot(size_t *n) { *n = 4096; return wave; }
int scpi_be_wave_preamble(char *b, size_t l) { return snprintf(b, l, "FMT=U16,NPTS=4096,RATE=%u", (unsigned)rate); }
bool scpi_be_fft_set_size(uint32_t n) { if (n == 1024 || n == 2048 || n == 4096) { fft = n; return true; } return false; }
uint32_t scpi_be_fft_get_size(void) { return fft; }
const float *scpi_be_fft(size_t *n) { *n = fft / 2; return bins; }
void scpi_be_measure(scpi_meas_t *m) { memset(m, 0, sizeof(*m)); m->vpp = 1.5f; m->freq_hz = 1000.0f; }
float scpi_be_cal_dac(float v) { caldac = v; return v; }
uint32_t scpi_be_cal_tone(uint32_t hz) { tone = hz; return hz; }
bool scpi_be_cal_zero(void) { return true; }

/* ------------------------------------------------------------------ helpers */

static int failures;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

static const char *cmd(const char *line)
{
    out_len = 0;
    scpi_feed((const uint8_t *)line, strlen(line));
    scpi_feed((const uint8_t *)"\n", 1);
    out[out_len] = 0;
    return (const char *)out;
}

static int next_error(void)
{
    const char *r = cmd("SYST:ERR?");
    return atoi(r);
}

int main(void)
{
    scpi_init();

    /* CRC-16/CCITT-FALSE check value */
    CHECK(crc16("123456789", 9) == 0x29B1);

    CHECK(strcmp(cmd("*IDN?"), "STM32SCOPE,STM32G474,V2.1,FW1.0\n") == 0);
    CHECK(strcmp(cmd("*idn?"), "STM32SCOPE,STM32G474,V2.1,FW1.0\n") == 0);

    cmd("ACQ:START"); CHECK(started == 1);
    cmd("acquire:stop"); CHECK(stopped == 1);
    cmd("ACQ:RATE 250000"); CHECK(rate == 250000);
    cmd("ACQ:RATE 2MHz"); CHECK(rate == 2000000);
    cmd("ACQ:RATE 500k"); CHECK(rate == 500000);
    CHECK(strcmp(cmd("ACQ:RATE?"), "500000\n") == 0);
    cmd("ACQ:RATE 5000000"); CHECK(next_error() == -222);
    CHECK(strcmp(cmd("ACQ:STATE?"), "ARMED\n") == 0);

    cmd("CH1:GAIN 5"); CHECK(gain == 5);
    cmd("CH1:GAIN 3"); CHECK(next_error() == -224); CHECK(gain == 5);
    CHECK(strcmp(cmd("CH1:GAIN?"), "5\n") == 0);
    cmd("CH2:GAIN 2"); CHECK(next_error() == -241);

    cmd("TRIG:LEVEL 2.5"); CHECK(level > 2.49f && level < 2.51f);
    cmd("TRIG:LEV 800mV"); CHECK(level > 0.79f && level < 0.81f);
    cmd("TRIG:SLOPE FALLING"); CHECK(slope == 1);
    CHECK(strcmp(cmd("TRIG:SLOPE?"), "FALLING\n") == 0);
    cmd("TRIG:MODE SINGLE"); CHECK(mode == 2);
    CHECK(strcmp(cmd("TRIG:MODE?"), "SINGLE\n") == 0);
    cmd("TRIG:MODE BOGUS"); CHECK(next_error() == -224);
    cmd("TRIG:POS 25"); CHECK(pos == 25);
    cmd("TRIG:FORCE"); CHECK(forced == 1);

    /* Binary block: #48192 + 8192 bytes + CRC LE + \n */
    for (int i = 0; i < 4096; i++) wave[i] = (uint16_t)(i & 0xFFF);
    cmd("WAVE:GET? CH1");
    CHECK(out_len == 6 + 8192 + 3);
    CHECK(memcmp(out, "#48192", 6) == 0);
    uint16_t crc = crc16(out + 6, 8192);
    CHECK(out[6 + 8192] == (crc & 0xFF) && out[6 + 8193] == (crc >> 8));
    CHECK(out_len > 0 && out[out_len - 1] == '\n');
    CHECK(memcmp(out + 6, wave, 8192) == 0);
    cmd("WAVE:GET? CH2"); CHECK(out_len == 0); CHECK(next_error() == -241);
    CHECK(strncmp(cmd("WAVE:PRE?"), "FMT=U16,NPTS=4096", 17) == 0);

    cmd("FFT:SIZE 1024"); CHECK(fft == 1024);
    cmd("FFT:GET?");
    CHECK(memcmp(out, "#42048", 6) == 0 && out_len == 6 + 2048 + 3);
    cmd("FFT:SIZE 1000"); CHECK(next_error() == -224);

    CHECK(strncmp(cmd("MEAS? CH1"), "VPP=1.5,", 8) == 0);

    cmd("CAL:DAC 1.25"); CHECK(caldac > 1.24f && caldac < 1.26f);
    cmd("CAL:TONE 1kHz"); CHECK(tone == 1000);
    cmd("CAL:TONE OFF"); CHECK(tone == 0);

    /* Compound line, unknown header, query-only misuse, empty queue */
    cmd("CH1:GAIN 2;TRIG:POS 75"); CHECK(gain == 2 && pos == 75);
    cmd("FOO:BAR"); CHECK(next_error() == -113);
    cmd("*IDN"); CHECK(next_error() == -100);
    cmd("TRIG:LEVEL"); CHECK(next_error() == -109);
    CHECK(strcmp(cmd("SYST:ERR?"), "0,\"No error\"\n") == 0);

    /* Over-long line is rejected, parser recovers */
    char longline[300];
    memset(longline, 'A', sizeof(longline) - 1); longline[sizeof(longline) - 1] = 0;
    cmd(longline); CHECK(next_error() == -102);
    CHECK(strncmp(cmd("*IDN?"), "STM32SCOPE", 10) == 0);

    if (failures) {
        printf("%d check(s) FAILED\n", failures);
        return 1;
    }
    printf("test_scpi: all checks passed\n");
    return 0;
}
