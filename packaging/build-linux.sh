#!/usr/bin/env bash
# Builds CLOVE's Linux packages into dist/:  packaging/build-linux.sh 0.3.0 [deb rpm archlinux]
# Needs: git, nfpm (go install github.com/goreleaser/nfpm/v2/cmd/nfpm@latest), and for Clove Notch: Rust, Node and
# the WebKitGTK headers (install.sh prints the package names). Set SKIP_NOTCH=1 to package without the notch.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"; cd "$root"
export VERSION="${1:?usage: build-linux.sh VERSION [formats…]}"; shift || true
formats=("$@"); [ ${#formats[@]} -eq 0 ] && formats=(deb rpm archlinux)
case "$(uname -m)" in x86_64) export ARCH=amd64;; aarch64|arm64) export ARCH=arm64;; *) export ARCH="$(uname -m)";; esac

rm -rf build/stage && mkdir -p build/stage build/notch dist
# Only what git tracks, so your own .env, tasks and logs never end up in a package.
git archive --format=tar HEAD assistant LICENSE README.md | tar -x -C build/stage
rm -rf build/stage/assistant/tests

if [ "${SKIP_NOTCH:-}" != 1 ] && [ ! -x build/notch/clove-notch ]; then
  (cd notch && npm ci --no-audit --no-fund && npx tauri build --no-bundle)
  install -m755 notch/target/release/clove-notch notch/target/release/clove-notch-hook build/notch/
fi
cfg=packaging/linux/nfpm.yaml
if [ ! -x build/notch/clove-notch ]; then
  # No notch: package without those two files.
  cfg=build/nfpm-nonotch.yaml
  python3 - "$root" <<'PY'
import re, sys
s = open(sys.argv[1] + "/packaging/linux/nfpm.yaml").read()
s = re.sub(r"  # Clove Notch.*?(?=\noverrides:)", "", s, flags=re.S)
open(sys.argv[1] + "/build/nfpm-nonotch.yaml", "w").write(s)
PY
fi
for f in "${formats[@]}"; do
  nfpm package --config "$cfg" --packager "$f" --target dist/
done
ls -l dist/
