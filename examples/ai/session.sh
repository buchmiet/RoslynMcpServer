#!/usr/bin/env bash
set -euo pipefail
PROJ="${1:?absolute path to csproj or sln}"
../../tools/ai/roslyn-ai.sh --session "$PROJ" type System.String 10