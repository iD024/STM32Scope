# STM32Scope Rev 1 (V2.1) firmware - STM32G474CEU6 @ 170 MHz
#
#   ./scripts/fetch_drivers.sh                  # once: HAL, CMSIS, CMSIS-DSP, USB device lib
#   cmake -B build -DCMAKE_TOOLCHAIN_FILE=cmake/arm-none-eabi.cmake -DCMAKE_BUILD_TYPE=Release
#   cmake --build build -j
#   -> build/stm32scope.elf / .hex / .bin
cmake_minimum_required(VERSION 3.20)

if(NOT CMAKE_TOOLCHAIN_FILE)
  set(CMAKE_TOOLCHAIN_FILE ${CMAKE_CURRENT_SOURCE_DIR}/cmake/arm-none-eabi.cmake)
endif()

project(stm32scope C ASM)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

set(TP ${CMAKE_CURRENT_SOURCE_DIR}/third_party)
if(NOT EXISTS ${TP}/stm32g4xx_hal_driver/Inc/stm32g4xx_hal.h)
  message(FATAL_ERROR "Vendor libraries missing. Run ./scripts/fetch_drivers.sh first.")
endif()

set(HAL ${TP}/stm32g4xx_hal_driver)
set(DEV ${TP}/cmsis_device_g4)
set(USBLIB ${TP}/stm32_mw_usb_device)
set(DSP ${TP}/CMSIS-DSP)

# ------------------------------------------------------------------ sources
set(APP_SOURCES
  Core/Src/main.c
  Core/Src/scope_adc.c
  Core/Src/scope_trigger.c
  Core/Src/scope_pga.c
  Core/Src/scope_dsp.c
  Core/Src/scpi_parser.c
  Core/Src/scope_app.c
  Core/Src/crc16.c
  Core/Src/stm32g4xx_it.c
  Core/Src/stm32g4xx_hal_msp.c
  USB_DEVICE/App/usb_device.c
  USB_DEVICE/App/usbd_desc.c
  USB_DEVICE/App/usbd_cdc_if.c
  USB_DEVICE/Target/usbd_conf.c
)

set(HAL_MODULES
  stm32g4xx_hal stm32g4xx_hal_adc stm32g4xx_hal_adc_ex stm32g4xx_hal_cortex
  stm32g4xx_hal_dac stm32g4xx_hal_dac_ex stm32g4xx_hal_dma stm32g4xx_hal_dma_ex
  stm32g4xx_hal_exti stm32g4xx_hal_flash stm32g4xx_hal_flash_ex stm32g4xx_hal_gpio
  stm32g4xx_hal_pcd stm32g4xx_hal_pcd_ex stm32g4xx_hal_pwr stm32g4xx_hal_pwr_ex
  stm32g4xx_hal_rcc stm32g4xx_hal_rcc_ex stm32g4xx_hal_tim stm32g4xx_hal_tim_ex
  stm32g4xx_ll_adc stm32g4xx_ll_usb
)
list(TRANSFORM HAL_MODULES PREPEND ${HAL}/Src/)
list(TRANSFORM HAL_MODULES APPEND .c)

set(VENDOR_SOURCES
  ${HAL_MODULES}
  ${DEV}/Source/Templates/system_stm32g4xx.c
  ${DEV}/Source/Templates/gcc/startup_stm32g474xx.s
  ${USBLIB}/Core/Src/usbd_core.c
  ${USBLIB}/Core/Src/usbd_ctlreq.c
  ${USBLIB}/Core/Src/usbd_ioreq.c
  ${USBLIB}/Class/CDC/Src/usbd_cdc.c
  # CMSIS-DSP amalgamated units; --gc-sections drops everything unused
  ${DSP}/Source/TransformFunctions/TransformFunctions.c
  ${DSP}/Source/CommonTables/CommonTables.c
  ${DSP}/Source/ComplexMathFunctions/ComplexMathFunctions.c
  ${DSP}/Source/FastMathFunctions/FastMathFunctions.c
  ${DSP}/Source/BasicMathFunctions/BasicMathFunctions.c
  ${DSP}/Source/StatisticsFunctions/StatisticsFunctions.c
  ${DSP}/Source/MatrixFunctions/MatrixFunctions.c
)

add_executable(${PROJECT_NAME}.elf ${APP_SOURCES} ${VENDOR_SOURCES})

target_include_directories(${PROJECT_NAME}.elf PRIVATE
  Core/Inc
  USB_DEVICE/App
  USB_DEVICE/Target
  ${HAL}/Inc
  ${DEV}/Include
  ${TP}/CMSIS_Core/Include
  ${USBLIB}/Core/Inc
  ${USBLIB}/Class/CDC/Inc
  ${DSP}/Include
  ${DSP}/PrivateInclude
)

target_compile_definitions(${PROJECT_NAME}.elf PRIVATE
  STM32G474xx
  USE_HAL_DRIVER
  HSE_VALUE=8000000U
)

set(MCU_FLAGS -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard)

target_compile_options(${PROJECT_NAME}.elf PRIVATE
  ${MCU_FLAGS}
  -ffunction-sections -fdata-sections -fno-common
  $<$<COMPILE_LANGUAGE:C>:-Wall -Wextra -Wno-unused-parameter>
  $<$<CONFIG:Debug>:-Og -g3>
  $<$<CONFIG:Release>:-O2 -g>
  $<$<COMPILE_LANGUAGE:ASM>:-x assembler-with-cpp>
)
# Vendor code is not ours to fix: keep its warnings out of the build log.
set_source_files_properties(${VENDOR_SOURCES} PROPERTIES COMPILE_OPTIONS "-w")

target_link_options(${PROJECT_NAME}.elf PRIVATE
  ${MCU_FLAGS}
  -T${CMAKE_CURRENT_SOURCE_DIR}/STM32G474CEUX_FLASH.ld
  --specs=nano.specs --specs=nosys.specs
  -u _printf_float
  -Wl,--gc-sections
  -Wl,-Map=${PROJECT_NAME}.map,--cref
  -Wl,--print-memory-usage
)
target_link_libraries(${PROJECT_NAME}.elf PRIVATE m)

add_custom_command(TARGET ${PROJECT_NAME}.elf POST_BUILD
  COMMAND ${CMAKE_OBJCOPY} -O ihex   $<TARGET_FILE:${PROJECT_NAME}.elf> ${PROJECT_NAME}.hex
  COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${PROJECT_NAME}.elf> ${PROJECT_NAME}.bin
  COMMAND ${CMAKE_SIZE} $<TARGET_FILE:${PROJECT_NAME}.elf>
  COMMENT "Generating ${PROJECT_NAME}.hex / .bin"
)

# Flash with an ST-LINK on the SWD header (PA13/PA14):  cmake --build build --target flash
find_program(STM32_PROGRAMMER STM32_Programmer_CLI)
find_program(OPENOCD openocd)
if(STM32_PROGRAMMER)
  add_custom_target(flash
    COMMAND ${STM32_PROGRAMMER} -c port=SWD -w ${PROJECT_NAME}.hex -v -rst
    DEPENDS ${PROJECT_NAME}.elf)
elseif(OPENOCD)
  add_custom_target(flash
    COMMAND ${OPENOCD} -f interface/stlink.cfg -f target/stm32g4x.cfg
            -c "program ${PROJECT_NAME}.elf verify reset exit"
    DEPENDS ${PROJECT_NAME}.elf)
endif()
