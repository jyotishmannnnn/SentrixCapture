# Sentrix Mark 2 wrist-hub firmware (RP2350A, Pico SDK + TinyUSB).
# Build:  export PICO_SDK_PATH=...; cmake -B build -DPICO_BOARD=pico2
#         -DPICO_PLATFORM=rp2350-arm-s; cmake --build build
cmake_minimum_required(VERSION 3.13)

include(pico_sdk_import.cmake)
project(sentrix_glove_fw C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(sentrix_glove_fw
    src/main.c
    src/wire.c
    src/acquire.c
    src/usb.c
    src/strobe.c
    src/health.c
    src/config.c
    src/sensors/bmm350.c
    src/sensors/lis2dw12.c
    src/usb_descriptors.c     # TinyUSB device/config/string descriptors (CAPFW-0)
)

target_include_directories(sentrix_glove_fw PRIVATE include src)

target_link_libraries(sentrix_glove_fw
    pico_stdlib
    pico_multicore
    hardware_i2c
    hardware_pio
    hardware_dma
    tinyusb_device
    tinyusb_board
)

pico_add_extra_outputs(sentrix_glove_fw)   # .uf2 / .hex / .bin
