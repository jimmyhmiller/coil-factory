# Flows

A flow is a sequence of steps that runs on a schedule, written as data. A
deterministic engine runs it (`factory flow tick FLOW`, one bounded heartbeat
every few seconds). Agents only do the work of the steps that need an agent;
the engine decides everything else: when a run starts, which model an attempt
uses, when an attempt has stalled, whether a step's work is acceptable, and
what happens next. It reads files. It never trusts what an agent says about
its work.

A valid run never fails. Source-backed work is revalidated on every heartbeat:
when a newer scheduled day is due, unfinished older daily runs are superseded;
withdrawn request files supersede their unfinished runs. Manual runs retain their
explicit intent. See [recovery](recovery.md). An attempt that stalls, blocks, fails, is refused by its
provider or leaves work its step does not accept ends. Its work is committed,
and the next attempt continues from it on the next model in the step's chain,
then on the chain's last model, again and again. A failing command runs again
after a growing delay. Operator stops remain stopped; expired source-backed work is superseded. There are no time, turn or
token caps, only the no-progress limit.

The engine is `src/flow/` (`factory.flow.*`). The daily paper
(`flows/papers/papers.flow`, see [paper-factory.md](paper-factory.md)) is the
first flow.

## The file

One `(Flow …)` s-expression in Coil's serde format (`coil.serde.sexp`),
decoded into the typed structs of `factory.flow.spec`. `;` starts a comment.
Relative paths (prompts, schemas, a program path containing `/`) are relative
to the flow file. `factory flow check FLOW` reports every problem at once, and
a flow that has a problem never runs.

```lisp
(Flow
  name "papers"                         ; lowercase letters, digits, dashes
  state "/home/me/.local/share/papers/flow"   ; the engine's directory
  site (Site home "/home/me/.factory" port 7788)  ; the native site agents run on

  triggers
  ((Daily at "09:00" zone "America/Indiana/Indianapolis")
   (Requests dir "/var/lib/paper-requests" zone "America/Indiana/Indianapolis"))

  sources                               ; where agent steps get models
  ((Source name "free" harness "opencode"
           pick (Ranked registry "/path/models.json" max-age-minutes 120))
   (Source name "paid" harness "codex" pick (Fixed model "gpt-6.1-sol")))

  context "prompts/context.md"          ; every agent step's shared instructions
  idle-minutes 15                       ; the default no-progress limit
  env ((EnvVar name "PAPERS_DATA" value "/path"))   ; for commands
  on-change ("/path/paper-steps" "library")         ; after any state change
  ignore ("node_modules/" ".cache/")    ; the runs' .gitignore

  steps
  ((Step name "seed"
         action (Command run ("/path/paper-steps" "seed"))
         outputs ((Output file "SELECTION.json")))
   (Step name "pick"
         action (Agent prompt "prompts/pick.md" models ("paid"))
         outputs ((Output file "PICK.json" schema "schemas/pick.json"))
         checks (("/path/paper-steps" "check-pick"))
         may-change ("PICK.json" "PICK.md"))
   (Step name "notify"
         action (Command run ("/path/paper-steps" "notify"))
         best-effort true)))
```

### Triggers

- `(Daily at "HH:MM" zone "IANA/Name")`: one run per local day, at or after
  `at`, with the date as its id. After downtime it catches up the current day
  only.
- `(Requests dir DIR zone Z)`: each `<32 hex>.json` file in `dir` is one
  request: a JSON object with that `id` and `requested`, in milliseconds. Its
  run is `DATE-2`, `DATE-3` and so on, by the request's local date. Dot files
  are writes in progress. Any other file is an error, not something to skip.
- `factory flow start FLOW` queues a run now.

Runs go one at a time, oldest first.

### Model sources

- `(Fixed model M)`.
- `(Ranked registry FILE max-age-minutes N)`: the first entry of the
  registry's `ranking`, when `ranked` (seconds) is recent enough and its
  `free_pause` is not in effect.

A provider refusal in an attempt's journal (an `agent.retry` record with an
`action`, such as a spent quota) pauses that source until the retry time it
gave, and blames no model. Paused, stale or empty sources are passed over for
the next one in the chain. The run's events record why.

### Steps

- `(Agent prompt FILE models (SOURCE…) tools "files, shell" idle-minutes N)`:
  each attempt is a one-station native run on the run's repository. The
  station's instructions are the flow's `context` and the step's prompt, and
  its gate is `factory flow gate FLOW --step NAME --base SHA`, so the agent sees
  exactly what is wrong and can fix it. The brief names the attempt and says
  how earlier attempts ended. When the native run succeeds, the engine checks
  the work again itself and fast-forwards the run's repository to it.
- `(Command run (PROGRAM ARG…) timeout-seconds N)`: runs in the run's
  repository with the flow's `env` and `FLOW_NAME`, `FLOW_FILE`, `FLOW_STATE`,
  `FLOW_STEP`, `FLOW_RUN`, `FLOW_DATE`, `FLOW_TRIGGER`, `FLOW_REQUEST` and
  `FLOW_REPO`. Exit 0 and acceptable outputs pass, and its changes are
  committed. Otherwise the repository is reset and the command runs again
  after 1, 2, 4… minutes, at most an hour apart. A `best-effort` command's
  failure is recorded and passed over.

What makes a step's work acceptable, checked by the gate and by the engine:

- `outputs`: each file exists and is not empty; with a `schema`, it is JSON
  that satisfies it (the JSON Schema subset in `libraries/json-schema`).
- `checks`: programs run in the repository after the outputs are found; each
  must exit 0. They hold rules a schema cannot express. Their output is what
  the agent sees.
- `may-change`: the only paths an agent step may add, change or delete,
  measured against the commit the step started from, however many attempts it
  takes (`*` within a segment, `**` across). A judge that may only write its
  verdict cannot edit what it judges.

## State

`STATE/state.json` (serde JSON, written atomically before every external
effect): the runs, each step's attempts (source, model, native run, outcome,
the commit its work was kept in), queued request ids, reserved run ids, and
provider pauses. Each native run carries a persisted tag in its brief, so a
heartbeat that died after creating one finds it instead of creating another.
`STATE/repos/RUN` is each run's git repository. Other programs read the state;
only the engine writes it.

## Commands

```
factory flow check FLOW               can it run? every problem at once
factory flow tick FLOW                one heartbeat (skips while another holds the lock)
factory flow status FLOW              runs, newest first, and what each is doing
factory flow start FLOW               queue a run now
factory flow stop FLOW RUN            stop a run (cancelling its native run)
factory flow resume FLOW RUN          take a stopped run up where it was
factory flow reserve FLOW ID…         run ids never to use (days from before the engine)
factory flow skip-requests FLOW ID…   request ids never to queue (already answered)
factory flow gate FLOW --step S --base SHA   a station gate, in the work's directory
```

Cancelling an attempt's native run yourself (`factory stop RUN`) is read as
stopping the flow run: it waits for `factory flow resume`.
