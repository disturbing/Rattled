#!/usr/bin/env python3
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Makes random edits while `rattle build --unproved --baseline --incremental` or `--watch` runs, and compares each build with a
fresh one.

    random_edits.py COMPILER CRATES FOLDER [--watch] [--seed NUMBER] [--edits NUMBER] [--compare-only]

CRATES is the archive's lib/x86_64-windows/std.crates. Each run uses a private temporary directory under FOLDER.
After each edit:

- the session and the fresh build give the same answer, the same messages and the same bytes, or both leave no program;
- the program prints what this script expects of the edited source;
- no other file is left beside the program, but those of programs that still run.

Three of the edits come while programs of earlier builds run, two of them at once. Those have to go on, and to print what their
own source said. With --compare-only no program runs, for a compiler that writes Windows programs on another system."""

import argparse
import os
import queue
import random
import subprocess
import sys
import tempfile
import threading
import time

LIMIT = 120  # Seconds for one build, or one program.
EXTRAS = ("the library's threads", "the library's files", "the library's clock", "the library's floats")  # They come and go.
CANNOT_WATCH = ("no edit", "the program is gone", "the program is another file")

parser = argparse.ArgumentParser()
parser.add_argument("compiler")
parser.add_argument("crates")
parser.add_argument("folder")
parser.add_argument("--watch", action="store_true")
parser.add_argument("--seed", type=int, default=20261227)
parser.add_argument("--edits", type=int, default=40)
parser.add_argument("--compare-only", action="store_true")
options = parser.parse_args()
compiler = os.path.abspath(options.compiler)
# install.ps1 writes a byte order mark for Windows PowerShell. It isn't part of --library-crates.
with open(options.crates, encoding="utf-8-sig") as file:
    library = file.read().split("\n")
library = [it for it in library if it]
pick = random.Random(options.seed)


class Source:
    """What the program's three files say, and what it prints."""

    def __init__(self):
        self.count = 0
        self.functions = []  # Name, factor, term.
        self.step, self.is_swapped, self.words, self.table = 3, False, "a word", [1, 2, 3]
        self.extras, self.broken = set(), None
        for _ in range(4):
            self.add()

    def add(self):
        self.count += 1
        self.functions.insert(pick.randint(0, len(self.functions)), [f"f{self.count}", pick.randint(1, 99), pick.randint(0, 9999)])

    def files(self):
        fields = ["pub small: u8", "pub large: u64"]
        low = f"""pub const STEP: u64 = {self.step};
#[derive(Clone, Copy)]
pub struct Pair {{ {", ".join(reversed(fields) if self.is_swapped else fields)} }}
pub fn pair(it: u64) -> Pair {{ Pair {{ small: (it % 200) as u8, large: it * STEP }} }}
pub fn last<T: Copy>(all: &[T], other: T) -> T {{ match all.last() {{ Some(it) => *it, None => other }} }}
"""
        part = "".join(f"pub fn {name}(it: u64) -> u64 {{ let pair = low::pair(it); pair.large * {factor} + pair.small as u64 + {term} }}\n"
                       for name, factor, term in self.functions)
        calls = "".join(f'    println!("{name} {{}}", {name}({at}));\n' for at, (name, _, _) in enumerate(self.functions))
        part += f"#[unconfined]\npub fn print_all() {{\n{calls}}}\n"
        if self.broken == "part":
            part += "pub fn broken() -> u64 { missing() }\n"
        lines = []
        if "the library's threads" in self.extras:
            lines.append('    let thread = std::thread::spawn(|| part_of_thread());\n    println!("thread {}", thread.join());')
        if "the library's files" in self.extras:
            lines.append('    println!("file {}", std::fs::metadata("there is no such file").is_ok());')
        if "the library's clock" in self.extras:
            # Keep the clock import, but check the result against a fixed interval even if the process was suspended.
            lines.append('    let _ = std::time::Instant::now().elapsed();')
            lines.append('    let when = std::time::UNIX_EPOCH + std::time::Duration::from_secs(low::STEP);')
            lines.append('    println!("clock {}", when.duration_since(std::time::UNIX_EPOCH).unwrap().as_secs());')
        if "the library's floats" in self.extras:
            lines.append('    println!("float {}", (table.len() as f64 * 4.0).sqrt() > 1.0);')
        thread = "fn part_of_thread() -> u64 { COUNT.with(|it| { it.set(it.get() + 5); it.get() }) }\n" if "the library's threads" in self.extras else ""
        main = f"""mod part;
use std::cell::Cell;
static TABLE: [u64; {len(self.table)}] = {self.table};
thread_local! {{ static COUNT: Cell<u64> = const {{ Cell::new(low::STEP) }}; }}
{thread}
#[unconfined]
fn main() -> u8 {{
    if std::env::args().count() > 1 {{
        println!("waits");
        let mut line = String::new();
        let _ = std::io::stdin().read_line(&mut line);
    }}
    let table: Vec<u64> = TABLE.iter().copied().collect();
    println!("{self.words} {{}} {{}}", low::last(&table, 0), table.iter().sum::<u64>());
    COUNT.with(|it| it.set(it.get() + 1));
    println!("count {{}}", COUNT.with(|it| it.get()));
    part::print_all();
{chr(10).join(lines)}
    {"let wrong: u8 = true;" if self.broken == "main" else ""}
    7
}}
"""
        return {"low.rt": low, "main.rt": main, "part.rt": part}

    def prints(self):
        lines = [f"{self.words} {self.table[-1]} {sum(self.table)}", f"count {self.step + 1}"]
        for at, (name, factor, term) in enumerate(self.functions):
            lines.append(f"{name} {at * self.step * factor + at % 200 + term}")
        if "the library's threads" in self.extras:
            lines.append(f"thread {self.step + 5}")
        if "the library's files" in self.extras:
            lines.append("file false")
        if "the library's clock" in self.extras:
            lines.append(f"clock {self.step}")
        if "the library's floats" in self.extras:
            lines.append("float true")
        return lines

    def edit(self, kind):
        """Always changes a file, but for the kinds that only touch the program."""
        some = pick.choice(self.functions) if self.functions else None
        if kind == "a number":
            some[2] += pick.randint(1, 9999)
        elif kind == "a new function":
            self.add()
        elif kind == "a function goes":
            self.functions.remove(some)
            if not self.functions:
                self.add()
        elif kind == "another order":
            self.functions.append(self.functions.pop(0))
            self.add()
        elif kind == "a constant of the crate below":
            self.step += pick.randint(1, 50)
        elif kind == "a struct of the crate below":
            self.is_swapped = not self.is_swapped
        elif kind == "a longer text":
            self.words += " and " + "more " * pick.randint(1, 40) + "words"
        elif kind == "a shorter text":
            self.words = f"word {pick.randint(1, 10**9)}"
        elif kind == "a larger static":
            self.table = [pick.randint(0, 999) for _ in range(len(self.table) + pick.randint(1, 3000))]
        elif kind == "a smaller static":
            self.table = [pick.randint(0, 999) for _ in range(pick.randint(1, len(self.table) + 1))] + [1000 + self.count]
            self.count += 1
        elif kind in EXTRAS:
            self.extras ^= {kind}
        elif kind.startswith("an error"):
            self.broken = "main" if "main" in kind else "part"


KINDS = ["a number", "a new function", "a function goes", "another order", "a constant of the crate below",
         "a struct of the crate below", "a longer text", "a shorter text", "a larger static", "a smaller static",
         "an error in main", "an error in a module", *EXTRAS, *CANNOT_WATCH]


def command(output, *more):
    return [compiler, "build", "--unproved", "--target", "x86_64-windows", "--baseline", *more, "--crate-name", "app",
            "--output", output, *library, "low=low.rt,core", "app=main.rt,core,low,std"]


def write(files, old):
    changed = [name for name in files if old.get(name) != files[name]]
    # A session that watches could build between two files, and would answer twice.
    assert not old or len(changed) <= 1, changed
    for name, text in files.items():
        if name in changed:
            # In one step, so that a session which watches never sees half a file.
            with open(f"{folder}/new", "w", encoding="utf-8", newline="\n") as file:
                file.write(text)
            deadline = time.monotonic() + 2
            while True:
                try:
                    os.replace(f"{folder}/new", f"{folder}/{name}")
                    break
                except PermissionError:  # On Windows, while the compiler reads it.
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
    return files


class Session:
    def __init__(self):
        self.errors = open(f"{folder}/errors", "wb")
        self.process = subprocess.Popen(command("app.exe", "--watch" if options.watch else "--incremental"),
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, cwd=folder)
        self.answers, self.read = queue.Queue(), 0
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for line in self.process.stdout:
            self.answers.put(line.decode().strip())
        self.answers.put("nothing, and has ended")

    def ask(self):
        self.process.stdin.write(b"\n")
        self.process.stdin.flush()

    def answer(self):
        """The answer, and what it has said on its standard error since the last one."""
        try:
            answer = self.answers.get(timeout=LIMIT)
        except queue.Empty:
            answer = f"nothing in {LIMIT} seconds"
        with open(f"{folder}/errors", "rb") as file:
            file.seek(self.read)
            said = file.read()
        self.read += len(said)
        return answer, said


class Running:
    """A program that has started, and waits for a line before it prints the rest."""

    def __init__(self, expected):
        self.expected = expected
        self.process = subprocess.Popen([f"{folder}/app.exe", "wait"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=folder)
        self.first = self.process.stdout.readline().decode().strip()

    def end(self):
        if self.first != "waits" or self.process.poll() is not None:
            return f"a running program has stopped: {self.first!r}, {self.process.poll()}"
        out, _ = self.process.communicate(b"\n", timeout=LIMIT)
        lines = out.decode().splitlines()
        if lines != self.expected or self.process.returncode != 7:
            return f"a running program printed {lines} and ended with {self.process.returncode}, not {self.expected} and 7"
        return None


def content(name):
    try:
        with open(f"{folder}/{name}", "rb") as file:
            return file.read()
    except FileNotFoundError:
        return None


def check(session, source, running):
    """Compares a build with a fresh one. Gives what is wrong, and the time of the fresh build."""
    answer, said = session.answer()
    built = time.monotonic()
    wrong = []
    if os.path.exists(f"{folder}/fresh.exe"):
        os.remove(f"{folder}/fresh.exe")
    fresh = subprocess.run(command("fresh.exe"), stdin=subprocess.DEVNULL, capture_output=True, cwd=folder, timeout=LIMIT)
    time_of_fresh = time.monotonic() - built
    is_right = source.broken is None
    if (fresh.returncode == 0) != is_right:
        wrong.append(f"the fresh build ended with {fresh.returncode}: {fresh.stderr.decode()}")
    if answer != ("ok" if fresh.returncode == 0 else "failed"):
        wrong.append(f"it answered {answer}")
    if said != fresh.stderr:
        wrong.append(f"it said {said.decode()!r}, and a fresh build {fresh.stderr.decode()!r}")
    # Equality alone would accept two missing files in --compare-only mode, or two stale files after an error.
    program, reference = content("app.exe"), content("fresh.exe")
    if is_right and (not program or not reference):
        wrong.append("the session wrote no bytes" if not program else "the fresh build wrote no bytes")
    elif not is_right and (program is not None or reference is not None):
        wrong.append("the session left a program after an error" if program is not None else "the fresh build left a program after an error")
    elif program != reference:
        wrong.append("its program has other bytes than a fresh build's")
    if is_right and not wrong and not options.compare_only:
        ran = subprocess.run([f"{folder}/app.exe"], stdin=subprocess.DEVNULL, capture_output=True, cwd=folder, timeout=LIMIT)
        if ran.returncode != 7 or ran.stdout.decode().splitlines() != source.prints():
            wrong.append(f"its program printed {ran.stdout.decode()!r} and ended with {ran.returncode}, not {source.prints()} and 7")
    if is_right:  # A build that fails keeps the last program under another name until one succeeds, as on Linux.
        left = [it for it in os.listdir(folder) if it.startswith("app.exe.")]
        if len(left) != len(running):
            wrong.append(f"it left {left}, and {len(running)} programs run")
    return wrong, built, time_of_fresh


def main():
    mode = "--watch" if options.watch else "--incremental"
    print(f"{mode}, seed {options.seed}, {options.edits} edits", flush=True)
    kinds = [it for it in KINDS if not (options.watch and it in CANNOT_WATCH)]
    source, running, failures = Source(), [], 0
    # The programs of the builds at these places go on running: one, then two, then two of which one ends.
    starts = set() if options.compare_only else {options.edits // 3, options.edits // 3 + 1}
    ends = options.edits // 3 + 3
    written = write(source.files(), {})
    began = time.monotonic()
    session = Session()

    def report(what, outcome, began):
        nonlocal failures
        wrong, built, fresh = outcome
        failures += bool(wrong)
        line = f"{what}: {(built - began) * 1000:.0f} ms, fresh {fresh * 1000:.0f} ms"
        print(f"WRONG: {line}: " + "; ".join(wrong) if wrong else f"ok: {line}", flush=True)

    try:
        report("the first build", check(session, source, running), began)
        deck = []
        for number in range(options.edits):
            if source.broken:
                kind, source.broken = "the error goes", None
            else:
                if number in starts:
                    running.append(Running(source.prints()))
                deck = deck or pick.sample(kinds, len(kinds))
                kind = deck.pop()
                # An error leaves no program to run, and Windows lets nobody else write or remove a running one.
                is_near = any(it - 1 <= number <= it + 1 for it in starts)
                if (is_near and kind.startswith("an error")) or (running and kind in CANNOT_WATCH):
                    kind = "a number"
                source.edit(kind)
            if number == ends:
                for it in running:
                    wrong = it.end()
                    failures += wrong is not None
                    print(f"WRONG: {wrong}" if wrong else "ok: a program that ran meanwhile printed what its own source said", flush=True)
                running.clear()
            if kind == "the program is gone":
                os.remove(f"{folder}/app.exe")
            if kind == "the program is another file":
                with open(f"{folder}/app.exe", "wb") as file:
                    file.write(b"MZ, and no program")
            began = time.monotonic()
            written = write(source.files(), written)
            if not options.watch:
                session.ask()
            what = f"{number + 1}, {kind}" + (f", while {len(running)} of its programs run" if running else "")
            report(what, check(session, source, running), began)
        if options.watch:
            session.process.kill()
        else:
            session.process.stdin.close()
        code = session.process.wait(LIMIT)
        if not options.watch and code != (1 if source.broken else 0):
            failures += 1
            print(f"WRONG: the session ended with {code}")
        left = [it for it in os.listdir(folder) if it.startswith("app.exe.")]
        if left and not options.watch:
            failures += 1
            print(f"WRONG: the session left {left}")
    finally:
        for it in [session.process, *(it.process for it in running)]:
            if it.poll() is None:
                it.kill()
                it.wait(LIMIT)
        session.errors.close()
    print(f"{failures} failed", flush=True)
    return min(failures, 1)


os.makedirs(options.folder, exist_ok=True)
# Windows may hold a program's file for a moment after it has ended. That it stays then says nothing about the builds.
with tempfile.TemporaryDirectory(dir=os.path.abspath(options.folder), ignore_cleanup_errors=True) as folder:
    sys.exit(main())
