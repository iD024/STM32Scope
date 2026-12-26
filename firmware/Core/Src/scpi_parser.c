/**
 * @file    scpi_parser.c
 * @brief   Line-oriented SCPI parser. Hardware-independent: talks only to scpi_backend.h.
 */
#include "scpi_parser.h"

#include <ctype.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "crc16.h"
#include "scope_config.h"
#include "scpi_backend.h"

#define ERR_QUEUE_LEN 8U

typedef void (*scpi_fn)(const char *args);

typedef struct {
    const char *pattern;   /* SCPI keywords, upper case = short form */
    scpi_fn set;           /* command form (may be NULL) */
    scpi_fn query;         /* query form   (may be NULL) */
} scpi_cmd_t;

static char s_line[SCPI_LINE_MAX];
static size_t s_line_len;
static bool s_line_overflow;
static int s_errq[ERR_QUEUE_LEN];
static size_t s_err_head, s_err_count;

/* ------------------------------------------------------------------ output helpers */

static void reply(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

static void reply(const char *fmt, ...)
{
    char buf[192];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof(buf) - 1U, fmt, ap);
    va_end(ap);
    if (n < 0) {
        return;
    }
    if ((size_t)n > sizeof(buf) - 2U) {
        n = (int)(sizeof(buf) - 2U);
    }
    buf[n++] = '\n';
    scpi_be_write(buf, (size_t)n);
}

void scpi_send_block(const void *payload, size_t len)
{
    char hdr[16];
    char digits[12];
    int nd = snprintf(digits, sizeof(digits), "%u", (unsigned)len);
    int nh = snprintf(hdr, sizeof(hdr), "#%d%s", nd, digits);
    uint16_t crc = crc16(payload, len);
    uint8_t tail[3] = {(uint8_t)(crc & 0xFFU), (uint8_t)(crc >> 8), '\n'};

    scpi_be_write(hdr, (size_t)nh);
    if (len) {
        scpi_be_write(payload, len);
    }
    scpi_be_write(tail, sizeof(tail));
}

/* ------------------------------------------------------------------ error queue */

static const char *err_text(int code)
{
    switch (code) {
    case 0: return "No error";
    case -100: return "Command error";
    case -102: return "Syntax error";
    case -109: return "Missing parameter";
    case -113: return "Undefined header";
    case -222: return "Data out of range";
    case -224: return "Illegal parameter value";
    case -241: return "Hardware missing";
    case -350: return "Queue overflow";
    default: return "Execution error";
    }
}

void scpi_push_error(int code)
{
    if (s_err_count >= ERR_QUEUE_LEN) {
        s_errq[(s_err_head + ERR_QUEUE_LEN - 1U) % ERR_QUEUE_LEN] = -350;
        return;
    }
    s_errq[(s_err_head + s_err_count) % ERR_QUEUE_LEN] = code;
    s_err_count++;
}

static int pop_error(void)
{
    if (s_err_count == 0U) {
        return 0;
    }
    int e = s_errq[s_err_head];
    s_err_head = (s_err_head + 1U) % ERR_QUEUE_LEN;
    s_err_count--;
    return e;
}

/* ------------------------------------------------------------------ argument helpers */

static bool streq_ci(const char *a, const char *b)
{
    while (*a && *b) {
        if (toupper((unsigned char)*a) != toupper((unsigned char)*b)) {
            return false;
        }
        a++;
        b++;
    }
    return *a == *b;
}

static bool arg_missing(const char *args)
{
    if (args == NULL || *args == '\0') {
        scpi_push_error(-109);
        return true;
    }
    return false;
}

/** Parse a number with an optional engineering suffix (k, M, m) and optional unit text. */
static bool parse_number(const char *args, double *out)
{
    char *end = NULL;
    double v = strtod(args, &end);
    if (end == args) {
        return false;
    }
    while (*end == ' ') {
        end++;
    }
    if (*end == 'k' || *end == 'K') {
        v *= 1e3;
        end++;
    } else if (*end == 'M' && (end[1] == '\0' || toupper((unsigned char)end[1]) == 'H')) {
        v *= 1e6;     /* "1M", "1MHz" */
        end++;
    } else if ((*end == 'm' || *end == 'M') && toupper((unsigned char)end[1]) == 'V') {
        v *= 1e-3;    /* "500mV" */
        end++;
    }
    /* Allow trailing unit letters (Hz, V, %) */
    while (isalpha((unsigned char)*end) || *end == '%') {
        end++;
    }
    while (*end == ' ') {
        end++;
    }
    if (*end != '\0') {
        return false;
    }
    *out = v;
    return true;
}

static bool require_number(const char *args, double *out)
{
    if (arg_missing(args)) {
        return false;
    }
    if (!parse_number(args, out)) {
        scpi_push_error(-224);
        return false;
    }
    return true;
}

/** Channel argument: empty or CH1 is fine, CH2 is Rev 2 hardware. */
static bool channel_ok(const char *args)
{
    if (args == NULL || *args == '\0' || streq_ci(args, "CH1") || streq_ci(args, "CHAN1") ||
        streq_ci(args, "CHANNEL1")) {
        return true;
    }
    if (streq_ci(args, "CH2") || streq_ci(args, "CHAN2") || streq_ci(args, "CHANNEL2")) {
        scpi_push_error(-241);
        return false;
    }
    scpi_push_error(-224);
    return false;
}

/* ------------------------------------------------------------------ handlers */

static void q_idn(const char *a) { (void)a; reply("%s", SCOPE_IDN_STRING); }
static void c_rst(const char *a) { (void)a; scpi_be_reset(); }
static void c_cls(const char *a) { (void)a; s_err_count = 0; s_err_head = 0; }
static void q_opc(const char *a) { (void)a; reply("1"); }

static void c_acq_start(const char *a) { (void)a; scpi_be_acq_start(); }
static void c_acq_stop(const char *a) { (void)a; scpi_be_acq_stop(); }
static void q_acq_state(const char *a) { (void)a; reply("%s", scpi_be_acq_state()); }

static void c_acq_rate(const char *a)
{
    double v;
    if (!require_number(a, &v)) {
        return;
    }
    if (v < 1e3 || v > 2.0e6) {
        scpi_push_error(-222);
        return;
    }
    (void)scpi_be_acq_set_rate((uint32_t)(v + 0.5));
}
static void q_acq_rate(const char *a) { (void)a; reply("%lu", (unsigned long)scpi_be_acq_get_rate()); }

static void c_gain(const char *a)
{
    double v;
    if (!require_number(a, &v)) {
        return;
    }
    if (!scpi_be_set_gain((uint32_t)(v + 0.5))) {
        scpi_push_error(-224);
    }
}
static void q_gain(const char *a) { (void)a; reply("%lu", (unsigned long)scpi_be_get_gain()); }

static void c_trig_level(const char *a)
{
    double v;
    if (!require_number(a, &v)) {
        return;
    }
    if (v < 0.0 || v > 3.3) {
        scpi_push_error(-222);
        return;
    }
    (void)scpi_be_trig_set_level((float)v);
}
static void q_trig_level(const char *a) { (void)a; reply("%.4f", (double)scpi_be_trig_get_level()); }

static void c_trig_slope(const char *a)
{
    if (arg_missing(a)) {
        return;
    }
    if (streq_ci(a, "RISING") || streq_ci(a, "RIS") || streq_ci(a, "POS") || streq_ci(a, "POSITIVE")) {
        scpi_be_trig_set_slope(0);
    } else if (streq_ci(a, "FALLING") || streq_ci(a, "FALL") || streq_ci(a, "NEG") || streq_ci(a, "NEGATIVE")) {
        scpi_be_trig_set_slope(1);
    } else {
        scpi_push_error(-224);
    }
}
static void q_trig_slope(const char *a) { (void)a; reply("%s", scpi_be_trig_get_slope() ? "FALLING" : "RISING"); }

static void c_trig_mode(const char *a)
{
    if (arg_missing(a)) {
        return;
    }
    if (streq_ci(a, "AUTO")) {
        scpi_be_trig_set_mode(0);
    } else if (streq_ci(a, "NORMAL") || streq_ci(a, "NORM")) {
        scpi_be_trig_set_mode(1);
    } else if (streq_ci(a, "SINGLE") || streq_ci(a, "SING")) {
        scpi_be_trig_set_mode(2);
    } else {
        scpi_push_error(-224);
    }
}
static void q_trig_mode(const char *a)
{
    (void)a;
    static const char *const names[] = {"AUTO", "NORMAL", "SINGLE"};
    int m = scpi_be_trig_get_mode();
    reply("%s", (m >= 0 && m <= 2) ? names[m] : "AUTO");
}

static void c_trig_pos(const char *a)
{
    double v;
    if (!require_number(a, &v)) {
        return;
    }
    if (v < 0.0 || v > 100.0) {
        scpi_push_error(-222);
        return;
    }
    scpi_be_trig_set_pos((uint32_t)(v + 0.5));
}
static void q_trig_pos(const char *a) { (void)a; reply("%lu", (unsigned long)scpi_be_trig_get_pos()); }
static void c_trig_force(const char *a) { (void)a; scpi_be_trig_force(); }

static void q_wave_get(const char *a)
{
    if (!channel_ok(a)) {
        return;
    }
    size_t n = 0;
    const uint16_t *data = scpi_be_wave_snapshot(&n);
    scpi_send_block(data, n * sizeof(uint16_t));   /* Cortex-M is little-endian */
}

static void q_wave_pre(const char *a)
{
    (void)a;
    char buf[192];
    int n = scpi_be_wave_preamble(buf, sizeof(buf));
    if (n > 0) {
        reply("%s", buf);
    }
}

static void c_fft_size(const char *a)
{
    double v;
    if (!require_number(a, &v)) {
        return;
    }
    if (!scpi_be_fft_set_size((uint32_t)(v + 0.5))) {
        scpi_push_error(-224);
    }
}
static void q_fft_size(const char *a) { (void)a; reply("%lu", (unsigned long)scpi_be_fft_get_size()); }

static void q_fft_get(const char *a)
{
    if (!channel_ok(a)) {
        return;
    }
    size_t bins = 0;
    const float *db = scpi_be_fft(&bins);
    scpi_send_block(db, bins * sizeof(float));
}

static void q_meas(const char *a)
{
    if (!channel_ok(a)) {
        return;
    }
    scpi_meas_t m;
    scpi_be_measure(&m);
    reply("VPP=%.5g,VRMS=%.5g,VMEAN=%.5g,VMIN=%.5g,VMAX=%.5g,FREQ=%.6g,FFTPEAK=%.6g",
          (double)m.vpp, (double)m.vrms, (double)m.vmean, (double)m.vmin, (double)m.vmax,
          (double)m.freq_hz, (double)m.fft_peak_hz);
}

static void c_cal_dac(const char *a)
{
    double v;
    if (!require_number(a, &v)) {
        return;
    }
    if (v < 0.0 || v > 3.3) {
        scpi_push_error(-222);
        return;
    }
    (void)scpi_be_cal_dac((float)v);
}

static void c_cal_tone(const char *a)
{
    if (arg_missing(a)) {
        return;
    }
    if (streq_ci(a, "OFF") || streq_ci(a, "0")) {
        (void)scpi_be_cal_tone(0);
        return;
    }
    double v;
    if (!parse_number(a, &v)) {
        scpi_push_error(-224);
        return;
    }
    if (v < 10.0 || v > 15000.0) {
        scpi_push_error(-222);
        return;
    }
    (void)scpi_be_cal_tone((uint32_t)(v + 0.5));
}

static void c_cal_zero(const char *a)
{
    (void)a;
    if (!scpi_be_cal_zero()) {
        scpi_push_error(-200);
    }
}

static void q_syst_err(const char *a)
{
    (void)a;
    int e = pop_error();
    reply("%d,\"%s\"", e, err_text(e));
}

static const scpi_cmd_t k_cmds[] = {
    {"*IDN", NULL, q_idn},
    {"*RST", c_rst, NULL},
    {"*CLS", c_cls, NULL},
    {"*OPC", NULL, q_opc},
    {"ACQuire:STARt", c_acq_start, NULL},
    {"ACQuire:STOP", c_acq_stop, NULL},
    {"ACQuire:RATE", c_acq_rate, q_acq_rate},
    {"ACQuire:STATe", NULL, q_acq_state},
    {"CH1:GAIN", c_gain, q_gain},
    {"TRIGger:LEVel", c_trig_level, q_trig_level},
    {"TRIGger:SLOPe", c_trig_slope, q_trig_slope},
    {"TRIGger:MODE", c_trig_mode, q_trig_mode},
    {"TRIGger:POSition", c_trig_pos, q_trig_pos},
    {"TRIGger:FORCe", c_trig_force, NULL},
    {"WAVEform:GET", NULL, q_wave_get},
    {"WAVEform:PREamble", NULL, q_wave_pre},
    {"FFT:SIZE", c_fft_size, q_fft_size},
    {"FFT:GET", NULL, q_fft_get},
    {"MEASure", NULL, q_meas},
    {"CALibration:DAC", c_cal_dac, NULL},
    {"CALibration:TONE", c_cal_tone, NULL},
    {"CALibration:ZERO", c_cal_zero, NULL},
    {"SYSTem:ERRor", NULL, q_syst_err},
};

/* ------------------------------------------------------------------ matching */

/** Does one input keyword (len n) match a pattern keyword (len pn)? */
static bool kw_match(const char *pat, size_t pn, const char *in, size_t n)
{
    size_t short_len = 0;
    while (short_len < pn && !islower((unsigned char)pat[short_len])) {
        short_len++;
    }
    if (n != short_len && n != pn) {
        return false;
    }
    for (size_t i = 0; i < n; i++) {
        if (toupper((unsigned char)pat[i]) != toupper((unsigned char)in[i])) {
            return false;
        }
    }
    return true;
}

static bool header_match(const char *pattern, const char *hdr)
{
    const char *p = pattern;
    const char *h = hdr;
    for (;;) {
        const char *pe = strchr(p, ':');
        const char *he = strchr(h, ':');
        size_t pn = pe ? (size_t)(pe - p) : strlen(p);
        size_t hn = he ? (size_t)(he - h) : strlen(h);
        if (!kw_match(p, pn, h, hn)) {
            return false;
        }
        if (!pe && !he) {
            return true;
        }
        if (!pe || !he) {
            return false;
        }
        p = pe + 1;
        h = he + 1;
    }
}

static char *trim(char *s)
{
    while (*s == ' ' || *s == '\t') {
        s++;
    }
    size_t n = strlen(s);
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '\r' || s[n - 1] == '\n')) {
        s[--n] = '\0';
    }
    return s;
}

static void execute_one(char *cmd)
{
    cmd = trim(cmd);
    if (*cmd == '\0') {
        return;
    }
    if (*cmd == ':') {
        cmd++;
    }

    char *args = cmd;
    while (*args && *args != ' ' && *args != '\t') {
        args++;
    }
    if (*args) {
        *args++ = '\0';
    }
    args = trim(args);

    size_t hl = strlen(cmd);
    bool query = (hl > 0U && cmd[hl - 1U] == '?');
    if (query) {
        cmd[hl - 1U] = '\0';
    }

    /* Rev 2 channel: recognised but not populated. */
    if (toupper((unsigned char)cmd[0]) == 'C' && toupper((unsigned char)cmd[1]) == 'H' && cmd[2] == '2') {
        scpi_push_error(-241);
        return;
    }

    for (size_t i = 0; i < sizeof(k_cmds) / sizeof(k_cmds[0]); i++) {
        if (header_match(k_cmds[i].pattern, cmd)) {
            scpi_fn fn = query ? k_cmds[i].query : k_cmds[i].set;
            if (fn == NULL) {
                scpi_push_error(query ? -113 : -100);
                return;
            }
            fn(args);
            return;
        }
    }
    scpi_push_error(-113);
}

/* ------------------------------------------------------------------ public */

void scpi_init(void)
{
    s_line_len = 0;
    s_line_overflow = false;
    s_err_head = 0;
    s_err_count = 0;
}

void scpi_execute_line(char *line)
{
    char *save = line;
    for (char *p = line;; p++) {
        if (*p == ';' || *p == '\0') {
            bool end = (*p == '\0');
            *p = '\0';
            execute_one(save);
            if (end) {
                break;
            }
            save = p + 1;
        }
    }
}

void scpi_feed(const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        char c = (char)data[i];
        if (c == '\n' || c == '\r') {
            if (s_line_overflow) {
                scpi_push_error(-102);
            } else if (s_line_len) {
                s_line[s_line_len] = '\0';
                scpi_execute_line(s_line);
            }
            s_line_len = 0;
            s_line_overflow = false;
        } else if (s_line_len < SCPI_LINE_MAX - 1U) {
            s_line[s_line_len++] = c;
        } else {
            s_line_overflow = true;
        }
    }
}
