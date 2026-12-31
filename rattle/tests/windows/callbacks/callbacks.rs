// Copyright 2026 Open Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! A DLL that calls back into the program that loaded it. `run.sh` builds it with rustc.

use std::hint::black_box;

/// Calls `f` with more arguments than Windows passes in registers, again and again, while values that this function keeps
/// in the registers of its own stay alive. Returns the sum of what `f` returns, or 0 if one of the values changed.
#[unsafe(no_mangle)]
pub extern "C" fn call_here(f: extern "C" fn(u64, u64, u64, u64, u64, u64) -> u64, rounds: u64) -> u64 {
    let kept: [u64; 12] = black_box(std::array::from_fn(|i| 1000 + i as u64));
    let floats: [f64; 12] = black_box(std::array::from_fn(|i| i as f64 + 0.5));
    let [a, b, c, d, e, g, h, i, j, k, l, m] = kept;
    let [n, o, p, q, r, s, t, u, v, w, x, y] = floats;
    let mut sum = 0u64;
    for round in 0..rounds {
        sum = sum.wrapping_add(f(round, 2, 3, 4, 5, 6));
    }
    let same = [a, b, c, d, e, g, h, i, j, k, l, m] == std::array::from_fn(|i| 1000 + i as u64)
        && [n, o, p, q, r, s, t, u, v, w, x, y] == std::array::from_fn(|i| i as f64 + 0.5);
    if same { sum } else { 0 }
}

/// A callback with floating-point arguments, one of them on the stack.
#[unsafe(no_mangle)]
pub extern "C" fn call_floats(f: extern "C" fn(f64, u64, f32, u64, f64, f32) -> f64) -> f64 {
    f(1.5, 2, 3.25, 4, 5.5, 6.75)
}

/// Calls `f` on a thread that this DLL starts, as a driver does.
#[unsafe(no_mangle)]
pub extern "C" fn call_elsewhere(f: extern "C" fn(u64) -> u64) -> u64 {
    std::thread::spawn(move || f(1)).join().unwrap_or(0)
}
