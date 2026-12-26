#!/usr/bin/env bash
# Fetch the vendor libraries the firmware builds against into firmware/third_party/.
# Versions are pinned so every build uses the same sources. Re-run is safe (skips existing).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${HERE}/third_party"
mkdir -p "${DEST}"

fetch() {  # fetch <dir> <repo> <tag>
  local dir="$1" repo="$2" tag="$3"
  if [ -d "${DEST}/${dir}/.git" ] || [ -f "${DEST}/${dir}/.fetched" ]; then
    echo "[skip] ${dir} already present"
    return
  fi
  echo "[get ] ${repo} @ ${tag}"
  git clone --quiet --depth 1 --branch "${tag}" "https://github.com/${repo}.git" "${DEST}/${dir}"
  touch "${DEST}/${dir}/.fetched"
}

fetch stm32g4xx_hal_driver STMicroelectronics/stm32g4xx_hal_driver v1.2.7
fetch cmsis_device_g4      STMicroelectronics/cmsis_device_g4      v1.2.6
fetch stm32_mw_usb_device  STMicroelectronics/stm32-mw-usb-device  v2.11.7
fetch CMSIS-DSP            ARM-software/CMSIS-DSP                  v1.18.0

# CMSIS_5 is large: only the Cortex-M core headers are needed.
if [ ! -d "${DEST}/CMSIS_Core/Include" ]; then
  echo "[get ] ARM-software/CMSIS_5 @ 5.9.0 (Core/Include only)"
  tmp="$(mktemp -d)"
  git clone --quiet --depth 1 --branch 5.9.0 --filter=blob:none --sparse \
      https://github.com/ARM-software/CMSIS_5.git "${tmp}/CMSIS_5"
  git -C "${tmp}/CMSIS_5" sparse-checkout set CMSIS/Core/Include
  mkdir -p "${DEST}/CMSIS_Core"
  cp -r "${tmp}/CMSIS_5/CMSIS/Core/Include" "${DEST}/CMSIS_Core/"
  rm -rf "${tmp}"
else
  echo "[skip] CMSIS_Core already present"
fi
echo "Done. Vendor sources in ${DEST}"
