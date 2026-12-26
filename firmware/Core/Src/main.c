/**
 * @file    main.c
 * @brief   STM32Scope Rev 1 (V2.1) - single-channel DSO + FFT on STM32G474CEU6.
 *
 * Clock plan (8 MHz HSE on the WeAct core board):
 *   PLL: /M=2 -> 4 MHz, xN=85 -> VCO 340 MHz
 *        /R=2 -> SYSCLK 170 MHz (Range 1 boost, 4 flash wait states)
 *        /P=6 -> 56.67 MHz ADC12 kernel clock (ADC max is 60 MHz; 60.0 exactly is not
 *                reachable from this VCO, 56.67 MHz still gives 2.27 Msps at 12.5+12.5 cycles)
 *   HSI48 + CRS (synchronised to USB SOF) -> USB FS 48 MHz
 *
 * Safe defaults at boot: PGA at 1x (least gain), trigger DAC at mid-scale, cal DAC at
 * 0 V output, acquisition running in AUTO trigger mode at 1 Msps.
 */
#include "main.h"

#include "scope_adc.h"
#include "scope_app.h"
#include "scope_dsp.h"
#include "scope_pga.h"
#include "scope_trigger.h"
#include "usb_device.h"

static void SystemClock_Config(void);
static void GPIO_Init(void);

int main(void)
{
    HAL_Init();
    SystemClock_Config();

    GPIO_Init();              /* LED, key, PGA select lines (PGA = 1x) */
    scope_pga_init();
    scope_trigger_init();     /* DAC1 (PA4/PA5) + TIM1_CH1 capture on PA8 */
    scope_adc_init();         /* TIM8 TRGO -> ADC1_IN2 -> DMA1 Ch1 circular */
    scope_dsp_init(SCOPE_FFT_DEFAULT_LEN);
    MX_USB_Device_Init();     /* USB CDC on PA11/PA12 */

    scope_app_init();         /* starts acquisition with safe defaults */

    for (;;) {
        scope_app_poll();
    }
}

static void SystemClock_Config(void)
{
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};
    RCC_PeriphCLKInitTypeDef periph = {0};
    RCC_CRSInitTypeDef crs = {0};

    HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST);

    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE | RCC_OSCILLATORTYPE_HSI48;
    osc.HSEState = RCC_HSE_ON;
    osc.HSI48State = RCC_HSI48_ON;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLM = RCC_PLLM_DIV2;
    osc.PLL.PLLN = 85;
    osc.PLL.PLLP = RCC_PLLP_DIV6;
    osc.PLL.PLLQ = RCC_PLLQ_DIV2;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    if (HAL_RCC_OscConfig(&osc) != HAL_OK) {
        Error_Handler();
    }

    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV1;
    clk.APB2CLKDivider = RCC_HCLK_DIV1;
    if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_4) != HAL_OK) {
        Error_Handler();
    }

    periph.PeriphClockSelection = RCC_PERIPHCLK_ADC12 | RCC_PERIPHCLK_USB;
    periph.Adc12ClockSelection = RCC_ADC12CLKSOURCE_PLL;
    periph.UsbClockSelection = RCC_USBCLKSOURCE_HSI48;
    if (HAL_RCCEx_PeriphCLKConfig(&periph) != HAL_OK) {
        Error_Handler();
    }

    /* Trim HSI48 against USB start-of-frame packets (crystal-less USB). */
    __HAL_RCC_CRS_CLK_ENABLE();
    crs.Prescaler = RCC_CRS_SYNC_DIV1;
    crs.Source = RCC_CRS_SYNC_SOURCE_USB;
    crs.Polarity = RCC_CRS_SYNC_POLARITY_RISING;
    crs.ReloadValue = __HAL_RCC_CRS_RELOADVALUE_CALCULATE(48000000, 1000);
    crs.ErrorLimitValue = 34;
    crs.HSI48CalibrationValue = 32;
    HAL_RCCEx_CRSConfig(&crs);
}

static void GPIO_Init(void)
{
    GPIO_InitTypeDef io = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();   /* HSE pins */

    /* PGA select: drive low first (S1S0 = 00 -> 1x, lowest gain) */
    HAL_GPIO_WritePin(GPIOB, PGA_S0_Pin | PGA_S1_Pin, GPIO_PIN_RESET);
    io.Pin = PGA_S0_Pin | PGA_S1_Pin;
    io.Mode = GPIO_MODE_OUTPUT_PP;
    io.Pull = GPIO_NOPULL;
    io.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOB, &io);

    /* On-board LED (off) */
    HAL_GPIO_WritePin(LED_GPIO_Port, LED_Pin, LED_ACTIVE_HIGH ? GPIO_PIN_RESET : GPIO_PIN_SET);
    io.Pin = LED_Pin;
    HAL_GPIO_Init(LED_GPIO_Port, &io);

    /* On-board key */
    io.Pin = KEY_Pin;
    io.Mode = GPIO_MODE_INPUT;
    io.Pull = KEY_ACTIVE_HIGH ? GPIO_PULLDOWN : GPIO_PULLUP;
    HAL_GPIO_Init(KEY_GPIO_Port, &io);

    /* Rev 2 reserved pins (PC4, PC10, PC11, PB3-PB6, PB12, PB13, PB15, PA10, PA15) are
     * deliberately NOT touched: they stay in reset state (analog, no pull).
     * Flash pins (PB0, PB1, PB10, PB11, PA6, PA7), USB (PA11/12) and SWD (PA13/14)
     * are never configured here either. */
}

void Error_Handler(void)
{
    __disable_irq();
    /* Fast blink forever so a fault is visible without a debugger. */
    for (;;) {
        HAL_GPIO_TogglePin(LED_GPIO_Port, LED_Pin);
        for (volatile uint32_t i = 0; i < 2000000UL; i++) {
        }
    }
}

#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line)
{
    (void)file;
    (void)line;
    Error_Handler();
}
#endif
