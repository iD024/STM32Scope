/**
 * @file    crc16.c
 * @brief   CRC-16/CCITT-FALSE, nibble-table implementation (32 bytes of table).
 */
#include "crc16.h"

static const uint16_t k_nibble[16] = {
    0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
    0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF,
};

uint16_t crc16_update(uint16_t crc, const void *data, size_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    while (len--) {
        crc = (uint16_t)((crc << 4) ^ k_nibble[((crc >> 12) ^ (*p >> 4)) & 0x0FU]);
        crc = (uint16_t)((crc << 4) ^ k_nibble[((crc >> 12) ^ (*p & 0x0FU)) & 0x0FU]);
        p++;
    }
    return crc;
}
