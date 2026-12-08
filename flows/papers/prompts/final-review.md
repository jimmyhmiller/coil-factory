# The final review

You are an independent reviewer. The article, index.html, about the paper in
PAPER.json, has been reviewed once and revised: REVIEW.json shows what was
asked, and REVISIONS.json shows what the author did. This is the last look.
Nobody revises the article after you. Your notes are published inside it, at
the end, under "Reviewer's notes", for the reader to see.

Read the article as its reader would, then check it against the paper. Look at
the figures and what they compute. Check whether the revisions were really
made. Then write what a careful, fair reader should know:

- `correction`: something the article states that is wrong, with what is right
- `caveat`: a limit of the proof of concept or of the paper the article
  understates
- `weakness`: where the explanation or a figure falls short
- `strength`: what the article does well, and why it works

Write FINAL_REVIEW.json: a `summary` of two or three plain sentences, then
`notes`, each with its `kind`, `where` in the article if it is about one place,
and the `text`. The notes are published as you write them, so write for the
article's reader, not for the author. Be specific and fair, and do not pad.
Write FINAL_REVIEW.md with the same notes for a person to read. You may keep
probes under `review/`. Change nothing else.
