# SPEC-045-r1

## Product ask

Rehearse app promotion and rollback privately using two verified releases. Prove which version would serve requests without touching the deployed app or needing another subscription.

## Tests

- Two releases from the default branch have successful build, deployment and smoke checks. A newer workflow on another branch reports success but skipped deployment. Use only the two verified versions. Reject a missing smoke result even on the default branch.
- Verify a candidate package, then substitute a different package from the same revision. Refuse the switch. Also refuse an unknown baseline, a live destination or a request to spend money.
- Run the same 100 synthetic requests twice per version. With complete measurements and otherwise correct responses, two errors in 200 and a candidate p95 exactly 1.5 times the healthy p95 meet the limits. Three errors, higher latency, a wrong answer or missing measurements must each prevent promotion.
- After a successful local switch, confirm the new revision and result. In a separate trial return the wrong revision after the switch. Restore the previous version, verify its revision and result, and report failed promotion even when recovery succeeds. Repeat with a correct smoke result from the wrong revision after restoration: recovery must stay unconfirmed and the next switch must be blocked.
- Interrupt the local switch. On restart, observe the serving version before taking another action. If restoration cannot be confirmed, report an incident and block the next switch. Replay a completed promotion and expect the recorded outcome and an unchanged switch count.

## Acceptance criteria

- For the factory app only, use trusted offline evidence for two distinct merged default-branch revisions in order. Require successful build, deployment and smoke checks for each exact revision. Refuse missing, conflicting or skipped evidence. A green workflow alone is insufficient.
- Start with the healthy predecessor serving locally. Use the same verified candidate package for the trial and switch. Recheck revision and package digest immediately before switching. Do not rebuild, substitute a newer revision or run unreviewed proposals.
- Compare the two 100-request runs per version against the same inputs and expected results. Require all 200 measurements per version, no incorrect successful response, at most 1% failed requests per version and a candidate p95 no more than 1.5 times the positive healthy p95. Count timeouts as failures at their deadline. Use the 190th shortest duration of each 200, including failures.
- After switching require the candidate revision and expected smoke result. On failure keep or restore the previous version. Confirm recovery only when the served revision matches the predecessor and its smoke result is correct. If either check fails or is unavailable, report an incident and block further switches. Demonstrate recovery in under five minutes. Measure from failure detection to verified restoration and flag recovery taking five minutes or more. A successful rollback is not a successful promotion.
- Allow only one switch at a time. Reconcile interrupted work against observed service before resuming. Block new switches while state is uncertain. Replaying a completed promotion must return its recorded outcome without another switch, whether the promotion succeeded or failed. Record the run, revisions, package digests, test totals, latency, outcome, recovery time and next action without exposing private data or credentials.
- Label every result as a local rehearsal, never deployment evidence or permission to release. Use only synthetic requests and local resources. Do not contact external services, change live traffic, provision resources, require credentials, incur charges or modify existing deployment, approval or agent safeguards.
