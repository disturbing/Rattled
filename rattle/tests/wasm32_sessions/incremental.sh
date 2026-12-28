#!/usr/bin/env bash
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# incremental.sh COMPILER INCREMENTAL_PY: fixed seeds, for `--incremental` and then for `--watch`.
set -euo pipefail

run() {
  python3 -B "$script" "$compiler" --seed "$1" --edits 300 --folder "$TEST_TMPDIR/$1" "${@:2}"
}

compiler=$1 script=$2
run 1
run 2
run 3 --names
run 4 --watch
run 5 --watch
