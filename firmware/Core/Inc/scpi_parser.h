/**
 * @file    scpi_parser.h
 * @brief   Minimal SCPI parser for the USB CDC link (Rev 1 subset, Rev 2 compatible).
 *
 * Commands (case-insensitive, SCPI short/long keyword forms, ';' separates commands):
 *
 *   *IDN?                      -> STM32SCOPE,STM32G474,V2.1,FW1.0
 *   *RST | *CLS | *OPC?
 *   ACQ:START | ACQ:STOP
 *   ACQ:RATE <Hz>[k|M]         10 kHz .. 2 MHz (1 kHz floor)     ACQ:RATE?
 *   ACQ:STATE?                 -> STOPPED | ARMED | TRIGGERED
 *   CH1:GAIN <1|2|5|10>        PB7/PB9 PGA select                CH1:GAIN?
 *   TRIG:LEVEL <V>[mV]         DAC1_OUT1 (PA4), 0.13 .. 3.21 V    TRIG:LEVEL?
 *   TRIG:SLOPE <RISING|FALLING>                                   TRIG:SLOPE?
 *   TRIG:MODE <AUTO|NORMAL|SINGLE>                                TRIG:MODE?
 *   TRIG:POS <0..100>          pre-trigger percent               TRIG:POS?
 *   TRIG:FORCE
 *   WAVE:GET? [CH1]            -> #48192<4096 x uint16 LE><CRC16 LE>\n
 *   WAVE:PRE?                  -> key=value preamble of the latest frame
 *   FFT:SIZE <1024|2048|4096>                                     FFT:SIZE?
 *   FFT:GET? [CH1]             -> #<n><len><float32 LE dBFS bins><CRC16 LE>\n
 *   MEAS? [CH1]                -> VPP=..,VRMS=..,VMEAN=..,VMIN=..,VMAX=..,FREQ=..,FFTPEAK=..
 *   CAL:DAC <V>                DC level on DAC1_OUT2 (PA5)
 *   CAL:TONE <Hz|OFF>          sine test tone on PA5
 *   CAL:ZERO                   store current mean as zero offset (input shorted)
 *   SYST:ERR?                  -> <code>,"<message>"
 *
 * Any CH2:* header, or WAVE:GET? CH2, returns error -241 "Hardware missing" in Rev 1.
 * The CRC is CRC-16/CCITT-FALSE over the payload bytes only.
 */
#ifndef SCPI_PARSER_H
#define SCPI_PARSER_H

#include <stddef.h>
#include <stdint.h>

#define SCPI_LINE_MAX 128U

void scpi_init(void);
/** Feed received bytes; complete lines ('\n' or '\r') are executed immediately. */
void scpi_feed(const uint8_t *data, size_t len);
/** Execute one line (modified in place). */
void scpi_execute_line(char *line);

/** Push an error to the queue (also used by the backend). */
void scpi_push_error(int code);
/** Send an IEEE 488.2 definite-length block followed by CRC16 and '\n'. */
void scpi_send_block(const void *payload, size_t len);

#endif /* SCPI_PARSER_H */
