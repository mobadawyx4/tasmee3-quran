cmake_minimum_required(VERSION 3.22.1)
project(tasmee_whisper CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# AGP configures debug variants with CMAKE_BUILD_TYPE=Debug, which leaves ggml
# at -O0. Its kernels rely on optimisation and inlined SIMD, so an unoptimised
# build decodes two orders of magnitude slower. Applied as a directory option so
# it propagates into the FetchContent subproject declared below.
add_compile_options($<$<CONFIG:Debug>:-O3>)

# whisper.cpp is fetched at build time and pinned to the same tag the iOS target
# consumes as a prebuilt xcframework (see ../../../../Package.swift), so both
# platforms decode with the same engine.
include(FetchContent)

set(WHISPER_BUILD_TESTS    OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_SERVER   OFF CACHE BOOL "" FORCE)
set(BUILD_SHARED_LIBS      OFF CACHE BOOL "" FORCE)
# the NDK ships no libomp; ggml falls back to its own thread pool
set(GGML_OPENMP            OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    whisper
    GIT_REPOSITORY https://github.com/ggml-org/whisper.cpp
    GIT_TAG        v1.9.1
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(whisper)

add_library(capacitor_whisper SHARED whisper_jni.cpp)

target_link_libraries(capacitor_whisper
    whisper
    android
    log
)
