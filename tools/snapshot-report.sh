#!/usr/bin/env bash
# Disposable Arch container only. stdout is a compatibility report (empty means
# success); routine pacman output must not become a false rebuild-needed issue.
set -euo pipefail
export LC_ALL=C
log=$(mktemp)
trap 'rm -f "$log"' EXIT
root=$(cd "$(dirname "$0")/.." && pwd)
if ! pacman -Syyuu --noconfirm >"$log" 2>&1; then
  echo '- moving the container to the snapshot failed'
  echo '```'; tail -n 40 "$log"; echo '```'
elif ! pacman -S --noconfirm womarchy/aquamarine womarchy/hyprland womarchy/mesa \
    womarchy/vulkan-dzn womarchy/womarchy-session omarchy/omarchy-hyprland-titlebars \
    hyprland-guiutils hyprtoolkit xdg-desktop-portal-hyprland >"$log" 2>&1; then
  echo '- **our packages no longer install on this snapshot:**'
  echo '```'; tail -n 40 "$log"; echo '```'
else
  if ! pacman -T womarchy-hyprland-backend womarchy-aquamarine-backend >"$log" 2>&1; then
    echo '- **the published packages do not advertise both Womarchy backends:**'
    echo '```'; tail -n 40 "$log"; echo '```'
  fi
  missing=$(
    for f in /usr/bin/Hyprland /usr/lib/libaquamarine.so /usr/lib/libgallium-*.so /usr/lib/libvulkan_dzn.so; do
      if linked=$(ldd "$f" 2>&1); then
        # grep returns 1 for a healthy library: that is not a shell error.
        if grep -q 'not found' <<<"$linked"; then
          grep 'not found' <<<"$linked" | sed "s|^|$f: |"
        fi
      else
        printf '%s: ldd failed: %s\n' "$f" "$linked"
      fi
    done
  )
  if [[ -n $missing ]]; then
    echo '- **libraries our packages need are gone from this snapshot:**'
    echo '```'; printf '%s\n' "$missing"; echo '```'
  fi
fi

# A newer Omarchy recipe may still link against our old binaries. Report it too,
# including pkgrel-only bumps, which can carry downstream fixes or ABI rebuilds.
for pkg in hyprland aquamarine; do
  ref="$root/linux/packages/ref/$pkg.PKGBUILD"
  base=$(awk -F= '$1 == "pkgver" {ver=$2} $1 == "pkgrel" {rel=$2} END {print ver "-" rel}' "$ref")
  if ! info=$(pacman -Si "omarchy/$pkg" 2>&1); then
    printf -- '- could not read the stable Omarchy version of `%s`\n' "$pkg"
    continue
  fi
  current=$(awk '$1 == "Version" { print $3; exit }' <<<"$info")
  if [[ $current != "$base" ]]; then
    printf -- '- `%s`: Womarchy sources are based on `%s`, stable Omarchy offers `%s`\n' "$pkg" "$base" "$current"
  fi
done
