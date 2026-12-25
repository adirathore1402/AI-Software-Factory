# SPEC-045-r1

## Product ask

Promote a verified app release from staging to production without rebuilding it. Keep the previous version serving if the candidate fails.

## Tests

- A candidate passes staging. Try to promote a different package from the same commit, use approval for another target, or supply only a successful workflow link. None may change production.
- Try a development-only subscription, a missing production spending allowance, a pull request, or a staging identity with no production authority. Stop before changing live traffic.
- In a private rehearsal, run the same 100 synthetic requests twice against a known healthy version and twice against the candidate. With complete measurements and correct responses, two errors in 200 and a candidate p95 exactly 1.5 times the healthy p95 meet the limits. Three errors, higher latency, a wrong answer or missing measurements must each prevent promotion.
- A healthy candidate passes a limited production trial but serves the wrong revision after full promotion. Restore the previous verified version, check its revision and behavior, and report failed promotion even if recovery succeeds.
- Interrupt a traffic change. On restart, verify the actual state before taking another action. If restoration cannot be confirmed, report an incident and block the next release. Replaying a completed promotion must not change traffic again.

## Acceptance criteria

- For the factory app only, require a reviewed and merged revision, its passing trusted build, the exact package verified in staging and a verified healthy production predecessor. Bind production authorization to that revision, package digest and destination. Recheck all evidence immediately before changing traffic. Do not rebuild or silently substitute a newer revision.
- Keep production separate from development and staging. Require a protected production target, an eligible subscription, separate deployment authority and confirmed spending coverage including recovery. No pull request, staging identity or model may authorize promotion. Missing or conflicting evidence stops the release. Never treat an environment name as proof of eligibility.
- Before full promotion, expose the candidate only to controlled synthetic traffic in production. Compare the two 100-request runs per version against the same inputs and expected results. Require all 200 measurements per version, no incorrect successful response, at most 1% failed requests per version and a candidate p95 no more than 1.5 times the positive healthy p95. Count timeouts as failures at their deadline. Use the 190th shortest duration of each 200, including failures.
- After promotion verify the served revision and smoke result. On any failed check keep or restore the previous version and verify service before claiming recovery. Measure from failure detection to verified restoration and flag recovery taking five minutes or more. A successful rollback is not a successful promotion.
- Serialize traffic changes with other releases. Reconcile interrupted work against observed service before resuming. Block ordinary promotion while state is uncertain. Record the run, revision, digest, test totals, latency, traffic outcome, recovery time and next action without exposing target details, private data or credentials.
- Demonstrate both healthy promotion and verified recovery in a private simulated rehearsal, including recovery in under five minutes. Keep tests and rehearsal off live infrastructure and distinguish them from production evidence. Preserve existing build, approval, release and agent safeguards. Do not provision resources or grant permissions.
