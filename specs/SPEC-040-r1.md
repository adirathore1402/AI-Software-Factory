# SPEC-040-r1

## Product ask

Let the owner preview which Issue a factory task or generated product PR belongs to and who opened, implemented and merged it, without publishing anything.

## Acceptance criteria

- Resolve a task from its permanent claim and linked bot Issue. Verify the task exists in the pinned specification. With no PR number show the linked spec, Issue and waiting state only if the Issue is open and no matching PR exists, including closed PRs.
- With a PR number, require the expected same-repository branch targeting main, one visible plain paragraph closing line for the assigned Issue and exactly that GitHub closing reference on the same head. Reject inconsistent or missing evidence. Link both pages and show the revision. Include the pinned spec for tasks.
- Label opener and, only when merged, merger independently. A known bot is automation. For a GitHub user, compare the login with the repository owner ignoring case; otherwise report contributor. Missing, deleted or unrecognized identities are unknown. For tasks report chat assistance only from one plain paragraph line `Implementation: Chat-assisted`. Otherwise report unknown, even after approval. Quotes, code and linked labels cannot declare authorship.
- For a generated product PR require the permanent proposal tag, original request fingerprint and original or descendant head. Credit Developer only for the linked original proposal and label later edits unknown. Allow historical closed requests for preview only; keep actual work restricted to open requests.
- Show only verified links, identifiers, role labels and fixed descriptions. Never copy names, requirements, logs or comments. Do not write to GitHub or change review, merge or release decisions. Check and release results are separate from this identity preview.
