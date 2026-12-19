#!/usr/bin/env bash
# Build the binding shim (src/shim/pqcshim.c) against the pinned liboqs. Run after install_liboqs.sh.
set -euo pipefail
PREFIX="${OQS_INSTALL_PATH:-$(pwd)/.local/liboqs}"
LIB="$PREFIX/lib"; [[ -d "$LIB" ]] || LIB="$PREFIX/lib64"
case "$(uname -s)" in Darwin) EXT=dylib ;; *) EXT=so ;; esac
"${CC:-cc}" -O2 -fPIC -shared -Wall -Wextra -I"$PREFIX/include" src/shim/pqcshim.c \
  -L"$LIB" -loqs -Wl,-rpath,"$LIB" -o "$PREFIX/libpqcshim.$EXT"
echo "built $PREFIX/libpqcshim.$EXT"
