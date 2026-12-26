/**
 * @file    main.h
 * @brief   STM32Scope Rev 1 firmware entry point declarations.
 */
#ifndef MAIN_H
#define MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32g4xx_hal.h"
#include "board_pins.h"
#include "scope_config.h"

void Error_Handler(void);

#ifdef __cplusplus
}
#endif

#endif /* MAIN_H */
