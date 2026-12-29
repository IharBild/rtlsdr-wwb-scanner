# V23: librtlsdr with the scanner patches for Linux and macOS, from the same
# sources as the Windows DLL (scanner-v10: source/patches of this folder and
# patches 0011 and 0012 of ../rtlsdr-scanner-v10; the DLL itself is built by
# ../rtlsdr-scanner-v10/source/build_all.sh).
#
#   cmake -S drivers/rtlsdr-scanner-v8 -B build-driver
#   cmake --build build-driver
#   cmake --install build-driver --prefix <Python environment of the scanner>
#
# The program loads <environment>/lib/rtlsdr-scanner/librtlsdr.so (.dylib)
# before any system librtlsdr (wwb_scanner/dllpath.py).
#
# Needs: a C compiler, git, pkg-config and libusb 1.0
#   Debian/Ubuntu: apt install build-essential cmake git pkg-config libusb-1.0-0-dev
#   macOS:         brew install cmake pkg-config libusb
# libusb is taken from the system. Homebrew installs it for one architecture
# only, so arm64 and x86_64 libraries are built on their own kind of Mac.
#
#   -DRTLSDR_SOURCE_DIR=<dir>   use a checkout that already has the patches
#                               (no network)
#   -DLIBUSB_ROOT=<dir>         V23.2: link a static libusb (<dir>/include/libusb-1.0,
#                               <dir>/lib/libusb-1.0.a) instead of the system one; no
#                               pkg-config or Homebrew needed. install-macos.sh builds
#                               libusb 1.0.30 (the version of the Windows DLL) this way and
#                               names it with -DLIBUSB_ROOT_VERSION=1.0.30.
cmake_minimum_required(VERSION 3.18)
project(rtlsdr_scanner C)

if(WIN32)
    message(FATAL_ERROR "Windows: the DLL is built with source/build_all.sh")
endif()
list(LENGTH CMAKE_OSX_ARCHITECTURES _archs)
if(_archs GREATER 1)
    message(FATAL_ERROR "Build one architecture at a time (libusb has only the one of this Mac)")
endif()
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(RTL_REPOSITORY https://github.com/rtlsdrblog/rtl-sdr-blog)
set(RTL_COMMIT aed0ea19f3a273370a13c9009b96313c75d54c7b)
set(RTLSDR_SOURCE_DIR "" CACHE PATH "Patched rtl-sdr-blog checkout (empty: clone and patch)")

find_package(Git REQUIRED)

function(run_git)
    execute_process(
        COMMAND ${CMAKE_COMMAND} -E env GIT_COMMITTER_NAME=rtlsdr-wwb-scanner
                GIT_COMMITTER_EMAIL=noreply@example.invalid ${GIT_EXECUTABLE} ${ARGN}
        RESULT_VARIABLE result)
    if(NOT result EQUAL 0)
        message(FATAL_ERROR "git ${ARGN} failed (${result})")
    endif()
endfunction()

if(RTLSDR_SOURCE_DIR)
    set(src "${RTLSDR_SOURCE_DIR}")
else()
    set(src "${CMAKE_CURRENT_BINARY_DIR}/rtl-sdr-blog")
    set(stamp "${CMAKE_CURRENT_BINARY_DIR}/rtl-sdr-blog.patched")
    if(NOT EXISTS "${stamp}")
        file(REMOVE_RECURSE "${src}")
        run_git(clone -q -c core.autocrlf=false ${RTL_REPOSITORY} "${src}")
        run_git(-C "${src}" checkout -q ${RTL_COMMIT})
        file(GLOB patches "${CMAKE_CURRENT_SOURCE_DIR}/source/patches/*.patch")
        file(GLOB fixes "${CMAKE_CURRENT_SOURCE_DIR}/../rtlsdr-scanner-v10/source/patches/001[12]-*.patch")
        list(SORT patches)
        list(SORT fixes)
        list(APPEND patches ${fixes})
        run_git(-C "${src}" am -q --committer-date-is-author-date ${patches})
        file(WRITE "${stamp}" "${RTL_COMMIT}\n")
    endif()
endif()
if(NOT EXISTS "${src}/src/librtlsdr.c")
    message(FATAL_ERROR "No librtlsdr sources in ${src}")
endif()
file(STRINGS "${src}/include/rtl-sdr.h" patched REGEX "rtlsdr_set_dithering")
file(STRINGS "${src}/include/rtl-sdr.h" counted REGEX "rtlsdr_get_write_failures")
if(NOT patched OR NOT counted)
    message(FATAL_ERROR "${src} does not have the scanner patches (source/patches/*.patch)")
endif()

execute_process(COMMAND ${GIT_EXECUTABLE} -C "${src}" rev-parse --short HEAD
                OUTPUT_VARIABLE revision OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
if(NOT revision)
    set(revision unknown)
endif()

find_package(Threads REQUIRED)
set(LIBUSB_ROOT "" CACHE PATH "Prefix of a static libusb 1.0 (empty: the system libusb through pkg-config)")
if(LIBUSB_ROOT)
    find_path(LIBUSB_INCLUDE_DIR libusb.h PATHS "${LIBUSB_ROOT}/include/libusb-1.0" NO_DEFAULT_PATH)
    find_library(LIBUSB_STATIC NAMES libusb-1.0.a PATHS "${LIBUSB_ROOT}/lib" NO_DEFAULT_PATH)
    if(NOT LIBUSB_INCLUDE_DIR OR NOT LIBUSB_STATIC)
        message(FATAL_ERROR "LIBUSB_ROOT=${LIBUSB_ROOT} has no include/libusb-1.0/libusb.h or lib/libusb-1.0.a")
    endif()
    set(LIBUSB_VERSION "${LIBUSB_ROOT_VERSION}")
    if(NOT LIBUSB_VERSION)
        set(LIBUSB_VERSION "static")
    endif()
    add_library(libusb_static INTERFACE)
    target_include_directories(libusb_static INTERFACE "${LIBUSB_INCLUDE_DIR}")
    target_link_libraries(libusb_static INTERFACE "${LIBUSB_STATIC}")
    if(APPLE)
        target_link_libraries(libusb_static INTERFACE
            "-framework IOKit" "-framework CoreFoundation" "-framework Security")
    endif()
    set(LIBUSB_TARGET libusb_static)
    set(LIBUSB_SOURCE "static")
else()
    find_package(PkgConfig REQUIRED)
    pkg_check_modules(LIBUSB REQUIRED IMPORTED_TARGET libusb-1.0)
    if(LIBUSB_VERSION VERSION_LESS 1.0.30)
        message(WARNING "libusb ${LIBUSB_VERSION}: the Windows DLL uses 1.0.30, which fixes "
                        "CVE-2026-47104 and CVE-2026-23679; check that your system's libusb has them")
    endif()
    set(LIBUSB_TARGET PkgConfig::LIBUSB)
    set(LIBUSB_SOURCE "system")
endif()

file(GLOB tuners "${src}/src/tuner_*.c")
add_library(rtlsdr SHARED "${src}/src/librtlsdr.c" ${tuners})
set_target_properties(rtlsdr PROPERTIES C_VISIBILITY_PRESET hidden)
target_include_directories(rtlsdr PRIVATE "${src}/include" "${src}/src")
target_compile_definitions(rtlsdr PRIVATE rtlsdr_EXPORTS
    "RTLSDR_BUILD_INFO=\"rtl-sdr-blog aed0ea1 + patches of scanner-v8 + scanner-v10 ${revision}, libusb ${LIBUSB_VERSION} (${LIBUSB_SOURCE}), CMake ${CMAKE_SYSTEM_NAME} ${CMAKE_SYSTEM_PROCESSOR}\"")
target_link_libraries(rtlsdr PRIVATE ${LIBUSB_TARGET} Threads::Threads m)

install(TARGETS rtlsdr LIBRARY DESTINATION lib/rtlsdr-scanner)
