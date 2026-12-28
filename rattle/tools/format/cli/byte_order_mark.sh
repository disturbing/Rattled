#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# byte_order_mark.sh FORMAT: a file with a byte order mark formats as it does without one, and keeps it.
set -euo pipefail

format=$(realpath "$1")
cd "$TEST_TMPDIR"
mark=$'\xef\xbb\xbf'
messy='fn  f( ){}'

printf '%s\n' "$messy" > plain.rt
printf '%s%s\n' "$mark" "$messy" > marked.rt
"$format" plain.rt marked.rt
printf 'fn f() {}\n' | cmp - plain.rt
{ printf '%s' "$mark" && cat plain.rt; } > expected
cmp expected marked.rt

"$format" marked.rt
cmp expected marked.rt
