# SPEC-049-r1

## Product ask

Check offline that a factory app or agent release still refers to the exact commit requested and tested, even after waiting for another release.

## Tests

- A merge requests commit A. The run, checkout, successful build and current main all identify A. Expect a match. Change each one to B in turn and expect a refusal.
- A manual run on main has no explicit commit. Refuse it even if the checkout, build and main agree. Repeat with a branch name, short commit and failed build.
- The first check passes. Main changes while a release waits or between two agent updates. Refuse the next update using the new observation, even if the earlier check passed.

## Acceptance criteria

- Check supplied evidence for this factory's app or agent release on main. Require the matching repository, release workflow, target, main branch and run. Accept only a main push with its resulting commit or a dispatch with an explicit intended commit. For a merge dispatch also require the confirmed merge commit to match.
- Require the intended commit, run commit, checked-out commit, successful build commit for this run and observed main head to be identical full 40-character lowercase hexadecimal commit IDs. Refuse missing, malformed, unsupported, conflicting or unsuccessful evidence.
- Evaluate each supplied observation independently. An earlier match cannot substitute for a new check after waiting or immediately before another activation. A missing or changed observation must stop the check.
- Document and test both release targets offline, including refused cases. Return a clear match or refusal without exposing private input. A match alone is not permission to deploy. Do not contact services, change workflows or modify live resources.
