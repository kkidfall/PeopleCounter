#!/bin/zsh
# Keep the Mac app's profiles and history with this project on each launch.
set -eu
cd -- "${0:A:h}"
umask 077
export HOME="$PWD/.local/desktop"
export TMPDIR="$HOME/tmp"
/bin/mkdir -p "$TMPDIR"
exec /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))(deny network-inbound network-bind (local ip "*:*"))(allow network-bind network-inbound (local ip "localhost:*"))(allow network-outbound (remote ip "localhost:*"))' "$PWD/dist/0.9.16/People Counter.app/Contents/MacOS/PeopleCounter"
