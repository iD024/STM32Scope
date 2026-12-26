/**
 * @file    usb_device.h
 * @brief   USB device (CDC VCP on PA11/PA12) bring-up.
 */
#ifndef USB_DEVICE_H
#define USB_DEVICE_H

#include "usbd_def.h"

extern USBD_HandleTypeDef hUsbDeviceFS;

void MX_USB_Device_Init(void);

#endif /* USB_DEVICE_H */
