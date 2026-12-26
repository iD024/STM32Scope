/**
 * @file    crc16.h
 * @brief   CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, xorout 0).
 *          Check value: crc16("123456789") == 0x29B1. Mirrored in
 *          software/stm32scope_gui/serial_driver.py.
 */
#ifndef CRC16_H
#define CRC16_H

#include <stddef.h>
#include <stdint.h>

#define CRC16_INIT 0xFFFFU

uint16_t crc16_update(uint16_t crc, const void *data, size_t len);

static inline uint16_t crc16(const void *data, size_t len)
{
    return crc16_update(CRC16_INIT, data, len);
}

#endif /* CRC16_H */
