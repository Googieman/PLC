#!/usr/bin/env bash
# Portable user-space build for this x86_64 Linux laptop. No system install.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -m)" == x86_64 ]] || { echo 'Use system LinuxCNC on this architecture.'; exit 1; }
mkdir -p .localcnc
cd .localcnc
exec 7>capture.lock
flock -n 7 || { echo 'A recording is active.'; exit 1; }
package() {
  local file="$1" path="$2" hash="$3"
  if [[ ! -e "$file" ]]; then
    curl -fLsS --retry 2 "https://deb.debian.org/debian/pool/main/$path" -o "$file.tmp"
    mv "$file.tmp" "$file"
  fi
  echo "$hash  $file" | sha256sum -c -
  ar p "$file" data.tar.xz | tar -xJ ./usr
}
package linux.deb l/linuxcnc/linuxcnc-uspace_2.9.4-2+deb13u1_amd64.deb b4b8bbefab20e7d3cc797cd3285091eb15a63e0982cca3135d1d4325ce0f8c88
package gtk.deb 'g/gtk+2.0/libgtk2.0-0t64_2.24.33-7_amd64.deb' d32dbd0327a9132ec895d350a70852688a9f481f1733a2cf4ef40642181dae8b
package edit.deb 'libe/libedit/libedit2_3.1-20250104-1_amd64.deb' b002ea172b9c1e34a67bc497c523c67bb74c3f0a4e98113cb083990a1f1d3bfe
ln -sfn usr lc
# Relocate two hard-coded install directories in the local copies. No root privileges.
python3 - <<'PY'
from pathlib import Path
for name in ('halcmd','rtapi_app'):
    path=Path('usr/bin')/name
    original=path.read_bytes()
    local=original.replace(b'/usr/bin',b'./lc/bin').replace(b'/usr/lib/linuxcnc',b'./lc/lib/linuxcnc')
    assert len(original)==len(local) and b'./lc/bin' in local
    path.write_bytes(local)
PY
export LD_LIBRARY_PATH="$PWD/usr/lib:$PWD/usr/lib/x86_64-linux-gnu"
if ldd usr/bin/{halcmd,rtapi_app,classicladder,halsampler} | grep 'not found'; then
 echo 'Some shared libraries are missing. Check README.md.'; exit 1
fi
echo 'Local LinuxCNC ready for POSIX simulation.'
