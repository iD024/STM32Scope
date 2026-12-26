/**
 * @file    stm32g4xx_hal_msp.c
 * @brief   Low-level peripheral setup (clocks, pins, DMA links, NVIC) called by the HAL.
 */
#include "main.h"

extern DMA_HandleTypeDef hdma_adc1;
extern DMA_HandleTypeDef hdma_dac1_ch2;

void HAL_MspInit(void)
{
    __HAL_RCC_SYSCFG_CLK_ENABLE();
    __HAL_RCC_PWR_CLK_ENABLE();

    /* Release the UCPD1 dead-battery pull-downs on PB4/PB6 (Rev 2 relay pins). */
    HAL_PWREx_DisableUCPDDeadBattery();

    __HAL_RCC_DMAMUX1_CLK_ENABLE();
    __HAL_RCC_DMA1_CLK_ENABLE();
}

/* ------------------------------------------------------------ ADC1 (PA1) + DMA1 Ch1 */

void HAL_ADC_MspInit(ADC_HandleTypeDef *hadc)
{
    GPIO_InitTypeDef io = {0};
    if (hadc->Instance != ADC1) {
        return;
    }
    __HAL_RCC_ADC12_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();

    io.Pin = CH1_ADC_Pin;
    io.Mode = GPIO_MODE_ANALOG;
    io.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(CH1_ADC_GPIO_Port, &io);

    hdma_adc1.Instance = DMA1_Channel1;
    hdma_adc1.Init.Request = DMA_REQUEST_ADC1;
    hdma_adc1.Init.Direction = DMA_PERIPH_TO_MEMORY;
    hdma_adc1.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_adc1.Init.MemInc = DMA_MINC_ENABLE;
    hdma_adc1.Init.PeriphDataAlignment = DMA_PDATAALIGN_HALFWORD;
    hdma_adc1.Init.MemDataAlignment = DMA_MDATAALIGN_HALFWORD;
    hdma_adc1.Init.Mode = DMA_CIRCULAR;
    hdma_adc1.Init.Priority = DMA_PRIORITY_VERY_HIGH;
    if (HAL_DMA_Init(&hdma_adc1) != HAL_OK) {
        Error_Handler();
    }
    __HAL_LINKDMA(hadc, DMA_Handle, hdma_adc1);

    HAL_NVIC_SetPriority(DMA1_Channel1_IRQn, SCOPE_IRQ_PRIO_ADC_DMA, 0);
    HAL_NVIC_EnableIRQ(DMA1_Channel1_IRQn);
}

void HAL_ADC_MspDeInit(ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1) {
        __HAL_RCC_ADC12_CLK_DISABLE();
        HAL_GPIO_DeInit(CH1_ADC_GPIO_Port, CH1_ADC_Pin);
        HAL_DMA_DeInit(hadc->DMA_Handle);
        HAL_NVIC_DisableIRQ(DMA1_Channel1_IRQn);
    }
}

/* ------------------------------------------------------------ DAC1 (PA4, PA5) + DMA1 Ch3 */

void HAL_DAC_MspInit(DAC_HandleTypeDef *hdac)
{
    GPIO_InitTypeDef io = {0};
    if (hdac->Instance != DAC1) {
        return;
    }
    __HAL_RCC_DAC1_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();

    io.Pin = TRG_DAC_Pin | CAL_DAC_Pin;
    io.Mode = GPIO_MODE_ANALOG;
    io.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOA, &io);

    hdma_dac1_ch2.Instance = DMA1_Channel3;
    hdma_dac1_ch2.Init.Request = DMA_REQUEST_DAC1_CHANNEL2;
    hdma_dac1_ch2.Init.Direction = DMA_MEMORY_TO_PERIPH;
    hdma_dac1_ch2.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_dac1_ch2.Init.MemInc = DMA_MINC_ENABLE;
    hdma_dac1_ch2.Init.PeriphDataAlignment = DMA_PDATAALIGN_WORD;
    hdma_dac1_ch2.Init.MemDataAlignment = DMA_MDATAALIGN_WORD;
    hdma_dac1_ch2.Init.Mode = DMA_CIRCULAR;
    hdma_dac1_ch2.Init.Priority = DMA_PRIORITY_LOW;
    if (HAL_DMA_Init(&hdma_dac1_ch2) != HAL_OK) {
        Error_Handler();
    }
    __HAL_LINKDMA(hdac, DMA_Handle2, hdma_dac1_ch2);

    HAL_NVIC_SetPriority(DMA1_Channel3_IRQn, SCOPE_IRQ_PRIO_DAC_DMA, 0);
    HAL_NVIC_EnableIRQ(DMA1_Channel3_IRQn);
    HAL_NVIC_SetPriority(TIM6_DAC_IRQn, SCOPE_IRQ_PRIO_DAC_DMA, 0);
    HAL_NVIC_EnableIRQ(TIM6_DAC_IRQn);
}

/* ------------------------------------------------------------ TIM1_CH1 capture (PA8) */

void HAL_TIM_IC_MspInit(TIM_HandleTypeDef *htim)
{
    GPIO_InitTypeDef io = {0};
    if (htim->Instance != TIM1) {
        return;
    }
    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();

    io.Pin = TRIG_IN_Pin;
    io.Mode = GPIO_MODE_AF_PP;
    io.Pull = GPIO_PULLDOWN;     /* defined level if the comparator is not fitted */
    io.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    io.Alternate = TRIG_IN_AF;
    HAL_GPIO_Init(TRIG_IN_GPIO_Port, &io);

    HAL_NVIC_SetPriority(TIM1_CC_IRQn, SCOPE_IRQ_PRIO_TRIGGER, 0);
    HAL_NVIC_EnableIRQ(TIM1_CC_IRQn);
}

/* ------------------------------------------------------------ TIM6 / TIM7 / TIM8 */

void HAL_TIM_Base_MspInit(TIM_HandleTypeDef *htim)
{
    if (htim->Instance == TIM8) {
        __HAL_RCC_TIM8_CLK_ENABLE();          /* sample clock, no interrupt */
    } else if (htim->Instance == TIM6) {
        __HAL_RCC_TIM6_CLK_ENABLE();          /* test-tone clock, no interrupt */
    } else if (htim->Instance == TIM7) {
        __HAL_RCC_TIM7_CLK_ENABLE();
        /* Same priority as the ADC DMA: the two never preempt each other. */
        HAL_NVIC_SetPriority(TIM7_DAC_IRQn, SCOPE_IRQ_PRIO_ADC_DMA, 0);
        HAL_NVIC_EnableIRQ(TIM7_DAC_IRQn);
    }
}
