# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""The programs that edit_bench.py builds, and the edits that it makes to them.

`files(program)` is a program as it starts, and `files(program, edit, turn)` is the same after one edit. Every
turn's edit differs from every other's, so no build can answer from an earlier one. Each edit changes what the
program prints, so a build that misses it is seen.
"""

# The modules of the larger program.
MODULES = 40

EDITS = ["constant", "body", "function"]

SMALL = """\
const SCALE: u64 = {scale};

fn mix(x: u64) -> u64 {{
    {body}
}}
{added}
fn main() {{
    let mut sum = 0u64;
    for i in 0..10u64 {{
        sum = mix(sum.wrapping_add(i));
    }}
    println!("{{}}", {result});
}}
"""

# One module of the larger program.
MODULE = """\
pub const SCALE: u64 = {scale};

#[derive(Clone, Copy)]
pub struct Point {{
    pub x: u64,
    pub y: u64,
}}

#[derive(Clone, Copy)]
pub enum Step {{
    Add(u64),
    Turn,
    Scale(u64),
}}

pub trait Weigh {{
    fn weight(&self) -> u64;
}}

impl Weigh for Point {{
    fn weight(&self) -> u64 {{
        self.x.wrapping_mul(SCALE).wrapping_add(self.y)
    }}
}}

fn heavier<T: Weigh + Copy>(a: T, b: T) -> T {{
    if a.weight() < b.weight() {{ b }} else {{ a }}
}}

fn apply(at: Point, step: Step) -> Point {{
    match step {{
        Step::Add(n) => Point {{ x: at.x.wrapping_add(n), y: at.y }},
        Step::Turn => Point {{ x: at.y, y: at.x }},
        Step::Scale(n) => Point {{ x: at.x.wrapping_mul(n), y: at.y.wrapping_add(SCALE) }},
    }}
}}

fn steps(seed: u64) -> Vec<Step> {{
    let mut all = Vec::new();
    for i in 0..12u64 {{
        all.push(match i % 3 {{
            0 => Step::Add(seed.wrapping_add(i)),
            1 => Step::Turn,
            _ => Step::Scale(i.wrapping_add(SCALE)),
        }});
    }}
    all
}}

fn walk(seed: u64) -> Point {{
    let all = steps(seed);
    let mut at = Point {{ x: seed, y: {index} }};
    let mut best = at;
    let mut i = 0;
    while i < all.len() {{
        at = apply(at, all[i]);
        best = heavier(best, at);
        i += 1;
    }}
    best
}}

fn fold(values: &[u64]) -> u64 {{
    let mut sum = 0u64;
    for i in 0..values.len() {{
        sum = sum.rotate_left(7) ^ values[i];
    }}
    sum
}}

fn mix(x: u64) -> u64 {{
    {body}
}}
{added}
pub fn run(seed: u64) -> u64 {{
    let best = walk(seed);
    let values = [best.x, best.y, best.weight(), mix(seed)];
    let sum = fold(&values).wrapping_add(SCALE);
    {result}
}}
"""

# The module of the larger program that the edits change.
EDITED = MODULES // 2


def parts(edit, turn):
    """What fills a template's holes: as it starts, or after `edit` of this turn."""
    words = {"scale": "3", "body": "x.wrapping_mul(31).wrapping_add(SCALE)", "added": "", "result": "sum"}
    if edit == "constant":
        words["scale"] = str(1000 + turn)
    elif edit == "body":
        words["body"] = ("let y = x ^ (x >> 7);\n    y.wrapping_mul(%d).wrapping_add(SCALE)"
                         % (1001 + 2 * turn))
    elif edit == "function":
        words["added"] = ("\nfn added_%d(x: u64) -> u64 {\n    x.wrapping_mul(7).wrapping_add(%d)\n}\n"
                          % (turn, 1000 + turn))
        words["result"] = "added_%d(sum)" % turn
    elif edit is not None:
        raise ValueError("no edit %s" % edit)
    return words


def small(edit=None, turn=0):
    return {"app.rt": SMALL.format(**parts(edit, turn))}


def larger(edit=None, turn=0):
    root = "".join("mod m%d;\n" % i for i in range(MODULES))
    root += "\nfn main() {\n    let mut sum = 0u64;\n"
    root += "".join("    sum = sum.rotate_left(3) ^ m%d::run(sum);\n" % i for i in range(MODULES))
    root += '    println!("{}", sum);\n}\n'
    out = {"app.rt": root}
    for i in range(MODULES):
        words = parts(edit, turn) if i == EDITED else parts(None, 0)
        out["m%d.rt" % i] = MODULE.format(index=i, **words)
    return out


PROGRAMS = {"small": small, "larger": larger}


def files(program, edit=None, turn=0):
    """{file name: text} of a program. The root is app.rt."""
    return PROGRAMS[program](edit, turn)
