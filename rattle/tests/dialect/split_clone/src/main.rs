// Copyright 2026 d-rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! A later `derive(Copy)` cannot make the wrapper skip its field's `clone`.

#[derive(Copy)]
struct Field(u8);

impl Clone for Field {
    fn clone(&self) -> Self {
        println!("clone");
        *self
    }
}

#[derive(Clone)]
#[derive(Copy)]
struct Wrapper(Field);

fn main() {
    let cloned = Wrapper(Field(1)).clone();
    println!("{}", cloned.0.0);
}
