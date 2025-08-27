#!/usr/bin/env bash
set -euo pipefail
PROJ="${1:?absolute path to csproj or sln}"
sed "s|\$ABS_PROJ|$PROJ|g" ../../examples/ai/batch.txt | ../../tools/ai/roslyn-ai.sh --batch