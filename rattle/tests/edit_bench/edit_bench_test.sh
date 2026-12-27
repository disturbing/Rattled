#!/bin/sh
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Its argument is the compiler.
exec python3 -B tests/edit_bench/edit_bench_test.py "$@"
