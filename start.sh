#!/bin/sh
# Start AgentBridge on Mac or Linux:  ./start.sh
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then exec python3 start.py "$@"; fi
if command -v python >/dev/null 2>&1; then exec python start.py "$@"; fi
echo "Python 3 is not installed. Get it from https://www.python.org/downloads/ and run ./start.sh again."
exit 1
