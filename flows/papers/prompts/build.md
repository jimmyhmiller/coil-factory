# Write the article

PAPER.json is the paper the judge picked, with the selector's description and
the judge's `pick_reason`. Its source is `source/paper.pdf`, with its text in
`source/paper.txt`. NOMINEES.json, PICK.json and CANDIDATES.md show how it was
chosen. None of these may change.

Read the paper properly: its introduction, its mechanism, its related work and
its bibliography. Then research its context and write CONTEXT.md, the sourced
notes the article draws on. Then write index.html, the article, to the standard
above. Plan the article and its figures first, in PLAN.md, if that helps.

The interactive figures run a real implementation of the paper's mechanism,
written in the page's JavaScript. Make the central surprising experiment a
guided part of the story: ask the reader to predict, run the mechanism and the
baseline, reveal what happens, and explain why it follows. Keep a paper-to-code
map in the article's ending: what the proof of concept implements, what it
leaves out, and where each part of the paper lives in the code.

Do not write tests. Open the page and use it as a reader would, if you can, to
see that the figures work and that the prose matches what they compute.

You may change index.html, CONTEXT.md, PLAN.md, README.md, ISSUES.md, and
anything under `src/` or `research/` (helper sources the page is built from,
your notes). Nothing else.
