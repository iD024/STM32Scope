/**
 * @file    usbd_cdc_if.h
 * @brief   CDC VCP byte-stream interface used by the SCPI layer.
 */
#ifndef USBD_CDC_IF_H
#define USBD_CDC_IF_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "usbd_cdc.h"

extern USBD_CDC_ItfTypeDef USBD_Interface_fops_FS;

/** Pop up to max received bytes (non-blocking). */
size_t cdc_rx_read(uint8_t *dst, size_t max);

/**
 * Blocking write; returns false on timeout or when no host is attached.
 * The buffer only needs to stay valid until the call returns.
 */
bool cdc_write(const void *data, size_t len);

/** True once the host has configured the device and opened the port (DTR). */
bool cdc_connected(void);

#endif /* USBD_CDC_IF_H */
