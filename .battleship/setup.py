#!/usr/bin/env python3
"""Makes a new worktree ready to prove: its compiler in rattle/build, and Bazel's settings in rattle/user.bazelrc.

The compiler is the one that full.yml on main published for these sources, and `toolchain.py find` checks who signed it. If
nobody has published theirs yet, build-from-published.sh makes it from the newest, as in CI. GitHub needs no login for this.

All worktrees of a user share the results of builds and proofs in ~/.cache/rattled. Whoever can write there can forge a
result, so what a worktree has proved counts only until CI has proved it.

It needs x86-64 Linux with AVX2, gcc, gh, jq, Python 3.11 and Bazelisk as `bazel`, and rustup too where antt/ has changed.
"""

import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github/scripts"))
import toolchain  # noqa: E402

REPOSITORY = "disturbing/rattled"
# Results that nobody has used for so long are deleted.
DAYS = 14


def api(path, query):
    """What `gh api PATH --jq QUERY` prints, which wants a login even for what is public."""
    pages, url = b"", f"https://api.github.com/{path}"
    while url:
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                pages += response.read()
                link = [it for it in response.headers.get("Link", "").split(",") if 'rel="next"' in it]
        except urllib.error.URLError as error:
            raise toolchain.Wrong(f"{url}: {error}") from error
        url = link[0].split(">")[0].strip(" <") if link else None
    return subprocess.run(["jq", "-r", query], input=pages, check=True, stdout=subprocess.PIPE).stdout.decode()


def public(*words):
    """Runs the commands of gh that toolchain.find gives, without a login."""
    match words:
        case ["api", *options, "--jq", query]:
            return api(options[-1], query)
        case ["release", "download", tag, "--repo", repository, "--pattern", name, "--dir", folder]:
            toolchain.download(f"https://github.com/{repository}/releases/download/{tag}/{name}", Path(folder) / name)
            return ""
        case ["attestation", "verify", path, *_]:
            if "--bundle" not in words:
                # gh asks for a login only to get these. What it checks is the same.
                bundle = Path(path).with_suffix(".jsonl")
                digest = toolchain.sum_of(path)
                signed = api(f"repos/{REPOSITORY}/attestations/sha256:{digest}", ".attestations[].bundle | @json")
                bundle.write_text(signed, encoding="utf-8")
                words = [*words, "--bundle", str(bundle)]
            return toolchain.gh(*words)
    raise toolchain.Wrong(f"no way to run gh {' '.join(words)} without a login")


def remove(folder):
    # Bazel takes the right to write from its folders.
    for place, _, _ in os.walk(folder):
        os.chmod(place, 0o700)
    shutil.rmtree(folder)


def drop_old(outputs):
    """Deletes Bazel's output of worktrees that are gone."""
    with (outputs / "setup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for note in outputs.glob("*/DO_NOT_BUILD_HERE"):
            if not Path(note.read_text(encoding="utf-8").strip()).exists():
                # Its server may still wait for work.
                subprocess.run(["bazel", f"--output_base={note.parent}", "shutdown"], cwd=ROOT / "rattle", check=True)
                remove(note.parent)


def main():
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rattled"
    outputs = cache / "bazel"
    outputs.mkdir(parents=True, exist_ok=True)
    (ROOT / "rattle/user.bazelrc").write_text(
        f'startup "--output_user_root={outputs}"\n'
        f'build "--disk_cache={cache / "results"}"\n'
        f"build --experimental_disk_cache_gc_max_age={DAYS}d\n",
        encoding="utf-8",
    )
    drop_old(outputs)

    build = ROOT / "rattle/build"
    wanted = toolchain.compiler_key()
    with tempfile.TemporaryDirectory() as folder:
        tag = toolchain.find(REPOSITORY, Path(folder), wanted, public)
        if not tag:
            raise toolchain.Wrong("no compiler is published")
        toolchain.fetch(REPOSITORY, tag, toolchain.sum_of(Path(folder) / "manifest.json"), build / "seed")
    if tag == toolchain.tag_of(wanted):
        shutil.copy(build / "seed/rattle", build / "rattle")
        print(f"The compiler is {tag}, as published")
    else:
        print(f"Nobody has published this compiler, so {tag} builds it", flush=True)
        subprocess.run([ROOT / ".github/scripts/build-from-published.sh"], check=True)


if __name__ == "__main__":
    try:
        main()
    except toolchain.Wrong as error:
        sys.exit(f"error: {error}")
