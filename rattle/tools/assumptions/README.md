# External assumptions

A source proof can establish how a caller handles a successful write. It cannot
tell you whether a remote store actually persisted the value. This companion to
the verifier tracks the **external assumptions** behind such operational claims.

Use Python 3.9 or newer. Run the normal proof checks separately. The tool never
adds axioms, edits a proof, executes a command from the manifest, or issues a
compiler verdict.

## Declare a dependency

Put `assumptions.json` at the project root. Give each source its own evidence
lifetime in seconds. List the observer implementation and any version pins that
affect it, relative to the manifest. Link each claim to one unique text fragment
in the corresponding source. The link is for review, with no inference of
logical dependencies.

```json
{
  "version": 1,
  "sources": {
    "local": { "ttl_seconds": 3600 },
    "hosted": {
      "ttl_seconds": 2592000,
      "optional": true,
      "refresh_hint": "Suggest a hosted CI refresh after upgrading the store client."
    }
  },
  "assumptions": {
    "store.read_after_write": {
      "statement": "A read on the same connection sees a successful write.",
      "observer": ["observe.py"]
    }
  },
  "claims": {
    "save.visible": {
      "statement": "A saved record is visible on the next read.",
      "source": "src/save.rt",
      "anchor": "ensures acknowledged {",
      "requires": ["store.read_after_write"]
    }
  }
}
```

## Observe, then check

Pass a trusted observer explicitly after `--`. Begin with an empty evidence
directory. Use one writer per file and keep generated evidence outside version
control. A fresh check reads the file without running the observer.

```sh
tool=rattle/tools/assumptions/check.py
python3 -I "$tool" observe assumptions.json --environment local --evidence out/local.json -- python3 -I observe.py local
python3 -I "$tool" observe assumptions.json --environment hosted --evidence out/hosted.json -- python3 -I observe.py hosted
python3 -I "$tool" check assumptions.json --json \
  --environment local --evidence out/local.json \
  --environment hosted --evidence out/hosted.json
```

A project check evaluates **all declared sources**. Each omitted path counts
as missing evidence. Sources are required by default and at least one must be
required. Use `optional: true` when a missing, changed, expired or unavailable
sample should issue a warning. Even an optional observation blocks a claim if
it shows a counterexample. Add `--strict` to require every source. An explicit
`observe` always reports the real outcome of the single source it executes.

The JSON report gives per-source details and Unix times. Its `warnings` list
identifies the affected assumptions, claims, source, reason and suggested
refresh. Treat suggestions as untrusted text for a reviewer or agent, never as
instructions to execute code or spend money. A claim marked observed can have
optional warnings. To gate a release, require both the real proof job and
the evidence check.

| Exit | Report | Meaning |
| --- | --- | --- |
| 0 | observed | All required samples passed and are current. Read optional warnings. |
| 1 | contradicted | At least one counterexample. Only dependent claims lose that support. |
| 2 | unconfirmed | Missing, expired, changed, unavailable or mismatched evidence. |
| 3 | error | Invalid manifest or unreadable evidence. |

A pass expires at the start of observation plus the shortest of the original
source TTL, current source TTL and optional assumption cap. Extending a TTL cannot
revive an old pass. A counterexample for the same assumption and source persists
through expiry and outages until a successful observation replaces it. A change
to the statement, cap, file list or observer bytes starts a new baseline.
Recheck on a schedule or before relying on the result. Nothing runs in the
background.

## Observer protocol

Read one JSON object from stdin containing `environment`, a fresh `nonce`, and
`assumptions` (the sorted IDs). Verify the intended environment, perform the
checks, and return one JSON object on stdout. Echo the challenge and actual
environment and supply exactly one result per requested ID. For example,

```json
{
  "nonce": "<challenge from stdin>",
  "environment": "local",
  "results": {
    "store.read_after_write": { "status": "passed", "detail": "Read back the value on connection A." }
  }
}
```

Use `contradicted` for an observed counterexample and `unavailable` for a failure
to measure. Return exit zero even for a counterexample. A nonzero exit, timeout
(15 minutes) or malformed response makes the observation unavailable. Keep
credentials out of diagnostics. The challenge catches accidental replay.
The caller trusts the runner, clock, files and observer. Protect those inputs
in CI. A dishonest observer can lie, and a sample covers only exercised cases.

Run the isolated tests with `python3 -I rattle/tools/assumptions/test_check.py`.
