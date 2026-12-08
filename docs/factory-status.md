# Factory operations page

https://computer.jimmyhmiller.com/factory is the read-only Gatekeeper operations
page for the shared factory host. It covers the daemon, every native run returned
by the site API, flow runs and step retries/warnings, coil-bugs queue and pad
reconciliation, model registry and probes, related systemd services/timers/path
watchers (including installed disabled legacy units), and the factory library.
It also shows daemon memory and host memory availability.

The page distinguishes service state, controller state, and native run state.
A successful oneshot service is normally inactive between timer ticks. A healthy
controller heartbeat can coexist with a deliberately halted workflow. Historical
failed runs remain in searchable history without implying that a workflow is
currently failed. Flow completion retains warnings from best-effort steps.

## Installation

Develop and run unit tests on macOS:

```sh
python3 -m unittest discover -s tests/factory_status -v
```

Install on the existing Linux host (systemd is required):

```sh
python3 scripts/factory_status/install.py
```

The installer places its runtime and configurable source paths at
`~/.local/share/factory-status/`, creates `/srv/factory-status` using sudo,
and enables `factory-status.timer`. It collects once before enabling the timer.
Add the route it prints to `/etc/gatekeeper/gatekeeper.toml`, then restart
Gatekeeper. The route is private under existing Gatekeeper authentication:

```toml
[[route]]
path = "/factory"
static = "/srv/factory-status"
```

`factory-status.service` collects every 20 seconds. The page fetches every 15
seconds and reports collection as stale after 90 seconds, including when the
collector stops. Independent input failures remain visible without discarding
working sources. Output is atomically replaced and fsynced. The collector is
read-only with respect to factory runs and controllers; it only writes its web
status snapshot.

## Adding workflows

Edit `~/.local/share/factory-status/config.json` to add a flow's `state.json` to
`flow_states`, or extend `unit_patterns` for another service naming convention.
All site-native runs are included automatically regardless of recipe name.
`install.py --flow-state PATH` is repeatable; supply every desired flow when
using it. The default installation covers the deployed papers flow, coil-bugs,
model registry and related paper/coil/factory units. Reinstalling resets the
configuration to the supplied installer arguments/defaults.

Only selected status fields are published. Factory bearer tokens, environments,
briefs and full transcripts are never copied into the web directory. The collector
uses the existing loopback API with the site token; browser code never receives
that token. Gatekeeper only needs access to the published directory.

## Recovery policy

See [Recovery and source freshness](recovery.md). The October 12 host OOM is
preserved as incident history on the page. Automatic retry deadlines and recovery
counts are live status; removed source reports are retired before resuming work.
The stale-queue defect found October 30 is repaired, including migration of the
old permanent halt. Deployment and evidence are recorded in the
`coil-factory-recovery` pad.
