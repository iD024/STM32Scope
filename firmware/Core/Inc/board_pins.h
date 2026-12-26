/**
 * @file    board_pins.h
 * @brief   STM32Scope Rev 1 (V2.1) frozen MCU pin allocation.
 *
 * Source of truth: docs/LIC_Project_Master_Current_Design.md section 4.
 * Socket numbers (P1-x, P2-x) are for the WeAct "Long Type" module, counted from the USB end.
 *
 * HARD INVARIANTS - never assign these pins in firmware or hardware:
 *   PA11 / PA12                       USB FS (CDC VCP), owned by the USB peripheral
 *   PA13 / PA14                       SWD (debug / flashing)
 *   PB0, PB1, PB10, PB11, PA6, PA7    on-board W25Q64 QSPI flash of the WeAct core board
 *
 * Rev 2 pins are listed as comments only. Rev 1 firmware leaves them in their reset
 * state (analog mode, no pull) so nothing is driven into a not-yet-populated block.
 */
#ifndef BOARD_PINS_H
#define BOARD_PINS_H

#include "stm32g4xx_hal.h"

/* ---------------------------------------------------------------- Rev 1 ACTIVE */

/* PA1 (P2-18)  CH1_ADC_IN     ADC1_IN2      CH1 scope input (after 47R/470p RC) */
#define CH1_ADC_GPIO_Port        GPIOA
#define CH1_ADC_Pin              GPIO_PIN_1
#define CH1_ADC_CHANNEL          ADC_CHANNEL_2

/* PA4 (P2-15)  V_TRG_DAC_OUT  DAC1_OUT1     trigger threshold -> MCP6561 -IN */
#define TRG_DAC_GPIO_Port        GPIOA
#define TRG_DAC_Pin              GPIO_PIN_4
#define TRG_DAC_CHANNEL          DAC_CHANNEL_1

/* PA5 (P2-14)  V_CAL_DAC_OUT  DAC1_OUT2     auto-cal DC level / basic test tone */
#define CAL_DAC_GPIO_Port        GPIOA
#define CAL_DAC_Pin              GPIO_PIN_5
#define CAL_DAC_CHANNEL          DAC_CHANNEL_2

/* PA8 (P1-10)  CH1_TRIG_IN    TIM1_CH1 AF6  MCP6561 output, hardware edge capture */
#define TRIG_IN_GPIO_Port        GPIOA
#define TRIG_IN_Pin              GPIO_PIN_8
#define TRIG_IN_AF               GPIO_AF6_TIM1

/* PB7 (P1-22)  PGA_CH1_S0     GPIO out      CD74HCT4052 S0 */
#define PGA_S0_GPIO_Port         GPIOB
#define PGA_S0_Pin               GPIO_PIN_7
/* PB9 (P1-23)  PGA_CH1_S1     GPIO out      CD74HCT4052 S1 */
#define PGA_S1_GPIO_Port         GPIOB
#define PGA_S1_Pin               GPIO_PIN_9

/* PC6 (P1-9)   LED_USER       on-board LED of the WeAct core board */
#define LED_GPIO_Port            GPIOC
#define LED_Pin                  GPIO_PIN_6
#ifndef LED_ACTIVE_HIGH
#define LED_ACTIVE_HIGH          1   /* flip to 0 if your board's LED sinks to the pin */
#endif

/* PC13 (P2-21) KEY_USER       on-board push button of the WeAct core board */
#define KEY_GPIO_Port            GPIOC
#define KEY_Pin                  GPIO_PIN_13
#ifndef KEY_ACTIVE_HIGH
#define KEY_ACTIVE_HIGH          1   /* WeAct KEY pulls PC13 to 3V3 when pressed; verify */
#endif

/* ------------------------------------------------- Rev 2 RESERVED (NC in Rev 1)
 *
 * PC4  (P2-11)      CH2_ADC_IN        ADC2_IN5        second scope channel
 *   #define CH2_ADC_GPIO_Port   GPIOC
 *   #define CH2_ADC_Pin         GPIO_PIN_4
 *   #define CH2_ADC_CHANNEL     ADC_CHANNEL_5         (on ADC2)
 *
 * PC10 (P1-16)      PGA_CH2_S0        GPIO out
 * PC11 (P1-17)      PGA_CH2_S1        GPIO out
 *   #define PGA2_S0_GPIO_Port   GPIOC  / GPIO_PIN_10
 *   #define PGA2_S1_GPIO_Port   GPIOC  / GPIO_PIN_11
 *
 * PB3..PB6 (P1-18..21) RELAY_CH1/2_*  GPIO out -> ULN2003A -> 4x G6K-2P-5VDC
 *   (PB4/PB6 are UCPD1 dead-battery pins: HAL_PWREx_DisableUCPDDeadBattery() is
 *    already called in HAL_MspInit so they float cleanly until Rev 2.)
 *
 * PB12 / PB13 / PB15 (P1-5/6/8) AD9833_CS / SCK / SDATA  SPI2 AF5
 *
 * PA10 (P1-12)      GEN_OUT_ENABLE    GPIO out        function-generator mute
 *
 * PA15 (P1-15)      FREQ_CNT_IN       TIM2_ETR AF1    20 MHz reciprocal counter
 */

#endif /* BOARD_PINS_H */
