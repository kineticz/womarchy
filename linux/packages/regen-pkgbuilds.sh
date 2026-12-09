#!/usr/bin/env bash
# Regenerate our package directories from the Omarchy/Arch recipes in ref/ plus our patches.
# Bump the Womarchy revision when patches change; it must exceed any fractional base pkgrel.
set -euo pipefail
cd "$(dirname "$0")"
AQUAMARINE_REL=13 # 13: Omarchy 0.16.0-1.4 + Womarchy backend
HYPRLAND_REL=9 # 9: Omarchy 0.57.2-12 + Womarchy backend
MESA_REL=9 # 9: rebased on 26.2.5; 8: inf comparisons (Edge crosses on rounded buttons); 7: memory budget read once per batch; 6: EGL dmabuf export of unshareable images; 5: device-select crash on vgem; 4: d3d12 shader cache; 3: WSL sync for shared buffers (flush waits, native fence fds for Chromium); 2: rebuild for LLVM 23.1
PY=$(command -v python3 >/dev/null && python3 -c 'print(1)' >/dev/null 2>&1 && echo python3 || echo python)

bash refresh-patches.sh
$PY derive-pkgbuild.py ref/aquamarine.PKGBUILD aquamarine/PKGBUILD 'aquamarine-$pkgver' --rel $AQUAMARINE_REL \
  --provide womarchy-aquamarine-backend -- aquamarine/0*.patch
# Require both the Omarchy startup-hold API and the Womarchy WSL output API.
$PY derive-pkgbuild.py ref/hyprland.PKGBUILD hyprland/PKGBUILD hyprland-source --rel $HYPRLAND_REL \
  --provide womarchy-hyprland-backend --depend womarchy-aquamarine-backend \
  --require 'aquamarine>=0.16.0-1.13' --only hyprland \
  -- hyprland/0*.patch
$PY mesa-womarchy/make-pkgbuild.py --rel $MESA_REL ref/mesa.PKGBUILD mesa-womarchy/PKGBUILD mesa-womarchy/0*.patch
