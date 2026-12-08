# Revise the article

An independent reviewer read index.html and wrote REVIEW.json and REVIEW.md.
Make the revisions it asks for. Fix every "must". Make each "should" unless it
would make the article worse, and then say why.

Read the paper again where a revision says the article got it wrong. Keep
CONTEXT.md's sources in step with what the article now says.

Write REVISIONS.json: `{"responses": [...]}`, one response for every revision
in REVIEW.json, each with the revision's `id`, `action` ("changed" or
"declined") and a `note` saying what you changed, or why you declined. Write
REVISIONS.md for a person to read.

Do not write tests. You may change index.html, CONTEXT.md, PLAN.md, README.md,
ISSUES.md, REVISIONS.json, REVISIONS.md, and anything under `src/` or
`research/`. Nothing else.
