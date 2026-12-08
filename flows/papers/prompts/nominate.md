# Nominate two papers

SELECTION.json holds this run's fixed inputs: the date, the `mode` a coin chose,
the archive's address, and `prior_papers`, every paper an earlier day chose. Do
not edit it.

- In `archive` mode, both nominees are papers in the archive itself.
- In `inspired` mode, each nominee is a real paper outside the archive that is
  related to a paper in it (its seed). Say how they are related.

Read the archive to learn Jimmy's taste. Research at least five candidates in
this mode. Follow the original source links and read the papers themselves, not
just their abstracts. For each serious candidate, find its closest related work
and read enough of it to say what is really different. Do not claim "nothing
else is like it" without evidence; a failed search proves nothing.

A candidate must be in the fields above, in this run's mode, not in
`prior_papers`, not in an excluded family, with its original PDF obtainable,
and implementable as a proof of concept that runs in a web page. Its central,
surprising idea must be something an interactive figure can actually show.

Write CANDIDATES.md: every candidate you considered, with its source link, its
central idea, and why it is or is not in your top two.

Then nominate your two best in NOMINEES.json, as `{"nominees": [first, second]}`,
best first. Another model, the judge, picks one of the two, so make each
nominee's case honestly and completely. For each nominee give:

- `title`, `authors`, `year`, and `url`, the original source, where its PDF is
- `mode`, the selection's mode; `seed_title`, `seed_url` and `relationship`, the
  archive paper it comes from and how (in archive mode, the paper itself and the
  archive page)
- `wow_claim`: the surprising claim, in plain words
- `conventional_expectation`: what an experienced programmer expects instead
- `distinctive_idea`: the mechanism that makes the claim true
- `closest_related_work`: at least three related papers or systems, each with
  `title`, `url` and the `difference` that matters, from the sources
- `experiment`: what a reader would `prediction`, what is `observed` when the
  mechanism runs, and the `baseline` to compare it against
- `scope`: what a proof of concept would implement, and what it would leave out
- `case`: why it belongs in your top two, and the strongest argument against it

Download each nominee's original PDF to `sources/1/paper.pdf` and
`sources/2/paper.pdf`, following the order in NOMINEES.json, and extract its
text to `paper.txt` beside it with `pdftotext` or a PDF library.
