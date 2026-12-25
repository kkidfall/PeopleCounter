#!/bin/sh
# Offline rehearsal for an already vetted extracted Mac .app or Linux package.
set -eu
umask 077
if [ "$#" != 1 ]; then
    printf '%s\n' "Pass the path to People Counter.app on Mac or the people-counter package directory on Linux." >&2
    exit 2
fi
target=$(CDPATH= cd -- "$1" && pwd -P)
check_files() {
    test -f app/entry.py
    test -f SHA256SUMS
    case "$platform" in
        Darwin-arm64) /usr/bin/shasum -a 256 -c SHA256SUMS >/dev/null ;;
        Linux-x86_64) sha256sum --check --strict --quiet SHA256SUMS ;;
    esac
    printf '%s\n' "Packaged file checks passed on $platform."
}
platform="$(uname -s)-$(uname -m)"
case "$platform" in
    Darwin-arm64)
        /usr/bin/codesign --verify --deep "$target"
        (cd "$target/Contents/Resources" && check_files)
        launcher="$target/Contents/MacOS/PeopleCounter"
        ;;
    Linux-x86_64)
        (cd "$target" && check_files)
        launcher="$target/PeopleCounter"
        ;;
    *)
        printf '%s\n' "Unsupported test platform $platform." >&2
        exit 2
        ;;
esac
test -x "$launcher"
"$launcher" --self-test
"$launcher" --test-feeds
printf '%s\n' 'CPU inference and three generated feeds passed. No camera or live stream was opened.'
