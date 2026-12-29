# SPEC-069-r1

## Product ask

Let the repository owner run factory agents in a second, authorized project through a protected GitHub Actions environment. Use a dedicated identity, verify the project and its resource group lock before sending work, and never switch projects automatically.

## Tests

- Leave the alternate environment unset. A normal review uses the original project without requesting alternate access.
- Select the alternate project and run the connection check. Expect a report of the checks without a model call, source text, account names or addresses.
- Approve a review in the alternate environment. Only the alternate project receives the review. A pull request asking for another endpoint cannot change it.
- Keep the group locked but point the endpoint at a project in another group. Expect a failed check and no review sent to either project.
- Remove the group lock, leave a lock on one resource and retry. Expect the review to stop. Denying permission to read the locks has the same result.
- Let the alternate project run out of quota. Expect a failed run, no approval and no retry against the original project.

## Acceptance criteria

- Existing installations keep their current behavior without any new settings. Only the owner can explicitly select the alternate mode for factory agent runs. An unknown choice stops the run.
- The choice applies to the whole run, including retries and calls to other agents. Issues, pull requests, labels, agent replies and external callers cannot choose a project or supply connection settings.
- Alternate access requires the designated protected GitHub environment, the trusted default branch and approval by an authorized reviewer before sign-in. Missing protection, denied approval or an untrusted run cannot grant access. No submitted code runs with that access.
- Sign-in uses short-lived GitHub OIDC credentials trusted only for this repository and environment. The dedicated runtime identity can use the approved project and read the necessary resource and lock details. It cannot deploy agents, change access, remove locks or use other projects. No personal login, stored key or default identity is used.
- Before sending any work, each alternate job verifies the signed-in identity, tenant and subscription against the approved settings. It confirms from the cloud resource records that the exact project belongs to the expected resource group and that its endpoint matches. A matching name alone is not enough.
- The expected group itself must have a CanNotDelete lock. Missing, unreadable or conflicting settings or checks stop the job before any agent call. The factory never creates or changes a lock to pass a check.
- The owner can run the same checks without sending work or calling a model. The job summary shows the selected mode and which checks passed, failed or were skipped. Logs, errors and public reports never expose credentials, identifiers, resource names, addresses or raw service errors.
- Neither mode falls back to the other on any failure. A failed connection or agent call cannot count as approval or successful completion. Existing tests, review and merge rules still apply.
- Document how an authorized owner sets up the environment, verifies permissions, checks readiness, selects the alternate mode and switches back for future runs. Explain that the lock protects against deletion, not unauthorized use or spending. Use placeholders only.
