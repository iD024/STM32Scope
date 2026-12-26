/**
 * @file    usbd_cdc_if.c
 * @brief   CDC VCP callbacks, receive ring buffer and blocking transmit.
 */
#include "usbd_cdc_if.h"

#include <string.h>

#include "main.h"
#include "usb_device.h"

#define CDC_RX_RING   1024U          /* power of two */
#define CDC_TX_TIMEOUT_BASE_MS 100U

static uint8_t s_rx_packet[CDC_DATA_FS_MAX_PACKET_SIZE];
static uint8_t s_rx_ring[CDC_RX_RING];
static volatile uint32_t s_rx_head;   /* written in USB IRQ */
static volatile uint32_t s_rx_tail;   /* read in main loop  */
static volatile bool s_dtr;
static bool s_tx_stalled;

static USBD_CDC_LineCodingTypeDef s_line_coding = {115200, 0x00, 0x00, 0x08};

static int8_t cdc_init(void);
static int8_t cdc_deinit(void);
static int8_t cdc_control(uint8_t cmd, uint8_t *pbuf, uint16_t length);
static int8_t cdc_receive(uint8_t *buf, uint32_t *len);
static int8_t cdc_tx_cplt(uint8_t *buf, uint32_t *len, uint8_t epnum);

USBD_CDC_ItfTypeDef USBD_Interface_fops_FS = {cdc_init, cdc_deinit, cdc_control, cdc_receive, cdc_tx_cplt};

static int8_t cdc_init(void)
{
    USBD_CDC_SetTxBuffer(&hUsbDeviceFS, NULL, 0);
    USBD_CDC_SetRxBuffer(&hUsbDeviceFS, s_rx_packet);
    s_tx_stalled = false;
    return (int8_t)USBD_OK;
}

static int8_t cdc_deinit(void)
{
    s_dtr = false;
    return (int8_t)USBD_OK;
}

static int8_t cdc_control(uint8_t cmd, uint8_t *pbuf, uint16_t length)
{
    (void)length;
    switch (cmd) {
    case CDC_SET_LINE_CODING:   /* baud rate is meaningless on USB; just remember it */
        s_line_coding.bitrate = (uint32_t)pbuf[0] | ((uint32_t)pbuf[1] << 8) | ((uint32_t)pbuf[2] << 16) |
                                ((uint32_t)pbuf[3] << 24);
        s_line_coding.format = pbuf[4];
        s_line_coding.paritytype = pbuf[5];
        s_line_coding.datatype = pbuf[6];
        break;
    case CDC_GET_LINE_CODING:
        pbuf[0] = (uint8_t)(s_line_coding.bitrate);
        pbuf[1] = (uint8_t)(s_line_coding.bitrate >> 8);
        pbuf[2] = (uint8_t)(s_line_coding.bitrate >> 16);
        pbuf[3] = (uint8_t)(s_line_coding.bitrate >> 24);
        pbuf[4] = s_line_coding.format;
        pbuf[5] = s_line_coding.paritytype;
        pbuf[6] = s_line_coding.datatype;
        break;
    case CDC_SET_CONTROL_LINE_STATE: {
        const USBD_SetupReqTypedef *req = (const USBD_SetupReqTypedef *)pbuf;
        s_dtr = (req->wValue & 0x0001U) != 0U;
        s_tx_stalled = false;      /* port (re)opened: allow writes again */
        break;
    }
    default:
        break;
    }
    return (int8_t)USBD_OK;
}

static int8_t cdc_receive(uint8_t *buf, uint32_t *len)
{
    uint32_t head = s_rx_head;
    for (uint32_t i = 0; i < *len; i++) {
        uint32_t next = (head + 1U) & (CDC_RX_RING - 1U);
        if (next == s_rx_tail) {
            break;                 /* ring full: drop the rest (SCPI lines are short) */
        }
        s_rx_ring[head] = buf[i];
        head = next;
    }
    s_rx_head = head;
    USBD_CDC_SetRxBuffer(&hUsbDeviceFS, s_rx_packet);
    USBD_CDC_ReceivePacket(&hUsbDeviceFS);
    return (int8_t)USBD_OK;
}

static int8_t cdc_tx_cplt(uint8_t *buf, uint32_t *len, uint8_t epnum)
{
    (void)buf;
    (void)len;
    (void)epnum;
    return (int8_t)USBD_OK;
}

size_t cdc_rx_read(uint8_t *dst, size_t max)
{
    size_t n = 0;
    uint32_t tail = s_rx_tail;
    while (n < max && tail != s_rx_head) {
        dst[n++] = s_rx_ring[tail];
        tail = (tail + 1U) & (CDC_RX_RING - 1U);
    }
    s_rx_tail = tail;
    return n;
}

bool cdc_connected(void)
{
    return hUsbDeviceFS.dev_state == USBD_STATE_CONFIGURED && s_dtr;
}

static bool wait_tx_idle(USBD_CDC_HandleTypeDef *hcdc, uint32_t timeout_ms)
{
    uint32_t t0 = HAL_GetTick();
    while (hcdc->TxState != 0U) {
        if (hUsbDeviceFS.dev_state != USBD_STATE_CONFIGURED || (HAL_GetTick() - t0) > timeout_ms) {
            return false;
        }
    }
    return true;
}

bool cdc_write(const void *data, size_t len)
{
    if (len == 0U) {
        return true;
    }
    if (hUsbDeviceFS.dev_state != USBD_STATE_CONFIGURED) {
        return false;
    }
    USBD_CDC_HandleTypeDef *hcdc = (USBD_CDC_HandleTypeDef *)hUsbDeviceFS.pClassData;
    if (hcdc == NULL) {
        return false;
    }
    /* A host that stopped reading leaves the IN endpoint NAKing forever; once that
     * happened, fail fast instead of blocking the main loop on every reply. */
    if (s_tx_stalled && hcdc->TxState != 0U) {
        return false;
    }
    s_tx_stalled = false;

    uint32_t timeout = CDC_TX_TIMEOUT_BASE_MS + (uint32_t)(len / 512U);   /* FS: ~1 KiB/ms */
    if (!wait_tx_idle(hcdc, timeout)) {
        s_tx_stalled = true;
        return false;
    }
    USBD_CDC_SetTxBuffer(&hUsbDeviceFS, (uint8_t *)data, (uint32_t)len);
    if (USBD_CDC_TransmitPacket(&hUsbDeviceFS) != USBD_OK) {
        return false;
    }
    /* Wait for completion so the caller may reuse its buffer. */
    if (!wait_tx_idle(hcdc, timeout)) {
        s_tx_stalled = true;
        return false;
    }
    return true;
}
