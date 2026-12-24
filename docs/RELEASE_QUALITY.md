# Release Quality Gate

No new or changed script is released until the five checks below are done and
recorded. The gate exists because v5.1.0 was released with 17 bugs in a new
module while all 977 OQ tests passed: the tests, the prototype and the scripts
shared the same assumptions.

## The five checks

1. **Known answers.** Every bound, verdict and sample size is tested against a
   source outside the script: a published value, a closed formula, or a
   simulation of the error rate. A bound that claims 95 % confidence must be
   shown to hold about 95 % of the time. A prototype written by the same author
   does not count.
2. **Bad input.** Damaged copies of a valid file give the correct result or a
   clear stop, never a report on part of the data. Minimum set: a character that
   is not UTF-8, one and two stray quotes, a trailing separator, a short row, an
   empty value, a text value ("n/a") in every column the script uses, decimal
   commas, a byte-order mark with Windows line ends, and blank lines at the end.
3. **Round trip.** Every printed value that a user carries forward (threshold,
   sample size, acceptance number) is fed back in and gives the same decision.
4. **Tests can fail.** Deliberate errors are put in the script, for example a
   wrong tail, `<` instead of `<=`, or n - 1 instead of n. Each must be caught by
   at least one OQ test. The errors are removed before the commit.
5. **Independent review before the tag.** Someone, or a fresh session, that did
   not write the code tries to break it. Every bug found becomes an OQ test, and
   its pattern is searched for in all other scripts.

## Working efficiently

1. **After a fix, run only the affected tests.** For a shared file such as
   `bin/jr_helpers.R`, these are the tests of every script that uses it.
2. **One full run per release:** the release OQ, on the release commit.
3. **Give the independent review the exact range of changes**, for example
   `git diff v5.1.0 HEAD`, and confirm the range before the review starts. A tag
   alone reviews the wrong changes.
4. **A second review only when the first one led to large changes.** Fixes that
   were not reviewed again are named in the record.

## The record

Create `docs/quality/vX.Y.Z.md` before the release commit, with one line per
check in exactly this form. The text after the colon says what was done and
where the evidence is.

```
Scripts: jrc_example, jrc_other
- [x] Known answers: ...
- [x] Bad input: ...
- [x] Round trip: ...
- [x] Tests can fail: ...
- [x] Independent review: ...
```

A check that is left out is written as `- [skipped] <check>: approved by <who>,
<reason>`. It needs the maintainer's explicit approval.

`tools/owner_prepare_release.py` refuses to make the release commit when a
script changed since the last tag and the record is missing or incomplete. It
can check that the record is complete, not that the work was done well.
