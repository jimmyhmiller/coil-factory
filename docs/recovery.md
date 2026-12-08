# Recovery and source freshness

Infrastructure interruptions are recoverable work states. They do not require an
operator to restart an otherwise valid workflow. Before recovery, the component
that owns the work decides whether its source still authorizes that work.

## Shared native site

Ordinary native runs default to `recovery: "resume"`. An interrupted running or
approval-waiting worker receives a durable `run.recovery` event containing its
retry deadline and observed exit code. The supervisor restarts it from its saved
station and harness checkpoint after exponential backoff (1 second, capped at
60 seconds), subject to site capacity. Spawn failures retry too. The retry deadline
and count survive daemon restarts and appear as `recover_after` and `recoveries`
in the API. The queued state carries the recovery reason until the worker starts.

A daemon restart adopts a surviving worker by its held run lock. PID files are
informational: a PID can be reused after a reboot. The per-run lock also excludes
duplicate workers. An operator pause remains paused when its worker dies; resume
permits recovery. Cancelled and completed runs are not resurrected automatically.
Existing historical `lost` runs are not all resurrected on an upgrade.

Controllers create native attempts with `recovery: "controller"`. On interruption
the site marks such an attempt lost and the owner reconciles it against current
work. Direct `/v1/runs/{id}/resume` rejects lost/failed controller-owned attempts
with `controller_owned`, preventing an operator from replaying an obsolete brief
around the workflow's validation. Resume the logical workflow instead.

The shared Linux service uses `KillMode=process`, `Restart=always`, and
`OOMPolicy=continue`. Daemon restarts preserve workers; a worker OOM does not by
itself require stopping every sibling. Host-wide memory exhaustion can still kill
multiple processes. Recovery tolerates this; it cannot guarantee available RAM.
Supervisor polling paths use temporary arenas rather than the site's lifetime
allocator. The regression suite checks that repeated idle passes do not grow the
lifetime arena.

## Source-backed workflows

- **Coil bugs:** every heartbeat reconciles unfinished reports against the latest
  complete pad snapshot before scheduling work, even when upgrading an old halt.
  Absent/regrouped reports retire without being counted as attempted outcomes.
  Edited or removed active reports enter a persisted revalidation phase; their
  obsolete worker is cancelled and must exit before replacement work starts.
  Unpublished results whose report changed are retained without opening an
  obsolete PR. Completed outcomes are preserved. Restored retired reports may be
  triaged again. The Mac publishes changed source on each 15-minute heartbeat,
  with a daily snapshot even if unchanged. An empty existing pad withdraws all
  reports; an unreadable/missing pad is an error, never an empty source.
- **Flow daily runs:** unfinished daily work is superseded when a newer local
  scheduled day is due. Its current attempt is cancelled durably, then the run is
  recorded as `Superseded`. Before the next scheduled time, yesterday's work can
  still finish. Completed and operator-stopped runs are preserved.
- **Explicit flow requests:** work remains valid while its authoritative request
  file remains present. Withdrawing it supersedes queued/active work. Manual runs
  retain their explicit intent; age alone does not invalidate them.
- **Model discovery/probes:** each heartbeat rechecks catalogue eligibility.
  Withdrawn/denied models retire without a score. Lost workers retry with durable
  backoff (one minute, capped at one hour) without penalizing the model. Model or
  provider failures still follow their own grading/provider-pause rules.

Coil-bugs infrastructure failures and refused attempts retain their reason and
schedule an automatic retry (one minute, capped at one hour). The old `halted`
JSON field remains for compatibility, with `retry_at` and `retry_attempts`; it now
means a recoverable delay. Previously permanent infrastructure halts migrate to
this policy automatically. Config `enabled: false` remains an explicit hold.

## Verification

`tests/site_test.coil` covers durable recovery across a fresh site instance,
controller ownership, pauses/cancellation, PID reuse, capacity, and polling memory.
`tests/live/test_recovery_api.py` uses an offline Codex executable to verify that a
real daemon restart preserves its worker and killing that worker automatically
resumes its saved native session. It runs on macOS and Linux without model calls.
`FACTORY_TEST_BINARY` selects the binary under test. Flow, model-registry, Mac
snapshot, Gatekeeper function-loader and coil-bugs tests cover source retirement,
empty snapshots, edited active work, retries and legacy migration.

## Existing runs from before ownership metadata

`scripts/migrate_recovery_policy.py` previews a declaration for an explicitly named
old site or persisted controller tag prefix. `--apply` appends a fsynced
`run.recovery-policy` event under the journal lock; it never rewrites the existing
journal, starts a run, or infers ownership from age/recipe names. Reapplying is
idempotent. For example:

```sh
python3 scripts/migrate_recovery_policy.py --home ~/.factory \
  --brief-prefix flow/ --recovery controller
# After reviewing the selected identities, repeat with --apply.
```

Production's previous dedicated controller sites and their persisted controller
tags have been declared controller-owned. Directly resuming a historical failed
attempt or sending a message to it cannot bypass source revalidation.
