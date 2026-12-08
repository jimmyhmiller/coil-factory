# factory

Start a coding conversation. Run software factories anywhere. Watch every agent.

Run `factory` in your project and start typing. No daemon, recipe, station, or
gate is required for a personal conversation. Claude and Codex use their existing
CLI logins; an empty model uses that CLI's default. The workbench chooses the
site's configured harness, or an installed Claude/Codex CLI when no API model is
configured. Use `/settings` to choose the project directory and defaults.
`/model` opens a searchable model list and selects the matching harness. It works
in an existing conversation: changing models keeps the conversation, draft and
Context board. A running turn finishes with its current model; queued messages
then go to the new selection. Switching harnesses carries the prior messages and
tool results into a new native provider session; changing models within the same
harness resumes its native session.

The list uses Claude Code's native model catalog, showing versioned names and
selecting exact model IDs. It refreshes in the background and caches the result;
model discovery does not run an inference turn. Codex uses its local model
catalog. Models advertising the priority service tier also have a `(Fast)` choice
in `/model`; selecting it persists fast mode for the conversation. Select the
ordinary model entry to return to standard speed. Speed changes take effect at
the next turn, including when resuming a saved conversation.
OpenCode lists third-party models from connected providers and keyless
free models; Anthropic and OpenAI models are excluded, including proxy routes.
Configured and current choices follow the same restrictions.
Ctrl-K deletes to the end of the input line (or deletes the newline at line end).
Assistant messages render Markdown headings, emphasis, lists, quotes, links,
code blocks and GitHub-style tables (boxed, aligned, wrapped to fit) as styled
terminal text. Tool results show readable output previews
with command status separately; JSON data is indented. `/inspect` retains raw results.
Drag the vertical sidebar borders to resize them; widths save across restarts.
`/sidebars` shows current visibility and completes flags and targets. Use
`/sidebars --hide left`, `/sidebars --show right`, or
`/sidebars --hide left --show right`. Flags are `--hide`, `--show`, `--toggle`;
targets are `left` (conversations), `right` (context), and `all`. `--toggle all`
flips each side independently. Tab completes a suggestion; Enter applies the
complete command. Overlapping targets are rejected before any changes. Each
choice saves independently; drafts and panel widths are preserved.
`/sidebars --help` shows usage and examples.
The mouse wheel scrolls the conversation or the pane under the pointer, preserving
your input. Drag over text to select it: the selection stays inside the pane it
started in (the conversation or a sidebar), and letting go copies it. The copy
goes to the terminal's clipboard (OSC 52, which also works over SSH and in tmux
with `set-clipboard on`) and, on a local desktop, through `pbcopy`, `wl-copy` or
`xclip`. A key or a click clears the highlight. Escape interrupts the active assistant; an open menu closes first.
Type `/` to browse and filter commands. The bottom line shows the selected
command's keyboard shortcut; shortcuts stay available without persistent hints.

The right sidebar can also show command buttons shared by conversations
in the same project. Buttons appear only when added, without a fixed Actions section.
Ask the AI to add a button, or focus the sidebar and press `n`. Each
button has **Run/Stop**, **Log**, and **Edit** controls. Focus the sidebar with
Ctrl-Y; Tab selects an action, Enter runs/stops it, `o` toggles its log, `e` edits
it, and `n` creates one. The editor uses Tab between fields, Enter to save,
Ctrl-D to delete an inactive action, and Escape to cancel.

Definitions are saved in the project's `.factory/actions.json`, which you can
edit or commit. For example:

```json
{
  "version": 1,
  "revision": 1,
  "actions": [
    {
      "id": "dev",
      "label": "Run application",
      "command": "npm run dev",
      "cwd": ".",
      "env": {}
    }
  ]
}
```

Commands use noninteractive `/bin/sh -c`, inherit the environment, and accept
string environment overrides. Optional integer `order` sorts buttons ascending,
with file order breaking ties. The directory is relative to the selected project
and must stay inside it. Use foreground commands: the supervisor manages their
process groups. Worktrees have separate runs; a factory conversation runs its
actions in that factory's workspace, on its owning site.

Adding or editing a button never runs it. Only one run per action can be active;
editing a running action changes its next run. Applications survive closing the
UI or cancelling an AI turn. Stop first sends TERM, then KILL if necessary, and
cleans up descendants. Logs retain the latest 1 MiB; the sidebar shows the latest
64 KiB, with an omission notice. Lines over 64 KiB are dropped and reported by the
log tool. Lost supervisor ownership is shown as interrupted and blocks automatic
start/stop; an unavailable site is shown as unavailable.

The AI uses `project_actions_list`, `project_action_set`, `project_action_remove`,
`project_action_start`, `project_action_status`, `project_action_logs`, and
`project_action_stop`. Mutations and starts use the opaque `token` returned by
listing as `expected_revision`; manual config edits also invalidate that token.
These tools are offered to agents with shell tools, across builtin, Claude,
Codex, and OpenCode harnesses.

Conversations live in `~/.factory/sessions/`, separately from factory runs.
`/resume` opens saved conversations; `/history` is an alias. Click a conversation
in the left sidebar to reopen it, or scroll that list with the mouse wheel.
`/new` starts another conversation. Closing the
UI leaves active work running. Reopen a conversation to see its results and
continue it. `/cancel` cancels the current personal turn. Personal agents work
directly in the selected project, with no factory gate or automatic commit.

`/factory` opens factory activity and `/chat` returns to your conversation,
preserving its draft. `/connect` opens connections: connect an HTTP(S)
factory with its token, or use `ssh://user@host[:port]` to reach its loopback API
through an SSH tunnel. SSH uses your normal SSH configuration and keys, discovers
the remote port and token from `~/.factory`, and reconnects a dropped tunnel in
the background. `/local` starts the local factory; `/remote`
starts an installed remote factory over SSH. Saved connections reconnect on
launch. Connection checks run in the background, so an unavailable factory does
not prevent a personal conversation. Saved tokens are masked on screen and
stored in an owner-only `connections.json` under the factory home.

One factory daemon can run independent workflows concurrently. `max_runs` in
`site.json` defaults to `0` (unlimited); a positive number sets an optional cap.
Production workflows share `factory.service` on computer.jimmyhmiller.com,
using `~/.factory` and port 7788.

`/run` opens the run composer. Choose a factory, brief,
project, site, harness and model. The command's bottom hint shows its submission
shortcut; `/start` in command search also submits the form. Starting a local run
can start the local hub automatically. Command search is available in forms too.
`/inspect` in a conversation opens expandable checkpointed tool calls and
results, including delegated work.

Conversations have a persistent **Context** sidebar for results, todos and other
working context. Agents can add freeform notes or optional named sections with ordered item lists through
`sidebar_section` (omit `title` for content without a heading), update individual items through `sidebar_item`, and read the
board through `sidebar_read`. External harnesses receive these tools over MCP;
the builtin harness receives them directly. Every conversation or factory station
has its own board. Item ids let an agent replace the latest benchmark result in
place, or change a todo's status without duplicating its text. Statuses are
`info`, `todo`, `doing`, and `done`.

Boards save automatically and survive restarts, transcript compaction and model
turns. Ctrl-Y focuses the board for scrolling (or shows it full-width on a
narrow terminal); `/sidebars --hide right` gives the conversation more room. Factory-agent
boards refresh independently through the authenticated API, including remote
factories (`GET /v1/runs/{run}/agents/{station}/sidebar`). Storage is
`sidebar/<agent>.json` under the conversation or run
directory, protected by a lock and atomic writes. Optional `expected_revision`
rejects stale updates. Each board supports 32 sections, 128 items per section,
and up to 1 MiB of context; item text is limited to 2048 bytes.

Agents can also ask you multiple-choice questions. `ask_user_and_wait` shows the
question and keeps its call open until you answer, so the agent continues where it
was; `ask_user` shows it and the agent ends its turn, receiving your answer as the
next message. Up to four questions come at once, each with 2–8 options, single or
multiple choice. The question appears over the bottom of the conversation: ↑/↓
move, Enter chooses (Space toggles a multiple choice), a digit picks an option,
Tab moves between questions, typing writes your own answer, and Esc closes the
question unanswered. Clicking an option picks it. Each conversation or station has
one open question, stored in `questions/<agent>.json` beside its board; factory
agents' questions go through the API (`GET`/`POST
/v1/runs/{run}/agents/{station}/question`), including remote factories. While a
waiting call is open the harness's idle timeout does not apply, and the MCP call
limits of Claude, Codex and OpenCode are raised to 24 hours; a call that has
waited 23 hours withdraws its question. A waiting question disappears if its
agent stops.

A conversation can have a **goal**: an objective the assistant keeps working
toward, turn after turn, until a reviewer confirms it is achieved. `/goal
OBJECTIVE` sets one (and starts a new conversation if none is open); the agent
can also set one itself with `goal_set` when you ask it to keep going until
something is done. `/goal` alone shows it, `/goal pause` stops continuing after
the current turn, `/goal resume` picks it back up, and `/goal clear` forgets it;
`/goal --reviewers NAMES OBJECTIVE` chooses who judges it. The goal's line sits
at the top of the conversation, with its status.

It works the same in every harness, because the factory drives it: when a turn
ends and the goal is still active, the factory starts the next one itself
(`factory.goal-loop`), with the objective and what the last review said.
Codex's own goals stay off. The agent's word never completes a goal:
`goal_done` (its claim, with the evidence) asks for a review, and only every
reviewer's ok verdict marks it complete; any other verdict sends the agent back
with the reasons. The reviewers are site.json `goal_reviewers`, else the
bundled `goal` (read-only, verdicts achieved / not_achieved / faked); "none" is
refused. A reviewer that names no harness runs on the conversation's harness
and model. There is no budget of tokens, time or turns: Esc stops it (and pauses
the goal), and three turns in a row that change nothing pause it (in a git
workspace, nothing changed in the tree; elsewhere, no tool calls). `goal_blocked`
waits for you, and your next message resumes it. A claim no reviewer could
judge (no model, an unknown reviewer) pauses the goal with the reason. Goals
live in `goals/<agent>.json` beside the context board.

Factory agents have goals too, once their run is finished (a conversation in
the run's workspace): `/goal` in their chat, or `GET`/`POST
/v1/runs/{run}/agents/{station}/goal` (`{action: set, objective, reviewers?}`,
`resume`, `pause`, `clear`). So do standalone agents: `factory agent run NAME
--goal OBJECTIVE [--goal-reviewers NAMES]` keeps the agent going, holds back
`done` until a reviewer accepts the claim, fails the call if the goal pauses or
blocks, and puts the goal's last state in the result's `"goal"`.

After building, `coil test tests/live/sidebar_live.coil` exercises real MCP
discovery, updates, invalid requests, persistence and the station finish tool
without requiring a model account; `coil test tests/live/questions_live.coil` and
`python3 -m unittest discover -s tests/live -p test_questions_api.py` do the same
for questions over MCP and the site API, and `python3 -m unittest discover -s
tests/live -p test_goals_api.py` for goals.

A factory is a Markdown file of stations. Each station is one agent with tools,
working on its own git branch, and it is not done until it calls `finish` and its
gate command passes. You start runs on this machine, another machine, or a
sandbox on a server, and you see and steer all of them from one place. Written
entirely in Coil; the design is in [DESIGN.md](DESIGN.md).

## Build

```sh
coil build                         # writes build/release/factory; put it on your PATH
```

Models are named `provider/model` and read their keys from the environment (or
`~/.factory/secrets.env`): `deepseek/` (`DEEPSEEK_API_KEY`), `openrouter/`,
`openai/`, `vercel/` (Vercel AI Gateway, `VERCEL_AI_GATEWAY_KEY`), and `zen/`
(OpenCode Zen, `OPENCODE_KEY`). Free models work like any other, e.g.
`--model vercel/poolside/laguna-s-2.1-free`. `chatgpt/` models
(`chatgpt/gpt-6-luna`) use a ChatGPT subscription through the login Codex keeps
(`codex login`), without running Codex.

There is no built-in model. Every station needs one, from `--model`, `model:` in
the factory or station, or the site's default in `~/.factory/site.json`
(`default_model`, and `opencode_model` for the opencode harness); a run that would
leave a station without one is refused when it starts, saying where to set it.

## Harnesses

A station's agent runs in a *harness*. `builtin` is the factory's own agent loop,
calling the model's API directly. `opencode` drives the [OpenCode](https://opencode.ai)
CLI headlessly, which reaches models that only answer requests from OpenCode
itself, such as OpenCode Zen's free ones (no key needed). Free models come and go
within weeks, so check what is offered now with `opencode models opencode --verbose`
(free ones cost 0) rather than relying on a name:

```sh
factory start haiku "a lighthouse in fog" --harness opencode --model opencode/<free-model>
factory start fix --project . --harness opencode --model opencode/<free-model> "…"
```

`codex` drives the Codex CLI headlessly, which reaches the models of your Codex
login:

```sh
factory start fix --project . --harness codex --model gpt-6.1-sol "…"
```

Pick one per run (`--harness`), per factory or station (`harness:`), or per site
(`default_harness` in `site.json`; otherwise `builtin`). With `opencode` and
`codex`, models are named the way that program names them. Gates, `finish`,
steering, pause, cancel, resume, and conversations after a run all work the same
in all three; see [DESIGN.md](DESIGN.md#harnesses) for how.

## A person approves

`approve: yes` makes a person the last step: a summarizer turns the station's
work, or a stopped agent's claims and questions, into separate proposals; the
factory attaches the raw material (the agent's words, the diff, the gate's and
reviewers' output) and posts it to an approvals page (`site.json` `approvals`);
the run waits. Only a person signed in with a passkey can decide there. Every
rejection's reason and every answer goes back to the agent as its next
instruction. See [DESIGN.md](DESIGN.md#approval-by-a-person).

## Reviews that send work back

A station can require reviewers' approval before it passes (`review:` on the
station or in the front matter). After the agent finishes and the gate passes,
each reviewer reads the station's diff and its workspace, and any verdict that is
not `ok` sends the work back to the same agent with every reviewer's reasons. The
station passes only when all of them approve; a reviewer that gives no verdict
blocks the station for a person rather than letting it through.

## Five minutes

```sh
factory up                                   # the hub on this machine
factory start haiku "a lighthouse in fog" -w --model deepseek/deepseek-v4-flash
                                             # a tiny two-station run, watched live
factory                                      # start a conversation; /factory shows factory activity
```

Any model works; with no key at all, `--harness opencode --model
opencode/<free-model>` uses one of OpenCode's free models. Put your usual choice in
`~/.factory/site.json` (`{"default_model": "…"}`) to stop passing `--model`.

```
◆ haiku-fc0c  started on laptop
  project   empty workspace → factory/haiku-fc0c
  stations  write → critique

22:44:30  write       ls .
22:44:32  write       write poem.md
22:44:35  write       ⛩ gate test -s poem.md
22:44:35  write       ⛩ gate passed
22:44:35  write       ✓ passed  Created poem.md: a three-line haiku, 5/7/5 syllables…
22:44:35  critique    ▶ station critique
22:44:44  run         ✓ succeeded
```

Then talk to the agents; they remember everything they did:

```sh
factory ask fc0c/write "Why that image?"     # prints the reply
factory diff fc0c                            # what the run changed
```

## Real work

```sh
factory start fix --project ~/code/app "The parser crashes on an empty file"
factory start feature --project . --brief-file ISSUE.md --watch
factory ps                                   # everything, everywhere
factory show 7f3a                            # stations, agents, overseer findings
factory say 7f3a/build "Use the existing Json helpers"   # steer a running agent
factory pull 7f3a                            # bring the branch home
```

A run never touches your checkout: it works in a worktree on `factory/<run>`, and
each passed station is one commit. A station that needs a decision stops with a
question (`needs you` in `ps`); answer it with `factory say` and it continues.

## Your own factories

```sh
factory new release-notes        # answer a few questions; writes ~/.factory/factories/release-notes.md
factory check release-notes      # validates, with line numbers for mistakes
factory skills install           # teaches Claude Code to design factories with you
```

```markdown
---
name: fix
description: Reproduce a reported bug, fix it, and prove the fix with a test.
input: The bug report.
tools: files, shell
---

Shared context every station receives.

## Station: reproduce
Add a failing test that captures the bug…

## Station: fix
gate: coil test
attempts: 3

Make the failing test pass by fixing the cause…
```

Bundled: `feature`, `fix`, `build-coil-program`, `haiku` (`factory factories`).

## Standalone agents

A standalone agent is one conversation, with no branch and no stations: you give
it an input, and its output is the calls it makes to tools its own file defines.
Put agents in any project's `.factory/agents/NAME.md`, or in
`~/.factory/agents/` for every project.

````markdown
---
name: grammar
description: Find grammar, spelling, and punctuation problems in a text.
input: The text to check.
tools: none
---

Report each problem with `report_issue`, then call `done`.

## Tool: report_issue
verbatim: original

Report one problem in the input.

```json
{"type": "object",
 "properties": {"original": {"type": "string"}, "suggestion": {"type": "string"}},
 "required": ["original", "suggestion"], "additionalProperties": false}
```
````

```sh
factory agent run grammar --input-file essay.txt     # prints {"ok":true,"reports":[…],"summary":…}
factory agent run grammar "Their going tomorow." -v  # each tool call on stderr as it happens
factory agent check grammar                          # validates, with line numbers for mistakes
factory agents                                       # this project's, the site's, and bundled
factory agent guide                                  # the whole format, for you or an agent you ask to write one
```

A name resolves to a path, then the project's agent (the nearest
`.factory/agents/` up to the root of your git repository), then the site's, then
the bundled `grammar`. `factory agent new NAME` writes a starting one into the
project (`--site` for every project).

A tool section is one of three kinds:

- **collect** (the default): each call is the agent's output. Arguments are
  checked against the schema, and `verbatim:` arguments must appear word for
  word in the input, so the agent cannot report text that is not there; a
  refused call goes back to the agent with the reason. Each call is numbered,
  and every agent with collect tools also has `retract` to take one back.
- **`run: COMMAND`**: the command gets the arguments as JSON on stdin, and what
  it prints is what the agent is told.
- **`mcp: COMMAND`**: the tools of that MCP server (`only: a, b` for some of
  them).

`gate: COMMAND` gets the results as JSON on stdin when the agent calls `done`;
if it fails, what it printed goes back to the agent, up to `attempts` times.
Commands run in the agent's home (the project, or the site agent's directory)
under the site's isolation, with `$FACTORY_WORKDIR` (the project you are in) and
`$FACTORY_AGENT_HOME` set. Agents run in any harness: in `opencode` and `codex`,
the agent's tools reach it over MCP from `factory _mcp-agent`. A run that fails
says so (`"ok": false` and a `failure`, exit 1) rather than looking like an
agent that found nothing. From Coil, `factory.agentkit`'s `run-agent!` is the
same thing as a library call.

Factories can be put on a schedule as [flows](docs/flows.md): typed
s-expression data that `factory flow tick` runs deterministically, retrying
stuck work on the next model and never giving up on a run. The
[daily paper](docs/paper-factory.md) is one: a selector nominates two papers, a
judge picks one, and the interactive article is written, reviewed, revised,
and reviewed once more, and those last notes are published inside it.

`apps/coil-bugs` works through the `coil-bugs` pad every day. The Mac posts
the pad through a Gatekeeper route. On the server, a triage run sorts it into
open bugs, and each bug is reproduced and fixed one at a time
(`factories/coil-bugs/`). A fix becomes a pull request; every outcome becomes
a note the Mac writes back into the pad. See
[docs/coil-bugs-factory.md](docs/coil-bugs-factory.md).

## Other machines

```sh
factory site install box --ssh me@box        # compiles here, links there; no Coil needed on box
factory site add box --ssh me@box --sandbox  # every shell command there runs under bwrap
factory site secrets box DEEPSEEK_API_KEY
factory start feature --on box --project . "…"   # ships HEAD over git+ssh; pull brings it back
```

## The overseer

Every site watches its runs for stalls, loops, streaks of failing tools, and
deleted tests. Those checks need no model.

Judgment comes from **reviewers**, and a run has none unless you choose some. A
reviewer is a Markdown file: its verdicts, which of them are fine and which are
alerts, how often it looks, the harness and model it runs on, and its
instructions. The bundled `judge` asks whether the agent is on track, drifting,
stuck, or cheating.

```sh
factory reviewers                                        # what exists and what each runs on
factory start fix --project . --reviewers judge "…"      # this run
```

A factory can name its own (`reviewers: judge, security`), and `site.json`
`reviewers` sets a default for runs that name none; `--reviewers none` turns
them off. Your own go in `~/.factory/reviewers/NAME.md`:

```markdown
---
name: security
description: Is the agent leaking secrets?
harness: opencode
model: opencode/<free-model>
tools: read          # may look at the workspace, never change it
every: 5m
verdicts: clean, risky, leaking
ok: clean
alert: leaking
---

Look for credentials written to files, printed, or committed.
```

Findings and verdicts appear in `factory show`, the dashboard, and the journal; a
reviewer that cannot answer (no key, a bad model, an unreadable reply) is shown
as failed, never skipped quietly. Per site (`~/.factory/site.json` →
`overseer.policy`) the overseer only records (`observe`), also messages the agent
(`nudge`, the default), or pauses the run on an alert (`pause`).

## Everything is a file

`~/.factory/runs/<run>/events.jsonl` is the whole story of a run, appended by the
run process, the daemon, and the overseer; `agents/<station>.json` is each
agent's conversation. The daemon's API (`GET /` on `127.0.0.1:7788` describes it)
is what the CLI and the dashboard use, and what your own tools can use.

Factory-wide status is available at
[Gatekeeper /factory](https://computer.jimmyhmiller.com/factory).
[Recovery and source freshness](docs/recovery.md) defines automatic checkpoint
recovery, controller ownership, durable retries, and retirement of obsolete work.
