#!/usr/bin/env bash
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# serve.sh COMPILER SERVE_PY
set -euo pipefail

exec python3 -B "$2" "$1" "$TEST_TMPDIR/serve"
