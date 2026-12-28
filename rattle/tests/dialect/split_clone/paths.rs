// Copyright 2026 d-rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! Earlier and simultaneous derives copy. Array and slice clones also have
//! to respect a field-wise derive, even when the wrapper implements `Copy`.

#[derive(Copy, Default)]
struct Field(u8);

impl Clone for Field {
    fn clone(&self) -> Self {
        println!("clone {}", self.0);
        *self
    }
}

#[derive(Clone, Copy)]
struct Together(Field);

#[derive(Copy)]
#[derive(Clone)]
struct Earlier(Field);

#[derive(Default, Clone)]
#[derive(Copy)]
struct Later(Field);

#[derive(Clone)]
#[derive(core::marker::Copy)]
struct Qualified<const N: usize>(Field);

fn main() {
    println!("{}", Together(Field(2)).clone().0.0);
    println!("{}", Earlier(Field(3)).clone().0.0);
    println!("{}", [Later(Field(4))].clone()[0].0.0);
    println!("{}", [Later(Field(5))].to_vec()[0].0.0);
    println!("{}", Qualified::<1>(Field(6)).clone().0.0);
}
