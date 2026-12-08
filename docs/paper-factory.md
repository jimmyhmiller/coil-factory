# Daily paper articles

Every day at **09:00 America/Indiana/Indianapolis** the paper flow
(`flows/papers/papers.flow`) finds a research paper about programming languages,
compilers, language runtimes or databases, and publishes an interactive article
about it. The reader is a programmer who has never met the field. A fair coin
decides whether the paper comes from the archive at
<https://jimmyhmiller.com/readings> or is a paper outside it, inspired by one in
it.

The flow is data, run by the deterministic flow engine (`factory flow tick`, see
[flows.md](flows.md)). Its paper-specific steps and checks are a small Coil
program, `paper-steps` (`apps/papers`). **A day never fails.** No step can veto
the paper, nothing is drawn at random, and a stuck or bad attempt is retried on
the next model, forever, until a person stops it.

## The steps

| Step | Who | What it leaves |
| --- | --- | --- |
| seed | `paper-steps seed` | SELECTION.json: the date, the coin's mode, every earlier paper |
| nominate | free model, then paid | NOMINEES.json: the selector's **top two**, each with its case, its closest related work, and its PDF and text under `sources/1` and `sources/2`; CANDIDATES.md |
| pick | the judge | PICK.json: which nominee is more interesting, and why. The judge must pick one |
| lock | `paper-steps lock` | PAPER.json and `source/` from the pick. The paper joins the history at once |
| build | free model, then paid | index.html, the article; CONTEXT.md, its sourced research |
| review | the judge | REVIEW.json: a cold read and a list of revisions |
| revise | free model, then paid | the revised article; REVISIONS.json answering every revision |
| final-review | the judge | FINAL_REVIEW.json: notes for the reader. Nothing is revised after it |
| publish | `paper-steps publish` | the final notes put into the article; the export; the library page |
| notify | `paper-steps notify` | a Signal message (best effort) |

Each agent step's work is checked by its gate and again by the engine:
schemas for its JSON (`flows/papers/schemas`), `paper-steps` checks for what a
schema cannot say, and a list of the only files it may change. The selector
cannot touch SELECTION.json, the judge cannot edit the article it reviews, and
the reviser cannot touch the review. Prompts are in `flows/papers/prompts`; the
shared one, `context.md`, holds the taste, the article standard and the rule
that **there are no tests**: agents write the article and its interactive
figures, never test suites or verification scripts.

### Taste

The selector researches at least five candidates in the day's mode and
nominates two. A candidate must be in the fields above, not an earlier day's
paper, not in an excluded family (CRDTs, collaborative editing and operational
transformation, after the WOOT run), with its original PDF obtainable, and
with its surprising idea demonstrable in a web page. The judge reads both
papers and picks the one more likely to make an experienced programmer say "I
did not know you could do that." There is no bar a paper must clear, so there
is nothing to fail.

### The article

index.html is a standalone, offline page (`paper-steps check-article`): an
explanatory article in the voice of a strong engineering blog post. It covers
the problem in the reader's terms, the background a newcomer lacks, why the
problem is hard, the paper and its insight, the mechanism built up step by
step, its costs and its legacy. Interactive figures run a real implementation
of the mechanism in the page's JavaScript. The full standard is in
`prompts/context.md`.

### Two reviews

The judge reviews the finished article twice. The first review is a cold read,
answering from the page alone what the problem was, the background, the prior
work, the insight, the mechanism, the costs and the legacy, plus a list of
revisions marked "must" or "should". The revise step answers every one
(`paper-steps check-revisions`). The final review produces notes (corrections,
caveats, weaknesses, strengths) that `publish` puts into the article as a
**Reviewer's notes** section at the end, with a line at the top pointing to it.

## Models

Agent steps name model sources from the flow:

- `free`: the top-ranked model of the free-model registry (`paper-models.timer`,
  `scripts/paper_factory/models.py`, still Python). It discovers OpenCode's free
  models, tests each through the same harness paper runs use, and ranks them; its
  page is `/papers/models.html`. A ranking older than two hours is not used. A
  free attempt that stalls, blocks, fails or leaves rejected work counts against
  its model for three days (the registry reads the engine's state).
- `paid` and `judge`: `gpt-6.1-sol` through Codex, on the existing subscription.

`nominate`, `build` and `revise` try `free` first, then `paid` from the second
attempt on. `pick` and both reviews use `judge`. When the provider refuses free
models until a person acts (the anonymous daily quota is spent), the source is
paused until the provider's retry time, and no model is blamed.

## The library, requests and Signal

`/srv/paper-factory/index.html` (Gatekeeper's authenticated
<https://computer.jimmyhmiller.com/papers/>) lists every article and every run
in progress, with its stage and, once the judge has picked, its paper. The
engine runs `paper-steps library` after every change to its state, and the page
re-reads itself every two seconds while something is running. Each article is
exported to `/srv/paper-factory/RUN/`, holding the repository's files, `RUN.json`
(the paper, the commit, and every step and attempt) and `bundle.zip`.

**Another paper today** posts to Gatekeeper's `paper-requests` function
(`gatekeeper-functions/funcs/paper-requests`), which accepts only a passkey
browser session and writes `/var/lib/paper-requests/<id>.json`. The flow's
`Requests` trigger queues one run per file, `DATE-2`, `DATE-3`…, and
`paper-flow-requests.path` starts a heartbeat the moment a file lands.

`notify` sends the title and link through the server's signal-cli daemon
(`paper-factory-signal.service`), with the account, socket and the one recipient
taken from the existing Signal setup's `.env`. A failure is recorded and passed
over: the article is already published.

## Data

| Path (under `~/.local/share/paper-factory`) | What |
| --- | --- |
| `flows/papers/` | the installed flow, prompts and schemas |
| `bin/factory`, `bin/paper-steps` | the engine and the steps, copied at install |
| `flow/state.json`, `flow/repos/RUN` | the engine's state and each run's repository |
| `papers/history.json` | every paper chosen, so no day repeats one |
| `papers/library.json` | published articles and the old controller's days |
| `state/models.json`, `config.json` | the free-model registry and its settings (`flow_state` points at the engine's state) |

## Status and controls

```sh
F=~/.local/share/paper-factory
$F/bin/factory flow status $F/flows/papers/papers.flow
$F/bin/factory flow start  $F/flows/papers/papers.flow       # another paper now
$F/bin/factory flow stop   $F/flows/papers/papers.flow RUN
$F/bin/factory flow resume $F/flows/papers/papers.flow RUN
journalctl --user -u paper-flow.service -n 50
```

## Installing

Build both programs for Linux on the Mac (`coil emit-obj src/main.coil --target
x86_64-unknown-linux-gnu`, for the factory and for `apps/papers`), link them on
the server (`cc X.o -o X -lcurl -lpthread -lm -ldl`), copy `flows/papers` and
`scripts/paper_factory` (the registry, into `runtime/`) there, and run:

```sh
paper-steps install-linux --factory ~/.local/share/paper-factory/bin/factory \
  --flows path/to/flows/papers --signal-cli PATH/TO/signal-cli \
  --signal-env ~/Documents/Code/signal/.env [--enable]
```

It copies itself to `bin/paper-steps` and the flow to `flows/papers`, checks
the flow, writes and verifies the units (`paper-flow.service` and `.timer`,
`paper-flow-requests.path`, `paper-models.service` and `.timer`,
`paper-factory-signal.service`), and with `--enable` starts them and retires the
Python controller's `paper-factory-daily.timer` and
`paper-factory-requests.path`.

Moving from the Python controller was done once: `paper-steps migrate --from
state/state.json` wrote `history.json` and `library.json` and listed the old run
ids and answered request ids, which `factory flow reserve` and `factory flow
skip-requests` gave to the engine, so it never reuses a day's id or answers an
old request again.
