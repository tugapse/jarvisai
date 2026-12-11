#!/bin/sh
# The Brain Server in a container: `ai server`, the same as `ai service` runs on the host.
#   (no arguments)       ai server [--relay $JARVIS_RELAY_URL]
#   ai ARGS...           any other ai command (pairing, totp-setup, frontend, fallback...)
#   anything else        run as is (sh, python...)
set -e
AI="python3 -X faulthandler /opt/jarvis/src/ai/main.py"

if [ -z "$HOME" ] || [ "$HOME" = "/" ] || [ ! -w "$HOME" ]; then
    echo "jarvis: HOME ($HOME) is not writable by uid $(id -u): check JARVIS_HOME and JARVIS_UID in docker/.env" >&2
    exit 1
fi

if [ "$#" -eq 0 ]; then
    if [ -n "$JARVIS_RELAY_URL" ]; then
        exec $AI server --relay "$JARVIS_RELAY_URL"
    fi
    exec $AI server
fi
if [ "$1" = "ai" ]; then
    shift
    exec $AI "$@"
fi
exec "$@"
