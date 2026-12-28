#!/bin/sh
# Runs a command at low CPU priority so a long build or extraction never starves the machine: tools/lowprio.sh axle build -O 3
exec cmd.exe //c start "" //low //b //wait "$@"
