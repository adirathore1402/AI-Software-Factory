# SPEC-040-r1

## Product ask

Give the owner a read-only local preview of the linked Issue and role attribution for factory tasks and generated product PRs.

## Acceptance criteria

- Accept a task branch with an optional PR number or a generated product branch with a required PR number in this repository. Print a local report on success. Reject other inputs, unavailable evidence and failed identity checks with a nonzero exit and no partial report.
- Resolve a task from its permanent claim and linked bot Issue. Verify the task exists in the pinned specification. With no PR number show the linked spec, Issue and waiting state only if the Issue is open and no matching PR exists, including closed PRs. Otherwise require a matching PR number. A historical PR can be reported after its Issue closes.
- With a PR number, require the expected same-repository branch targeting main, one visible plain paragraph closing line for the assigned Issue and exactly that GitHub closing reference on the same head. Reject inconsistent or missing evidence. Link both pages and show the revision. Include the pinned spec for tasks.
- For either PR type show the opener role and implementation attribution; when merged also show the merge revision and independent merger role. A known bot is automation. A GitHub user matching the repository owner ignoring case is owner; another user is contributor. Missing, deleted or unrecognized actors are unknown, not a reason to discard verified links.
- For tasks report chat assistance only from one plain paragraph line `Implementation: Chat-assisted`. Otherwise report unknown, even after approval. Quotes, code and linked labels cannot declare authorship. A task without a PR has no author or merger attribution.
- For a generated product PR require the permanent proposal tag, original request fingerprint and original or descendant head. Credit Developer only for the linked original proposal and label later edits unknown. Allow historical closed requests for preview only; keep actual work restricted to open requests.
- Show only verified links, identifiers, role labels and fixed descriptions. Never copy names, requirements, logs or comments. Do not write to GitHub or change review, merge or release decisions. Check and release results are separate from this identity preview.
