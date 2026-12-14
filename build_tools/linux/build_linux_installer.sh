#!/usr/bin/env bash
# The Windows launcher enters this same script on the selected WSL distribution.
set -euo pipefail
umask 022
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$root"
mode=build
case "${1:-}" in
    --prepare-only) mode=prepare ;;
    "") ;;
    *) echo "Usage: $0 [--prepare-only]" >&2; exit 2 ;;
esac
[[ $# -le 1 && "$(uname -s)" == Linux ]] || exit 2
python="${TPM_LINUX_PYTHON:-python3}"
for tool in "$python" flock rsync dpkg-deb mksquashfs unsquashfs readelf objdump curl make gcc g++; do
    command -v "$tool" >/dev/null || { echo "Missing Linux tool: $tool" >&2; exit 1; }
done
"$python" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info < (3,15) else "Use Python 3.11 to 3.14")'
case "$(stat -f -c %T /var/tmp)" in
    9p|drvfs|fuseblk|ntfs*) echo "Use a native Linux filesystem for /var/tmp" >&2; exit 1 ;;
esac
cache="${XDG_CACHE_HOME:-$HOME/.cache}/travel-photo-mapper/linux"
mkdir -p "$cache" build
exec 9>"$cache/build.lock"
flock -n 9 || { echo "Another Linux build is running." >&2; exit 1; }
exec > >(tee "build/linux-wsl-$mode.log") 2>&1
stage="$(mktemp -d /var/tmp/tpm-build.XXXXXXXX)"
trap 'rm -rf -- "$stage"' EXIT
export PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV
export TMPDIR="$stage"
echo "Preparing Linux dependencies on $(uname -m)"
rsync -r --relative --exclude='__pycache__/' --include='*/' --include='*.py' \
    --include='travel_photo_mapper.png' --include='splash.svg' --exclude='*' src/travel_photo_mapper "$stage/"
cp pyproject.toml LICENSE THIRD_PARTY_NOTICES.md requirements-release.lock "$stage/"
cp build_tools/decoder.py build_tools/release.py "$stage/"
mkdir "$stage/build_tools"
cp -r build_tools/hooks build_tools/licenses "$stage/build_tools/"
cp build_tools/launcher.py build_tools/linux/*.py "$stage/"
cd "$stage"
"$python" -m venv venv
py=venv/bin/python
# Keep downloads between builds, but never compile inside a user profile.
key="$("$py" -c 'import sys; print(sys.implementation.cache_tag)')-$(uname -m)"
inputs="$(sha256sum requirements-release.lock)"
wheels="$cache/locked-${inputs:0:16}-$key"
if [[ ! -f "$wheels/ready" ]]; then
    mkdir -p "$wheels"
    "$py" -m pip download --only-binary=:all: --quiet --dest "$wheels" --require-hashes -r requirements-release.lock
    touch "$wheels/ready"
fi
"$py" -m pip install --no-index --find-links "$wheels" --quiet --require-hashes -r requirements-release.lock
"$py" -m pip check
"$py" decoder.py "$wheels" "$mode"
export LD_LIBRARY_PATH="$stage/decoder"
"$py" build_linux.py "$root" "$cache" "$mode"
