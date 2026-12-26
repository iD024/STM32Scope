/**
 * @file    scope_pga.h
 * @brief   CH1 PGA (OPA1679 ch B, inverting, CD74HCT4052 feedback select) + calibration.
 *
 *   S1 (PB9) S0 (PB7)  Rf        nominal gain   1:1 full scale
 *      0        0      10.0 k       -1.00x        +/-2.0 V
 *      0        1      20.0 k       -2.00x        +/-1.0 V
 *      1        0      49.9 k       -4.99x        +/-0.4 V
 *      1        1     100.0 k      -10.00x        +/-0.2 V
 */
#ifndef SCOPE_PGA_H
#define SCOPE_PGA_H

#include <stdbool.h>
#include <stdint.h>

#define SCOPE_PGA_NUM_GAINS 4U

typedef struct {
    float gain;          /* measured |V_PGA / V_buffer| (includes 4052 Ron, resistor tolerance) */
    float mid_code;      /* ADC code with the input shorted (offset calibration)                 */
} scope_pga_cal_t;

void     scope_pga_init(void);

/** Select gain by its front-panel value 1, 2, 5 or 10. Returns false for any other value. */
bool     scope_pga_set_gain(uint32_t gain);
uint32_t scope_pga_get_gain(void);
uint32_t scope_pga_get_index(void);

/** Calibration table access (RAM only in Rev 1). */
const scope_pga_cal_t *scope_pga_get_cal(uint32_t index);
void     scope_pga_set_cal(uint32_t index, float gain, float mid_code);
/** Store the current mean ADC code as the zero offset of the active range. */
void     scope_pga_cal_zero(float mean_code);

/** Volts per ADC code and zero code of the active range, referred to the buffer input
 *  (i.e. the BNC in 1:1 mode; the host multiplies by its 10:1 attenuator factor). */
float    scope_pga_volts_per_code(void);
float    scope_pga_mid_code(void);
float    scope_pga_code_to_volts(float code);

#endif /* SCOPE_PGA_H */
