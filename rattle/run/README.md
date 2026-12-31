# rattle-run

`rattle-run FILE.rt [ARGS...]` builds a Rattle file and runs it, to use Rattle as a script language. It builds with runtime
checks (`--unproved --checks all`), so no theorem covers what it builds.

    rattle-run [--library NAME=FOLDER]... FILE.rt [ARGS...]

`build.sh TOOLCHAIN OUT` builds it, and `test.sh TOOLCHAIN` tests it. `src/main.rt` says what it does.

## Libraries that a script names

A script can name its libraries itself, so that `rattle run script.rt` is enough:

```rust
//! rattle-run: library omni_json=../core/omni_json
//! rattle-run: library tools=tools
```

One library a line, in the script's leading `//!` block, before which only a `#!` line, blank lines and `//` comments may
stand. FOLDER counts from the script's own folder, not from the current one. Each library sees those above it, so name
what others need first. A `--library` with the same name is taken instead of the line, and one with another name comes
after all of these. Any other word after `rattle-run:`, a name given twice, or a folder that isn't a library is an error
that names the line.

## Files of one system

For a module `NAME`, in the script's folder and in each `--library` folder, the first of these that is there is taken:

1. `NAME.<arch>-<os>.rt`, for one of `arm64-macos`, `x86_64-macos`, `aarch64-linux` and `x86_64-linux`;
2. `NAME.<os>.rt`, for `macos` or `linux`;
3. `NAME.rt`.

The other two of the three are left out. The script's own file, which you name, is never replaced. Messages name the file
that was taken.

The compiler by itself knows fewer of these names: `rattle build` takes `NAME.arm64-macos.rt`, `NAME.aarch64-linux.rt` and
`NAME.x86_64-macos.rt`, but not `NAME.macos.rt`, `NAME.linux.rt` or `NAME.x86_64-linux.rt`.
