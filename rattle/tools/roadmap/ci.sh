#!/usr/bin/env bash
# Copyright 2027 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# Requires checkout with fetch-depth: 0 so that the approved small list is available.
set -euo pipefail
cd "$(dirname "$0")/../../.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git show refs/remotes/origin/goals:GOALS.md > "$work/small.md"
bash rattle/tools/roadmap/build-reader.sh "$work/reader"
RATTLE="$work/reader" python3 -I -B rattle/tools/roadmap/test_update.py
python3 -I -B rattle/tools/roadmap/update.py --compiler "$work/reader" \
    --small-list "$work/small.md" --compare-legacy --check
