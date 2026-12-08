#!/bin/sh
if command -v python >/dev/null 2>&1; then
    exec python "$(dirname "$0")/rtb_design_deps.py" "$@"
fi
exec python3 "$(dirname "$0")/rtb_design_deps.py" "$@"
