/**
 * @file    usbd_desc.h
 * @brief   USB device descriptors for the STM32Scope CDC VCP.
 */
#ifndef USBD_DESC_H
#define USBD_DESC_H

#include "usbd_def.h"

/* ST's VCP VID/PID: fine for development. Get your own (e.g. pid.codes) before
 * distributing devices. */
#define USBD_VID            0x0483U
#define USBD_PID            0x5740U
#define USBD_LANGID         0x0409U
#define USBD_MANUFACTURER   "STM32Scope"
#define USBD_PRODUCT        "STM32Scope DSO Rev1 (V2.1)"
#define USBD_CONFIG_STR     "CDC Config"
#define USBD_INTERFACE_STR  "CDC SCPI Interface"

extern USBD_DescriptorsTypeDef FS_Desc;

#endif /* USBD_DESC_H */
