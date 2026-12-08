# Factory — design

A software factory is a Markdown recipe of *stations*. Each station is one agent with
tools, working in an isolated git worktree, that is not done until it says so **and** its
gate command passes. You run a factory anywhere — this laptop, a second machine, a
sandbox on a server — and watch, steer, pause, and talk to every agent from one place.

Everything is written in Coil. Reusable pieces live in `libraries/`; this app composes
them.

## The shape of it

```
                ┌──────────────────────── your laptop ─────────────────────────┐
  factory CLI ─▶│  hub  (factory up)                                            │
  dashboard   ─▶│   ├─ local site ── run processes ── agents ── worktrees       │
  Claude Code ─▶│   ├─ overseer (watches every run on this site)                │
  (skills)      │   └─ ssh tunnel ─────────────┐                                │
                └──────────────────────────────┼────────────────────────────────┘
                                               ▼
                ┌──────── metaphysics (ssh site, sandboxed) ────────┐
                │  site daemon ── run processes (bwrap) ── overseer  │
                └───────────────────────────────────────────────────┘
```

* **Site** — a machine + state directory running `factory daemon`. Every site is
  autonomous: its runs, journals, and overseer keep going when your laptop sleeps.
* **Hub** — the site on your laptop is also the hub. The CLI, the dashboard, and the
  Coil client only ever talk to the hub; the hub keeps SSH tunnels to remote sites and
  proxies to them. One endpoint, every machine.
* **Run** — one execution of a factory against a project with a brief. Its own
  directory, its own branch, its own process.
* **Agent** — one conversation (one per station). Always addressable as
  `<run>/<station>`, always talk-to-able, even after the run is finished.

## The filesystem is the database

```
~/.factory/
  token                      bearer token for this site's API (0600)
  site.json                  name, capacity, isolation, providers, overseer policy
  sites.json                 (hub) remote sites: ssh target, remote token
  factories/*.md             the factory library of this site
  mirrors/<repo>.git         bare mirrors of projects pushed from elsewhere
  runs/<run-id>/
    run.json                 immutable spec: factory text, brief, project, model, site
    events.jsonl             append-only journal — the single source of truth
    agents/<station>.json    resumable transcript checkpoint (chat messages)
    workspace/               git worktree on branch factory/<run-id>
    process.log              stdout/stderr of the run process
    pid                      live run process, if any
```

`events.jsonl` has **multiple writers** — the run process, the daemon (operator
messages, control), the overseer (findings) — made safe by `O_APPEND` + `flock` per
record in `libraries/durable`. The cursor is a **byte offset**, so there is no shared
sequence counter to coordinate. Steering messages, pause/cancel, findings, tool calls,
model usage: all of it is one ordered log you can `tail -f`.

Every record: `{"t": <ms>, "kind": "...", "agent": "<station>"?, ...}`.

| kind | writer | meaning |
| --- | --- | --- |
| `run.created` `run.started` `run.finished` `run.lost` | daemon / run | lifecycle; `finished` carries `status` |
| `station.started` `station.finished` | run | `finished` carries `outcome`, `summary` |
| `gate.started` `gate.finished` | run | gate command, exit code, output tail |
| `agent.turn` | run | a model turn began (`turn` number) |
| `agent.text` | run | assistant prose |
| `agent.usage` | run | input/output tokens for one model call |
| `tool.started` `tool.finished` | run | `call`, `tool`, human `summary`, `ok`, output preview |
| `message.sent` | daemon | operator/overseer → agent (`from`, `text`) |
| `message.received` | run | the agent consumed a message (`ref` = offset of `message.sent`) |
| `control` | daemon | `action`: `pause` \| `resume` \| `cancel` |
| `finding` | overseer | `severity`, `code`, `message`, `evidence` |
| `review.started` | run | a station's reviewers began judging its work (`reviewers`, `round`) |
| `review.verdict` | run | one reviewer's verdict (`reviewer`, `verdict`, `level`, `reason`, `advice`, or `failure`) |
| `review.round` | run | `approved`: whether every reviewer approved; if not, the work went back |

The folded view (`factory.runstate`) derives status, current station, what each agent
is doing *right now*, token totals, pending messages, and open findings — the same fold
in the daemon, the dashboard, and tests.

## Run lifecycle

```
queued ─▶ running ─▶ succeeded
             │  ▲ ─▶ failed        (infrastructure error)
             │  │ ─▶ cancelled
             ▼  │
          blocked ──(a message)──▶ running
          paused  ──(resume)─────▶ running
          lost    ──(resume)─────▶ running   (the process died; resume from checkpoint)
```

A station ends when its agent calls `finish`. `finish(done)` runs the station's gate; a
failing gate is handed back to the same agent with the output, up to `attempts`. When
attempts run out, or the agent calls `finish(blocked)`, the run becomes **blocked**: it
waits for a human rather than failing. Saying something to a blocked agent resumes it.
Saying something to an agent of a *finished* run starts a conversation with it in its
workspace — ask it why it did something, or ask for one more change.

Every accepted station is committed on the run branch (`<station>: <summary>`).

## Factories

```markdown
---
name: issue-fixer
description: Fix one reported issue and prove it with tests.
input: The issue to fix, in plain language.
model: deepseek/deepseek-v4-flash
tools: files, shell
---

Shared context for every station (repository conventions, constraints, taste).

## Station: implement
gate: coil test
attempts: 3

Reproduce the issue, fix it, add a focused test…

## Station: review
tools: files

Read the diff on this branch as a skeptical reviewer…
```

Front matter keys: `name` (required), `description`, `input` (what the brief is),
`model`, `harness` (`builtin`, `opencode`, `codex`), `reviewers` (see the
overseer), `review` (see station reviews), `approve` and `summarizer` (see
approval by a person), `tools` (`files`, `shell`), `attempts`.
Station settings are `key: value` lines directly under the heading: `gate`,
`attempts`, `model`, `harness`, `tools`, `review`, `approve`. Everything else is prose for
the model.

## Flows

A flow is the layer above factories: steps that run on a schedule, written as
typed s-expression data (`flows/*/NAME.flow`, decoded with `coil.serde.sexp`) and
run by a deterministic engine, `factory flow tick` (`src/flow/`). A step is a
command or an agent; each agent attempt is a one-station native run whose gate
is the step's own output checks (`factory flow gate`). The engine picks each
attempt's model from a chain of sources, stops attempts that make no progress,
keeps their work for the next attempt, and never gives up on a run. The daily
paper is a flow. See [docs/flows.md](docs/flows.md).

## Standalone agents

A standalone agent (`factory.agentspec`) is a Markdown file like a factory:
front matter (`name`, `description`, `input`, `model`, `harness`, `tools`,
`gate`, `attempts`), instructions, and one `## Tool: NAME` section per tool of
its own. A tool section's settings say its kind (`factory.agenttools`):

| kind | settings | what a call does |
| --- | --- | --- |
| collect | (none), `verbatim:` | checks the arguments, keeps the call as output, numbered |
| run | `run: COMMAND`, `verbatim:` | runs the command with the arguments as JSON on stdin; its output is the result |
| mcp | `mcp: COMMAND`, `only:` | offers the tools of the MCP server the command starts |

Collect and run tools take their description from the section's prose and the
JSON Schema of their arguments from its one ```` ```json ```` block, checked when
the file is read against what argument checking supports. `verbatim:` names
string arguments that must appear word for word in the input. Every agent has
`done`; one with collect tools also has `retract`, which takes a report back by
number.

An MCP server's schemas may use keywords `json-schema` cannot check, so its
tools are `self-checked` (`agent.tool/ToolSpec`): the agent loop and
`mcp.server` pass their arguments to the server unchecked, and the server
checks them. The client is `mcp.client`: the server runs in its own process
group, requests the server makes (`ping`) are answered, and its last 4 KB of
standard error explain a server that fails.

**Commands** (run tools, mcp servers, the gate) run through `/bin/sh -c` in the
agent's *home*, under the site's isolation with the *work directory* writable,
with `$FACTORY_WORKDIR` and `$FACTORY_AGENT_HOME` exported.

**Finding one** (`factory.agentlib`): a path; then
`<project>/.factory/agents/NAME.md`, where the project is the nearest directory
with `.factory/agents/` searching up from where you are and stopping at the root
of the git repository (the site's own `~/.factory` never counts); then
`~/.factory/agents/NAME.md`; then bundled. An agent's home is its project, or
its file's directory; its work directory is the project it is run from, where
its tool groups work.

**Running one** (`factory.agentkit/run-agent!`) is a library call: nothing is
journaled. The agent is shown its instructions, how its output is read, and the
input between `<input>` and `</input>`. In the builtin harness the tools run in
the calling process (`AgentRequest.extra-tools`, with `done` as the stop tool).
OpenCode and Codex run the agent in their own program, so its tools are served
to them over MCP by `factory _mcp-agent` (`AgentRequest.agent-server`), which
reads the agent file and input from a state directory, appends each report and
retraction to `results.jsonl` there, and writes why to `tools-error.txt` if it
cannot make the tools. The state directory is temporary unless the caller names
one (`--state-dir`) to continue the conversation later.

The run ends when the agent calls `done` and its gate, if any, passes: the gate
gets `{"agent", "summary", "reports"}` on stdin, and a failure goes back to the
agent as a `[gate]` message, up to `attempts` (3 by default) before the agent
fails. A reply without a tool gets one reminder that only tool calls are kept;
a second is a failure. The result has the kept reports, the summary, any
failure, the model, token counts, and the harness checkpoint. `factory agent
run` prints it as one JSON object.

## Where runs execute

| site | reach | isolation |
| --- | --- | --- |
| `local` | hub process spawns runs | `none` or `sandbox` (macOS `sandbox-exec`: writes confined to the workspace) |
| `ssh` | hub tunnels to the remote daemon | `none` or `sandbox` (Linux `bwrap`: read-only system, writable workspace only) |

File tools are always confined to the workspace in Coil (no absolute paths, no `..`,
no symlink escapes). `sandbox` additionally wraps every shell command.

Machines are added with `factory site install` (compiles `factory` for the remote
platform here with `coil emit-obj --target`, ships the object over ssh, and links it
there with `cc -lcurl`, so the remote needs no Coil toolchain) and `factory site add`
(starts the remote daemon, fetches its token, registers it with the hub).

Projects move with git. `factory start … --project .` against a remote site pushes the
current HEAD to the site's bare mirror over ssh; the run works on a worktree of the
mirror; `factory pull <run>` fetches the run branch back. Nothing but git and ssh.

## Models

`provider/model`, resolved on the site that runs the agent:
`deepseek/…` (`DEEPSEEK_API_KEY`), `openrouter/…` (`OPENROUTER_API_KEY`), `openai/…`
(`OPENAI_API_KEY`), `vercel/…` (Vercel AI Gateway, `VERCEL_AI_GATEWAY_KEY`), `zen/…`
(OpenCode Zen, `OPENCODE_KEY`), and any OpenAI-compatible server declared in `site.json`
(`providers: [{name, base_url, key_env}]`). Keys come from the environment or
`~/.factory/secrets.env` on that site.

`chatgpt/…` is a ChatGPT subscription's models, reached the way Codex reaches
them but without Codex: ChatGPT's Codex endpoint, over the Responses API
(`ai.responses`), with the login Codex keeps in `CODEX_HOME/auth.json`
(`factory.chatgpt`). The agent gets the factory's prompt and tools and nothing
else, so it costs what the builtin harness costs, not what Codex costs (Codex
adds about 10k tokens of its own to every request and, for some models, makes
one model call per tool call). Details:

- **Caching.** Every request of a conversation starts the same way: the same
  instructions and tools, then the earlier items exactly as the model made
  them, encrypted reasoning included (the server keeps nothing: `store:
  false`). The conversation is named with `prompt_cache_key` and a
  `session_id` header; without the header the endpoint caches nothing.
  Reported usage includes `cached_input_tokens`.
- **The login.** When the server refuses the access token, the file is read
  again (Codex or the ChatGPT app may have renewed it), and only if it is
  unchanged is it renewed with Codex's own OAuth refresh and written back in
  Codex's format, so one login stays shared. Refresh tokens are single use.

There is no built-in model: a station's model is the run's `--model`, then the
station's `model:`, then the factory's, then the site's `default_model`
(`opencode_model` for the opencode harness). `POST /v1/runs` refuses a run that
would leave any station or reviewer without one (`no_model`), naming where to set
it.

## Harnesses

A station talks to its agent only through the `Harness` trait (`agent.harness`):
add the system prompt, add a user message, run until the agent calls the stop tool
(`Finished`), replies without a tool (`Replied`), is cancelled, or fails, and save
or restore a checkpoint. The harness is picked by the run (`--harness`), then the
station, then the factory, then the site's `default_harness`.

**builtin** is `agent.loop` with the agent-tools `files`/`shell` tools and the
`finish` tool. Its checkpoint is the transcript, a JSON array of chat messages.

**opencode** (`opencode.harness`) runs one `opencode run --format json --auto`
process per harness run in the workspace, and continues the same OpenCode session
with `-s` on the next (after a gate failure, an operator message, a resume, or in a
conversation after the run). The station's system prompt becomes a generated
OpenCode agent (`factory-<station>`) in a per-station config file. The JSON event
stream becomes the same observer events the builtin loop reports (turns, text,
tool calls with summaries, token usage), so the journal, dashboard, and overseer
read both alike, and the harness keeps a chat-message mirror of the conversation
for `factory transcript`. Its checkpoint is an object: session id, system prompt,
undelivered text, and that mirror.

- **finish** is served over MCP: `factory _mcp-finish [--gate] --ready FILE` (the
  `mcp` library) is an OpenCode local MCP server, so the agent sees
  `factory_finish`. When it calls it, the harness stops OpenCode at the end of that
  step. `--ready` is written when OpenCode initializes the server; a run that ends
  without it is a failure, because OpenCode silently drops a server that did not
  start.
- **Steering and pause** reach the agent at step boundaries, as in the builtin loop:
  the process is stopped after its current step ends and the next run continues
  the session with the messages.
- **Tools and confinement.** OpenCode's own tools do the work. The agent's
  permissions deny paths outside the workspace and subagents, and deny file tools
  to a station without `files`. `bash` and `read` are never denied, because OpenCode
  Zen's free models reject a request that does not offer both ("OpenCode's free tier
  can only be used from within OpenCode"). A station without `shell` or `files`
  gets a generated OpenCode plugin that refuses those calls instead.
  OpenCode's directory rule does not confine `bash`; `isolation: sandbox` does:
  the whole OpenCode process runs under `sandbox-exec`/`bwrap`, with the workspace,
  the run's OpenCode state, and the site's OpenCode cache writable.
- **State.** XDG_DATA_HOME and XDG_STATE_HOME are `runs/<id>/opencode/state`
  (sessions); XDG_CONFIG_HOME and XDG_CACHE_HOME are `~/.factory/opencode/`, shared
  by every run, so the operator's personal OpenCode configuration is never loaded.
  OpenCode's reading of `~/.claude/CLAUDE.md` and skills into the prompt is
  switched off. The prompt goes on stdin; OpenCode wraps argv words that contain
  spaces in quotes.
- **Stopping.** OpenCode has no signal handler and its shell commands run in their
  own process groups, so stopping it (cancel, a step-boundary interrupt, an idle
  timeout of 30 minutes) also finds its descendants in other process groups and
  stops them (`agent_tools.stream`).

**codex** (`codex.harness`) runs one `codex exec --json` process per harness run
in the workspace, and continues the same thread with `codex exec resume THREAD`
on the next. The station's system prompt is Codex's `developer_instructions`.
Every setting is a `-c` override with `--ignore-user-config`: the model, the
approval policy (`never`), the sandbox, and the finish tool's MCP server.

- **finish** is the same `factory _mcp-finish` server, registered as Codex MCP
  server `factory` with `default_tools_approval_mode = "approve"`. Under the
  `never` approval policy, Codex fails any MCP call that would need approval.
  When the agent calls it, the process is stopped at the next item boundary.
- **Steering and pause** reach the agent at item boundaries (a command, an
  edit, or a message completing), and the next run resumes the thread with
  the messages.
- **Tools and confinement.** Codex's own sandbox, not the factory's: an agent
  with `files` and `shell` gets `workspace-write` (writes confined to the
  workspace, plus the site's `codex_writable` directories as writable roots);
  one with neither (a reviewer) gets `read-only`. Codex always offers its shell
  and its patch tool, so any other tool list is refused rather than widened.
  Wrapping Codex in `sandbox-exec` would nest two sandboxes, which macOS
  refuses.
- **Codex's extras are off.** `--ignore-user-config` leaves Codex's defaults
  on, and they include the ChatGPT apps of the logged-in account (some write
  to it), plugins, the operator's skills list (thousands of tokens on every
  request), web search, browser and computer use, and image generation. The
  harness turns each off (`CLOSED-SETTINGS` in the codex library). Code mode
  stays on: some models are served only through it. Codex's multi-agent v2
  instructions also stay, because its model catalog turns them on per model
  and no setting reaches them.
- **State.** Codex keeps threads and credentials in the operator's
  CODEX_HOME. A private one would need a copy of the credentials, which Codex
  rewrites when it refreshes them. The cost is that Codex always reads that
  home's `AGENTS.md`, so the operator's global Codex instructions apply to
  factory agents.

Sites may opt workspace-write Codex agents into networking with
`"codex_network": true` in `site.json`, for tasks that download research sources
or install dependencies. It defaults to false and must be a JSON boolean.
This setting does not enable networking for read-only reviewer agents.

## Station reviews

A station may name reviewers whose approval its work needs (`review:` on the
station, or in the front matter for every station; a station's own replaces
the factory's, and `review: none` turns it off). They are resolved and checked
when the run is made and frozen into `run.json` (`station_reviewers`, and
which station needs which in `station_reviews`), as the overseer's are.

When the agent calls `finish` and the gate passes, the worker runs every one of
the station's reviewers at once, each on its own thread through the same
`Harness` the overseer's reviews use (`factory.review`). Each is shown:

- the brief and the factory's shared context;
- the station's instructions and the agent's finish summary;
- the gate's output;
- the station's diff against the commit it started from, with untracked files
  shown as new;
- with `tools: read`, the workspace itself.

It is told that its verdict decides whether the work is accepted.

- Every reviewer approves (an `ok` verdict): the station is committed.
- Any reviewer gives another verdict: whatever its confidence, the work goes
  back to the same agent with every rejecting reviewer's reason and advice, and
  counts against the station's `attempts` (separately from gate failures).
  Running out of attempts blocks the station for a person.
- A reviewer gives no verdict (it cannot start, its model fails, its reply is
  not one of its verdicts): the station is blocked. Work is never accepted
  without a verdict.

## Approval by a person

A station with `approve: yes` (or a factory with it in front matter) does not
accept its agent's word: a person approves what it did and claims, item by
item, from a phone. Every step is the factory's; the only agent involved is the
summarizer, whose reply is checked.

1. **When.** After the station's agent finishes, its gate passes, and its
   reviewers approve (`station` kind); and whenever its agent stops to ask, by
   finishing `blocked` or by replying twice without a tool (`question` kind).
2. **Summarize.** The run's summarizer (front matter `summarizer:`, a path or
   a name in `~/.factory/summarizers/`, else the bundled `summarizer`, frozen
   into `run.json`) is asked to turn the agent's own words and the station's
   material into a strict JSON shape: a title, a summary, separate proposals,
   and questions. Each proposal is read alone on a phone, so it must stand
   alone: a `title` stating the thing itself (never "Accept …"/"Approve …"),
   `what` (the actual content, at least 150 characters), `why`,
   `if_approved`, `if_rejected`, and `evidence`; each question has the
   `context` needed to answer it. Anything else is refused; the summarizer
   gets one more try with its mistake named, then the station stops for a
   person. Nothing goes out unchecked.
3. **Attach.** The factory attaches, itself, raw material the summarizer cannot
   alter: the agent's own words, the gate's output, every reviewer's verdict,
   the station's diff against the commit it started from, the brief, and every
   earlier decision at this station in the words the agent was given.
4. **Submit and wait.** The request goes to the site's approvals service
   (`site.json` `approvals`: `url` and `token_file`), which is the `approvals`
   Gatekeeper function (`gatekeeper-functions/funcs/approvals`). The run's
   status is `approval`, its reason the page's link (`approval.requested`).
   The worker polls every fifteen seconds; a restarted worker goes back to
   waiting on the same request. Cancelling the run withdraws it.
5. **Decide.** `https://…/approvals` is the inbox: the one address to come
   back to, which opens the next undecided item, one per page (oldest
   request first). Each proposal is approved or rejected, with a comment
   (optional to approve, required to reject; the agent is told it either
   way), and each question answered; each decision is saved as it is made,
   and the next item follows. Skip puts an item at the back of the inbox, to
   come back to after everything else. The request is decided when its last item is.
   The service accepts a decision only from a `browser` principal, which the
   gate grants only to a passkey session: the token the factory submits with,
   which agents could read, can submit, read, and withdraw, never decide.
6. **Act.** Finished work with every proposal approved is committed. Anything
   else, and every answer, goes to the agent as an `[approval]` message (each
   item APPROVED or REJECTED with Jimmy's reason, each question with its
   answer), and the station continues. Human decisions do not count against
   `attempts`.

| kind | writer | meaning |
| --- | --- | --- |
| `approval.summarizing` | run | the summarizer was asked (`approval_kind`, `round`) |
| `approval.requested` | run | a request is waiting (`id`, `url`, `title`, `approval_kind`, `round`) |
| `approval.decided` | run | the decision (`approved_all`, `decision`, `message` as the agent got it) |
| `approval.withdrawn` / `approval.unreachable` | run | the request was withdrawn; the service could not be asked (waiting goes on) |

## The overseer

Every site runs one. Every 20 s it reads the tail of each active run and checks:

* **stalled** — no journal activity for too long while running;
* **looping** — the same tool call repeated with nothing changing between;
* **flailing** — a streak of failing tool calls, or a gate failing again and again;
* **tests deleted** — test files deleted on the run branch (read from the worktree
  diff every three minutes).

These need no model. Everything that takes judgment is done by the run's
**reviewers**, and a run with none gets no judgment.

A reviewer (`factory.reviewer`) is a Markdown file like a factory: front matter
with `name`, `verdicts`, `ok` (the verdicts that mean all is well), `alert` (the
ones that are alerts; the rest are warnings), `every`, `min-events`, `confidence`,
`harness`, `model`, and `tools` (`read` or nothing), then instructions. The factory
appends the reply format, generated from the declared verdicts: one JSON object
with `verdict`, `confidence`, `reason`, and `advice`. Reviewers come from
`~/.factory/reviewers/`, from those bundled (`judge`), or from a path.

Which reviewers watch a run: `--reviewers` (or `reviewers` in `POST /v1/runs`),
else the factory's `reviewers:`, else `reviewers` in `site.json`; `none` stops the
search. They are resolved and checked when the run is made and their Markdown is
copied into `run.json`, so later edits to the library never change a run.

When a reviewer is due (both `every` and `min-events` have passed), the overseer
starts it on its own thread, through the same `Harness` a station uses (with no
`finish` tool, its own OpenCode state directory, and its own model and harness,
falling back to the site's defaults). It is shown the brief, the station working
now, the recent activity, the branch's diff stat, and with `tools: read` the
workspace. The overseer collects finished reviews on its next pass:

* a verdict is an `oversight` record (`reviewer`, `verdict`, `level` ok | warn |
  alert, `confidence`, `reason`, token counts);
* a warn or alert verdict at or above the reviewer's `confidence`, while the run is
  running, is also a finding, with the reviewer's advice as the nudge;
* a reviewer that gives no verdict (it cannot start, its model fails, its reply is
  not one of its verdicts) is an `oversight.failed` record, once per failure per
  ten minutes, shown in `factory show` and the dashboard.

When the daemon stops, reviews in flight are cancelled and waited for up to ten
seconds.

Findings are journal records. Policy per site: `observe` (record only), `nudge` (also
send the advice to the agent as an `[overseer]` message), `pause` (alerts pause the run
for a human).

## API

JSON over HTTP, loopback only, bearer token. `GET /` returns a zero-context guide for
agents. Errors are `{"error": {"code": "...", "message": "..."}}`.

```
GET  /v1/overview                          every site, run, and open finding (dashboard feed)
GET  /v1/sites            POST /v1/sites    remote sites
GET  /v1/factories        POST /v1/factories/check
GET  /v1/reviewers
GET  /v1/runs             POST /v1/runs
GET  /v1/runs/{run}                         folded state
GET  /v1/runs/{run}/events?after=&limit=    journal page
GET  /v1/runs/{run}/events/stream           SSE; id = byte cursor; Last-Event-ID resumes
POST /v1/runs/{run}/pause | resume | cancel
GET  /v1/runs/{run}/agents/{agent}          transcript
POST /v1/runs/{run}/agents/{agent}/messages {text}
GET  /v1/runs/{run}/diff
```

Remote runs are the same paths on the hub; the hub knows which site owns a run.
Run arguments accept any unique prefix (`7f3a`), and agents are `7f3a/implement`.

## CLI

```
factory up | down | status        start / stop the hub (and remote tunnels)
factory                           the dashboard (overview → run → chat)
factory sites                     sites and their health
factory site add NAME --ssh HOST [--sandbox]
factory site install NAME --ssh HOST
factory site secrets NAME VAR...
factory new NAME                  interactive factory designer
factory check FACTORY             validate a factory (name or path)
factory factories                 the library: yours, then bundled
factory agents                    standalone agents: the project's, the site's, then bundled
factory agent new NAME [--site]   write a starting agent into the project (or the site)
factory agent check AGENT         validate an agent (name or path)
factory agent run AGENT [INPUT…] [--input T | --input-file F] [--model M] [--harness H] [--state-dir D] [-v]
factory start FACTORY [--on SITE] [--project PATH] [--brief TEXT | --brief-file F] [--model M] [--harness H] [--reviewers R,…|none]
factory reviewers                 reviewers a run can name, and what each runs on
factory ps                        runs everywhere
factory show RUN                  stations, agents, findings
factory watch RUN                 live, human-readable event stream
factory transcript RUN/AGENT      an agent's whole conversation
factory diff RUN                  the run branch's changes
factory chat RUN/AGENT            talk to an agent (interactive)
factory ask RUN/AGENT "…"         one message, wait for the reply, print it (for scripts and agents)
factory say RUN/AGENT "…"         one message, don't wait
factory pause | resume | stop RUN
factory pull RUN                  fetch the run branch into this repository
factory skills install            install the Claude Code skills
```

## Libraries

| library | namespaces | what |
| --- | --- | --- |
| `durable` | `durable.jsonl`, `durable.atomic` | multi-writer JSONL journal with byte cursors; atomic file replace |
| `mddoc` | `mddoc.doc` | Markdown front matter + heading sections |
| `agent` | `agent.tool`, `agent.loop`, `agent.harness` | provider-neutral agent loop: tools, steering, pause/cancel, checkpoints; the `Harness` trait |
| `agent-tools` | `agent_tools.files`, `agent_tools.shell`, `agent_tools.sandbox`, `agent_tools.stream` | workspace-confined file tools, a sandboxable shell, and a supervised program read line by line |
| `mcp` | `mcp.server`, `mcp.client` | a Model Context Protocol server for a `ToolRegistry` over stdio, and a client for a server run as a program |
| `opencode` | `opencode.harness` | OpenCode driven headlessly as a `Harness` |
| `cli` | `cli.args`, `cli.style`, `cli.prompt` | subcommands and flags, terminal styling, interactive prompts |
| `tui` | `tui.term`, `tui.keys`, `tui.canvas`, `tui.widgets`, `tui.width` | full-screen terminal UI toolkit |
| `ssh` | `ssh.exec`, `ssh.tunnel` | remote commands and supervised port forwards |
| `http-app` | `http_app.router`, `http_app.server` | routing, a threaded server, streaming responses |
| `ai`, `sse`, `json-schema` | (existing) | chat providers, SSE codec, schema validation |

## Long conversations

Every model turn resends the conversation. When its text passes a byte budget
(360 KB by default), the agent loop elides the oldest tool output and reasoning,
never the system prompt, your messages, or the newest dozen messages, and writes
the elision into the message itself so the model knows what it no longer sees.
The journal records `agent.compacted`. Transcript checkpoints are written before
every turn along with the journal cursor they reflect, so a run that dies resumes
from its last whole turn and a client can merge a transcript with later records
exactly.

## What was verified end to end

- Local runs of multi-station factories with gates, one commit per passed station.
- A gate that could not pass: the agent refused to fake it and blocked with a
  question; answering it (`factory say`) resumed the station, which then passed.
- `factory ask` of a finished agent, answered in its workspace.
- `pause` / `resume`; a run process killed with SIGKILL marked `lost`, then resumed
  from its checkpoint with `factory resume`.
- A Linux server added as a sandboxed site: `site install`, `site add --sandbox`,
  `site secrets`, a run started from a local repository with `--on`, watched from
  the laptop, its branch fetched with `factory pull`; a write outside the
  workspace failed there with "Read-only file system".
