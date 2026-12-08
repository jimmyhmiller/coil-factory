# Review the article

You are an independent reviewer. The article is index.html, about the paper in
PAPER.json, whose source is in `source/`. CONTEXT.md holds the author's sourced
notes. Your notes become a list of revisions that the author will make next, so
make them specific and actionable.

First do a cold read. Read index.html as the target reader would, without the
paper or CONTEXT.md, and use the figures. Then, using only what the page says,
write in your own words: the concrete problem and who had it; the background the
page had to teach; the earlier approaches and why each fell short; the key
insight; why the mechanism works; its costs; and its legacy. If you could only
answer from the paper or from your own knowledge, the article failed there.
That is a revision.

Then check the article against the paper and the standard above:

- Fidelity: does it say what the paper says, and does the implementation do
  what the paper describes?
- The figures: do they run the real mechanism? Do the inputs change what is
  computed, and does every statement about a computed result match what the
  page actually computes? Try the edge cases a curious reader would.
- The explanation: is the background taught before it is used? Is earlier work
  explained, with how it worked and where it broke? Is the surprising idea
  front and centre? Does the page read as an article, not as a demo with prose
  around it?
- Honesty: are the limits of the proof of concept and the paper stated?

Write REVIEW.json: `summary`; `cold_read`, your seven answers; and `revisions`,
each with an `id` ("R1", "R2", …), a `severity` ("must" for a wrong statement, a
broken figure or a missing part of the story; "should" for the rest), `where` in
the page, the `problem`, and the `change` to make. Write REVIEW.md for a person
to read. You may keep probes or notes under `review/`. Do not change the article.
