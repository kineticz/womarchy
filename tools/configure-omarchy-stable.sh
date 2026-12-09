#!/usr/bin/env bash
# Configure a disposable x86_64 CI container, not the running desktop.
set -euo pipefail
snapshot=https://stable-mirror.omarchy.org
omarchy=https://pkgs.omarchy.org/stable/x86_64
key_revision=fe3df6cc33ba8982605250a3df8fdc8f305763f0
keys=(0C370F6E842C95CE724A651F8421F6BC798B6132 40DFB630FF42BCFFB047046CF0134EE680CAC571)
keyring=$(mktemp)
trap 'rm -f "$keyring"' EXIT
curl -fsSL "https://raw.githubusercontent.com/omacom/omarchy-pkgs/$key_revision/pkgbuilds/omarchy-keyring/omarchy.gpg" -o "$keyring"
export LC_ALL=C
fingerprints=$(gpg --show-keys --with-colons "$keyring" | awk -F: '
  $1 == "pub" { primary = 1; next }
  primary && $1 == "fpr" { print $10; primary = 0 }
' | sort -u)
[[ $fingerprints == "$(printf '%s\n' "${keys[@]}")" ]] || { echo 'Unexpected Omarchy keyring' >&2; exit 1; }
pacman-key --init
pacman-key --populate archlinux
pacman-key --add "$keyring"
pacman-key --lsign-key "${keys[@]}"
printf 'Server = %s/$repo/os/$arch\n' "$snapshot" > /etc/pacman.d/mirrorlist
sed -i "/^\[core\]/i [omarchy]\\nSigLevel = PackageRequired DatabaseOptional\\nServer = $omarchy\\n" /etc/pacman.conf
