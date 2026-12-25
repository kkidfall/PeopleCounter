#!/bin/zsh
# Verify and checkpoint a fresh local preview. Keep the build and test process offline.
set -eu
cd -- "${0:A:h}"
umask 077
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
exec /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))(deny network-inbound network-bind (local ip "*:*"))(allow network-bind network-inbound (local ip "localhost:*"))(allow network-outbound (remote ip "localhost:*"))' "$PWD/.venv-mac-retry/bin/python" -B -u local_build.py "$@"
