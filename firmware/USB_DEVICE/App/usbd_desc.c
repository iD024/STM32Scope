/**
 * @file    usbd_desc.c
 * @brief   Device, language and string descriptors. The serial number is derived from
 *          the STM32 96-bit unique ID so several scopes can be told apart on one host.
 */
#include "usbd_desc.h"

#include "usbd_conf.h"
#include "usbd_core.h"

#define USB_SIZ_STRING_SERIAL 0x1AU

static uint8_t *dev_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *langid_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *manufacturer_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *product_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *serial_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *config_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *interface_desc(USBD_SpeedTypeDef speed, uint16_t *length);

USBD_DescriptorsTypeDef FS_Desc = {
    dev_desc, langid_desc, manufacturer_desc, product_desc, serial_desc, config_desc, interface_desc,
};

__ALIGN_BEGIN static uint8_t s_dev_desc[USB_LEN_DEV_DESC] __ALIGN_END = {
    0x12,                       /* bLength */
    USB_DESC_TYPE_DEVICE,       /* bDescriptorType */
    0x00, 0x02,                 /* bcdUSB 2.00 */
    0x02,                       /* bDeviceClass: CDC */
    0x02,                       /* bDeviceSubClass */
    0x00,                       /* bDeviceProtocol */
    USB_MAX_EP0_SIZE,           /* bMaxPacketSize */
    LOBYTE(USBD_VID), HIBYTE(USBD_VID),
    LOBYTE(USBD_PID), HIBYTE(USBD_PID),
    0x00, 0x02,                 /* bcdDevice 2.00 */
    USBD_IDX_MFC_STR,
    USBD_IDX_PRODUCT_STR,
    USBD_IDX_SERIAL_STR,
    USBD_MAX_NUM_CONFIGURATION,
};

__ALIGN_BEGIN static uint8_t s_langid[USB_LEN_LANGID_STR_DESC] __ALIGN_END = {
    USB_LEN_LANGID_STR_DESC, USB_DESC_TYPE_STRING, LOBYTE(USBD_LANGID), HIBYTE(USBD_LANGID),
};

__ALIGN_BEGIN static uint8_t s_serial[USB_SIZ_STRING_SERIAL] __ALIGN_END = {
    USB_SIZ_STRING_SERIAL, USB_DESC_TYPE_STRING,
};

__ALIGN_BEGIN static uint8_t s_str[USBD_MAX_STR_DESC_SIZ] __ALIGN_END;

static void int_to_unicode(uint32_t value, uint8_t *pbuf, uint8_t len)
{
    for (uint8_t idx = 0; idx < len; idx++) {
        uint8_t nib = (uint8_t)(value >> 28);
        pbuf[2U * idx] = (nib < 0xAU) ? (uint8_t)(nib + '0') : (uint8_t)(nib + 'A' - 10U);
        pbuf[2U * idx + 1U] = 0;
        value <<= 4;
    }
}

static uint8_t *dev_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    *length = sizeof(s_dev_desc);
    return s_dev_desc;
}

static uint8_t *langid_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    *length = sizeof(s_langid);
    return s_langid;
}

static uint8_t *manufacturer_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    USBD_GetString((uint8_t *)USBD_MANUFACTURER, s_str, length);
    return s_str;
}

static uint8_t *product_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    USBD_GetString((uint8_t *)USBD_PRODUCT, s_str, length);
    return s_str;
}

static uint8_t *serial_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    uint32_t d0 = *(const uint32_t *)(UID_BASE);
    uint32_t d1 = *(const uint32_t *)(UID_BASE + 4U);
    uint32_t d2 = *(const uint32_t *)(UID_BASE + 8U);
    d0 += d2;
    int_to_unicode(d0, &s_serial[2], 8);
    int_to_unicode(d1, &s_serial[18], 4);
    *length = USB_SIZ_STRING_SERIAL;
    return s_serial;
}

static uint8_t *config_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    USBD_GetString((uint8_t *)USBD_CONFIG_STR, s_str, length);
    return s_str;
}

static uint8_t *interface_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    USBD_GetString((uint8_t *)USBD_INTERFACE_STR, s_str, length);
    return s_str;
}
