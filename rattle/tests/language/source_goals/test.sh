#!/bin/bash
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export RATTLE="$1" TMPDIR="$TEST_TMPDIR"
exec python3 -I -B "$2"
