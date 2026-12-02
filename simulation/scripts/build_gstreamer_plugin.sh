#!/usr/bin/env bash
set -euo pipefail

# 构建冻结插件的项目补丁副本，不修改 PX4 源码或原构建产物。
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PX4_ROOT="${PX4_ROOT:-${HOME}/PX4-Autopilot}"
SOURCE="${PX4_ROOT}/src/modules/simulation/gz_plugins/gstreamer"
BUILD="${ROOT}/artifacts/baylands/gstreamer_plugin"
CPP_SHA=9cd4ab41d570ab666edc068262abe5f6c84a414bcf9b61269013dd03c856513c
HPP_SHA=11aab703d0c7379329800df8a88ce3ba85c0ba963ce23afa583d0b424d2dba98
if [[ "$(sha256sum "${SOURCE}/GstCameraSystem.cpp" | cut -d ' ' -f 1)" != "${CPP_SHA}" ||
      "$(sha256sum "${SOURCE}/GstCameraSystem.hpp" | cut -d ' ' -f 1)" != "${HPP_SHA}" ]]; then
  echo "冻结 GStreamer 插件源码不匹配，拒绝应用补丁。" >&2
  exit 1
fi
mkdir -p "${BUILD}/src"
cp "${SOURCE}/GstCameraSystem.cpp" "${SOURCE}/GstCameraSystem.hpp" "${BUILD}/src/"
patch --batch --forward -p1 -d "${BUILD}/src" \
  -i "${ROOT}/simulation/patches/gstreamer_fix.patch" >&2
cat > "${BUILD}/src/CMakeLists.txt" <<'CMAKE'
cmake_minimum_required(VERSION 3.22)
project(FlightGstCameraSystem LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
find_package(gz-sim8 REQUIRED)
find_package(gz-transport13 REQUIRED)
find_package(gz-plugin2 REQUIRED COMPONENTS register)
find_package(PkgConfig REQUIRED)
pkg_check_modules(GST REQUIRED IMPORTED_TARGET gstreamer-app-1.0>=1.20)
add_library(GstCameraSystem SHARED GstCameraSystem.cpp)
target_link_libraries(GstCameraSystem PRIVATE gz-sim8::gz-sim8
  gz-transport13::gz-transport13 gz-plugin2::gz-plugin2 PkgConfig::GST)
set_target_properties(GstCameraSystem PROPERTIES
  LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/plugins")
CMAKE
cmake -S "${BUILD}/src" -B "${BUILD}/build" -DCMAKE_BUILD_TYPE=RelWithDebInfo >&2
cmake --build "${BUILD}/build" --parallel 2 >&2
sha256sum "${SOURCE}/GstCameraSystem.cpp" "${SOURCE}/GstCameraSystem.hpp" \
  "${ROOT}/simulation/patches/gstreamer_fix.patch" \
  "${BUILD}/build/plugins/libGstCameraSystem.so" > "${BUILD}/provenance.sha256"
printf '%s\n' "${BUILD}/build/plugins"
