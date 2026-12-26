/**
 * @file    stm32g4xx_it.c
 * @brief   Interrupt handlers.
 */
#include "stm32g4xx_it.h"

#include "main.h"
#include "scope_trigger.h"

extern DMA_HandleTypeDef hdma_adc1;
extern DMA_HandleTypeDef hdma_dac1_ch2;
extern DAC_HandleTypeDef hdac1;
extern TIM_HandleTypeDef htim7;
extern PCD_HandleTypeDef hpcd_USB_FS;

void NMI_Handler(void)
{
    for (;;) {
    }
}

void HardFault_Handler(void)
{
    Error_Handler();
}

void MemManage_Handler(void)
{
    Error_Handler();
}

void BusFault_Handler(void)
{
    Error_Handler();
}

void UsageFault_Handler(void)
{
    Error_Handler();
}

void SVC_Handler(void) {}
void DebugMon_Handler(void) {}
void PendSV_Handler(void) {}

void SysTick_Handler(void)
{
    HAL_IncTick();
}

/* ADC1 ring: half/full transfer -> sample counter + trigger service (priority 1) */
void DMA1_Channel1_IRQHandler(void)
{
    HAL_DMA_IRQHandler(&hdma_adc1);
}

/* DAC1 channel 2 test tone DMA */
void DMA1_Channel3_IRQHandler(void)
{
    HAL_DMA_IRQHandler(&hdma_dac1_ch2);
}

/* PA8 comparator edge -> TIM1_CH1 capture (priority 2) */
void TIM1_CC_IRQHandler(void)
{
    scope_trigger_irq();
}

/* DAC1 underrun (shares the vector with TIM6, which runs without interrupts) */
void TIM6_DAC_IRQHandler(void)
{
    HAL_DAC_IRQHandler(&hdac1);
}

/* 5 kHz trigger service tick (priority 1) */
void TIM7_DAC_IRQHandler(void)
{
    HAL_TIM_IRQHandler(&htim7);
}

void USB_LP_IRQHandler(void)
{
    HAL_PCD_IRQHandler(&hpcd_USB_FS);
}
