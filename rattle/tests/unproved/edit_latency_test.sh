#!/bin/sh
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Exercise the harness without benchmarking the machine running the test.
exec python3 -B tests/unproved/test_edit_latency.py
