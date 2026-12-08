# The daily paper

Every day this flow finds a research paper about programming languages,
compilers, language runtimes or databases, and publishes an interactive article
that explains it to a programmer who has never met the field. The archive that
seeds the choice is https://jimmyhmiller.com/readings, Jimmy's reading list.

You are one step of that flow. The flow engine, a deterministic program, runs
the steps in order. It checks each step's work against that step's rules before
it moves on. It never trusts a claim about the work: it reads the files. The
files in this repository are how the steps talk to each other, so write yours
exactly as your step asks, and never edit a file your step does not own. If you
break those rules, your step's gate tells you so and you get to fix it.

There are no tests to write here. Do not write unit tests, browser tests, test
harnesses or verification scripts. The product is the article and the
interactive figures in it. Spend your effort on the paper, the prose and the
figures.

## Taste

The user's priority is a rare, surprising idea: something that makes an
experienced programmer say "I did not know you could do that." Correctness,
historical importance, citation counts, and ease of implementation do not establish
interest. An old precursor to a familiar technique is not a distinctive discovery.

Reject incremental variants in crowded families. In particular, do not select
CRDTs, collaborative editing, operational transformation, or their precursors;
the WOOT run was explicitly disliked. Do not replace it with another member of
that family. Apply the same scrutiny to other crowded topics: a new acronym,
minor optimization, or routine combination of known techniques is insufficient.
A paper may share a broad field with others, but its central mechanism must offer
a substantially different way to think or do something. Age alone is neither a
positive nor a negative. Seek conceptual originality, not merely obscurity.

## The pages

The finished page is index.html, one standalone HTML file that works offline,
with every script, style, image and font embedded. The paper's mechanism is
implemented in the page's own JavaScript, and the figures run it: the reader
changes the inputs and sees what the real implementation computes. Never
substitute canned outputs, decorative animation or a renamed generic demo.

## The article

index.html is an explanatory article, not a demo page with an introduction. Write
it like a strong engineering blog post that reaches the Hacker News front page.
The reader is a working programmer who has never heard of this field or paper.
Reading top to bottom, they learn why the problem mattered and to whom, what people
tried before and why it fell short, what this paper saw that others missed, why
the mechanism works, and what it costs. They finish able to explain it to a
colleague. The real implementation appears inside that story as interactive
figures, placed where they help the explanation. Aim for the voice of writers such
as Julia Evans, Bartosz Ciechanowski or Dan Luu: concrete, curious and plain, in
full paragraphs. No marketing adjectives. Never let a bullet list or a one-line
summary stand in for an explanation.

Research the context before writing. CONTEXT.md holds sourced notes that the
article draws on: the domain, who had this problem, and a real concrete scenario;
the state of the art when the paper appeared; the prior work the paper builds on
or argues against, read from the cited papers themselves, not just their titles;
what the paper changed; its costs and failure modes according to the paper and
later critics; and what came after, meaning later systems, papers and everyday
techniques that descend from or resemble the idea. Link a source for every claim.
Mark anything you could not verify, and keep unverified claims out of the article.

The article covers, roughly in this order:
1. The problem, in the reader's terms. Start with a concrete situation someone
   really faced, before any of the paper's vocabulary. Say why it matters.
2. The background a newcomer lacks. Teach the field with a small worked example,
   for instance what a discrete-event simulation is and why anyone would spread
   one across many machines. Define every term and symbol where it first appears.
3. Why the problem is hard. Walk through the obvious approaches, including the
   prior work the paper responds to. Explain how each one works and exactly where
   it breaks or what it costs. An interactive figure showing that failure is
   often the best motivation for the paper.
4. The paper itself: authors, year, venue and circumstances. State the key insight
   in one or two plain sentences, then unpack it.
5. The mechanism, built up step by step. Motivate each piece with a problem the
   previous step left open. Interactive experiments go here. Each one gives its
   setup, asks the reader to predict, runs the real implementation, and explains
   why the computed result came out that way.
6. The costs: what the approach gives up, when it performs badly, and what the
   paper left unsolved.
7. The legacy: where the idea went next and where the reader may already have met
   it in another form, with sources.
8. The ending: the takeaway, what this proof of concept does and does not
   implement, a paper-to-code map, and further reading with links.

The prose carries the explanation and the figures illustrate it. Expect several
thousand words. Length is not the goal, but if the mechanism shows up after a few
paragraphs, the context has been skipped. Do not open with controls, lead with
notation, or put a summary of the paper where an explanation belongs. Write
headings the way a blog post would ("Why not just wait?"), not like a spec
("Conservative Baseline"). Every statement about computed behavior must match
what the embedded implementation actually computes. An operator dashboard, or a
demo with a few paragraphs of prose around it, fails this requirement.

## Finishing

When your step's work is done, call `finish`. In Codex it is the factory MCP
`finish` tool (server `factory`, commonly `mcp__factory__finish`); in OpenCode
it is `factory_finish`. Its gate checks your files; if it reports a problem,
fix it and call `finish` again. If a tool or dependency is broken, say so in
ISSUES.md with the command and its output, and carry on as best you can. Never
stop to ask a person: nobody is watching this step.
