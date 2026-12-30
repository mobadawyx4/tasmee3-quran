cmake_minimum_required(VERSION 3.18)
project(tasmee_golden_jni C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

# Single source of truth: Golden Quran Tasmee Engine v0.8.1 C11 sources (Unlicense)
set(TASMEE_C "${CMAKE_CURRENT_SOURCE_DIR}/../../../../../../../tasmee3/golden/c")
file(GLOB TASMEE_SOURCES CONFIGURE_DEPENDS "${TASMEE_C}/src/*.c")

add_library(tasmee_golden SHARED ${TASMEE_SOURCES} tasmee_golden_jni.c)
target_include_directories(tasmee_golden PRIVATE "${TASMEE_C}/include" "${TASMEE_C}/src")
target_compile_options(tasmee_golden PRIVATE
  -O3
  -Wall
  -Wextra
  -ffp-contract=off
  -fvisibility=hidden
  -ffunction-sections
  -fdata-sections
)
target_compile_definitions(tasmee_golden PRIVATE _DEFAULT_SOURCE NDEBUG)
target_link_libraries(tasmee_golden PRIVATE m log)
target_link_options(tasmee_golden PRIVATE -Wl,--gc-sections -Wl,-z,max-page-size=16384)
