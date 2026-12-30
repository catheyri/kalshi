# Protocol annotation correction

The frozen protocol's second `implementation_amendments` reason incorrectly describes all six conference-definition discrepancies as neutral games and says none is routed. That sentence was based on the first three displayed mismatch examples. Full verification after evaluation found **five neutral games and one home game**, Tulsa–Wichita State (`401858357`) on March 24, 2026.

The implementation, candidate definition and output arrays used the correct predeclared rule throughout: nonneutral games with matching conference memberships use corrected efficiency; neutral games use v0. The home game was therefore routed, while the other five were not. Pace retained the original ESPN competition flag. The preparation artifact records all six original values.

This is a correction to the explanatory annotation and an overly restrictive verifier assertion, not a change to the model, population, observed results or acceptance policy. The frozen protocol is preserved byte-for-byte for provenance. The user-facing progress statement and README were corrected explicitly. The final verifier checks all six actual routes. No re-evaluation, tuning or default change followed from this correction.

See [original protocol](protocol.json), [preparation audit](results/preparation.json) and [verification](results/verification.json).
