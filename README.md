# AI Software Factory

The factory turns an owner's GitHub Issue into a tested pull request. A second repository can use the same agents and review rules without copying the factory or deploying the sample app.

## Verify GitHub MCP

As the repository owner, run **Actions > Check GitHub MCP > Run workflow** on `main`. The official server runs locally on the runner with only the job's read-only token. It lists the root and reads `README.md` at the run commit. A pass means the returned text matched the checkout. The checkout is only a comparison, never a substitute for an MCP read. No agent or Azure login is needed for this check.

## Ask a factory agent

The reusable clients are in [factory/mcp_clients/](factory/mcp_clients/). Run them through the commands below, not as standalone modules. The [question command](factory/ask_agent.py) selects one source. For the offline tests, install the factory dependencies and run the listed commands from the repository root. They simulate responses without a model, credentials or a live server.

| Client | Run | Test offline |
| --- | --- | --- |
| [GitHub](factory/mcp_clients/github.py) | Run **Actions > Check GitHub MCP** on `main` for the pinned README check, or choose **GitHub** in **Ask a factory agent** for a question. | `python -m pytest factory/tests/test_github_mcp.py` |
| [Microsoft Learn](factory/mcp_clients/learn.py) | Run **Actions > Ask a factory agent** on `main`, select **managed-identities** as the source, leave records blank and ask what managed identities are. | `python -m pytest factory/tests/test_ask_agent.py -k learn` |
| [Azure](factory/mcp_clients/azure.py) | With the [local setup below](#ask-for-a-live-foundry-version-locally), run `python factory/ask_agent.py --azure-version Developer` and ask for the latest version. | `python -m pytest factory/tests/test_ask_agent.py -k "azure or local"` |

The GitHub check runs `python factory/github_mcp.py` at the checkout root with `github-mcp-server` on PATH, the Python packages in `factory/mcp-requirements.txt`, and the workflow's `GITHUB_REPOSITORY`, `GITHUB_SHA` and `GITHUB_PERSONAL_ACCESS_TOKEN` environment variables. It needs no Azure packages or Azure credentials. It exits successfully only if the pinned root lists README.md and the pinned file matches the checkout.

Run `python -m pytest factory/tests/test_github_mcp.py factory/tests/test_ask_agent.py` for all three clients, including question routing and project selection.

Learn answers display short excerpts from the public pages chosen by the agent, rather than model prose that could repeat a private question.

The **source** menu defaults to GitHub. For public Microsoft Learn evidence, select `managed-identities` or `azure-functions`, leave records blank and ask about that topic. Only a fixed public query and official Learn result addresses go to Learn. The question goes to the selected Foundry agent, not to the documentation service. Compare the `microsoft_docs_fetch` page keys with the cited links. Documentation is not evidence of live deployment state.

As the owner, choose **Actions > Ask a factory agent > Run workflow** on `main`. Select Planner, Developer, Security-Guard, Reviewer, Spec-Validator or Approver. Ask “How does the factory create GitHub Issues from approved specifications?” Leave **records** blank for code only. Compare the answer's commit-specific links with the `get_file_contents` reads in the job log.

For live status, enter space-separated keys such as `issue:131 pr:132 checks:132` in **records**. Ask for the status of each. The agent can request only those live records and repository content at the run commit. Live links can change after the run. Do not provide private information. The job logs read identifiers, not record contents.

Foundry exposes `learn_read` for the selected documentation topic and two functions for GitHub questions. `github_search` finds path hints in this repository's default-branch index; a hit is not evidence. `github_read` browses from the root at the run commit or reads a selected live record. Only the question host executes functions for the selected source. Ordinary jobs stop on unexpected tool calls.

Each question has 12 tool attempts and 80,000 characters of conversation context. Empty searches, unknown paths and duplicates return guidance and count against the budget. Only listed regular files up to 64 KiB are available. The host checks citation ranges against supplied evidence, not the interpretation. Check the summary for cited steps, missing evidence or a limit message; a green job alone does not prove an answer. Missing access stops the run without a fallback. Answers are advisory, even from the Approver. Trusted automation still verifies original inputs and owns writes, status checks and merges.

If the search index declines a query, the agent can still browse through the same pinned GitHub MCP connection. The host allows one wait for model throttling and one correction of a rejected answer. Neither resets the tool budget or relaxes citation checks.

### Ask for a live Foundry version locally

Use an existing Azure CLI sign-in authorized to read agents in the configured factory project and run its agents. Set `FOUNDRY_PROJECT_ENDPOINT` in the local `.env` file. With the factory Python dependencies and the official `azmcp` executable on PATH (tested with `@azure/mcp@4.0.0-beta.11`), run `python factory/ask_agent.py --azure-version Developer`. Enter **What is your latest Foundry version?** at the prompt. Substitute any of the six role names listed above. Do not enter private information.

The deployed agent can request `azure_read` only for its own latest version. The local host calls the read-only Azure MCP `foundry` tool with `agent_get` and keeps only the matched role and version. The live source label does not certify traffic, release success or health. Missing access stops the lookup; other questions have insufficient evidence. This is not an Actions source: the workflow identity can interact with agents but does not need permission to read definitions.

## Configure Azure locally

For a new deployment, copy [the example](infra/main.example.bicepparam) to `infra/main.local.bicepparam`. For an existing deployment, preserve the original parameters under that local name before updating the checkout. Only the example is tracked. Back up the local settings privately.

Set the regions, names, budget and first day of the initial budget month. Keep that date fixed on updates. Match the exact GitHub OIDC subjects for your repositories: only the factory's `azure-dev` environment deploys. Add a uniquely named entry to `githubAgentsSubjects` for each trusted `factory` environment. Validate locally with `az bicep build-params --file infra/main.local.bicepparam --stdout` redirected to a null sink; the output contains the resolved values.

The app release does not read local files. In the factory repository's `azure-dev` GitHub environment, set the Actions secret `AZURE_RESOURCE_GROUP` to the deployed group name. Keep `WEBAPP_NAME` and the OIDC identity settings aligned with that deployment. The group name selects the destination; it does not grant Azure access.

In **Settings > Environments > azure-dev > Deployment branches and tags**, choose **Selected branches and tags**. Add only the branch `main`, with no tag rules. GitHub enforces this setting separately from the workflow files. Both app and agent releases require a successful build on `main`, including manual releases. Pull requests can still run tests without deploying.

## Estimate one run offline

Pipe one UTF-8 JSON snapshot to `python -B factory/budget.py`. The example fits exactly: 500 available and 500 maximum. Exit 0 means the supplied figures fit now; exit 1 means stop. A `null` amount is unknown. This does not check a provider, reserve money, protect against concurrent runs or authorize spending.

```json
{
  "now": 1798761600, "start": 1796428800, "end": 1799107200,
  "as_of": 1798761540, "max_age": 60, "currency": "INR",
  "balances": {"subscription_limit": 1200, "subscription_used": 300, "credit": 800,
               "factory_limit": 800, "factory_used": 100},
  "commitments": {"previous": {"scope": "factory", "maximum": 200}},
  "complete": true, "hosted": true, "runner_confirmed": true,
  "steps": {"review": 2, "release": 1},
  "quote": {"review": {"attempts": 2, "maximum": 150}, "release": {"attempts": 1, "maximum": 200}}
}
```

Use UTC Unix seconds, inclusive start and exclusive end. `as_of` dates the entire snapshot; `max_age` is in seconds. Use one currency (INR or USD) in integer minor units throughout. Supply nonnegative integers up to 10^15. Factory usage is included in subscription usage. Credit is the remaining balance before unbilled commitments. List each outstanding commitment once with scope `factory` or `other`. Do not combine evidence from different periods, times or currencies.

The example describes a synthetic two-step run, not a price list for this repository. Build `steps` from the proposed work **before** looking at prices. Include every potentially paid downstream action, even if it only runs on approval or failure. For example, if a release can trigger a readiness probe and evaluation, add both to `steps` and `quote`. Use unique labels of 1-64 characters. For each step:

1. Count all possible attempts, including the first call, retries and repeated calls. Two reviews with up to two retries each need six attempts, not two. Use a positive integer.
2. Set `quote` for the same label with that exact `attempts` count and the `maximum` cost of **one** attempt. A missing or extra label, unknown price or mismatched count stops the estimate. Zero means known free, not unknown.
3. Set `complete` to true only if the list includes all possible paid work and all outstanding commitments are accounted for. Otherwise set it to false: neither total is reliable, so both are unknown. For a complete list with an unknown price, retry count or outstanding amount, use null for that field. The check stops but keeps the unaffected total. Expired balances also stop the check without hiding the arithmetic total of a complete quote. The check cannot discover work omitted from both lists.

Set `hosted` to true if **any** job in the chain uses hosted runners. Set `runner_confirmed` to true only after separately checking sufficient allowance for the entire chain, including retries. If coverage is unknown or insufficient, keep `hosted` true and set `runner_confirmed` to null or false respectively. Both stop the estimate even when the monetary quote fits. Only runs with **no hosted jobs** use `hosted: false` and `runner_confirmed: null`.

## Rehearse app promotion and rollback offline

This [local rehearsal](specs/SPEC-045-r1.md) is **not deployment evidence or permission to release**. It calls the calculator's WSGI entry point directly, without a listener, credentials, external services or spending. Use Python 3.12+ in a trusted checkout and a private local working directory. Do not share or edit its `scratch/rehearsal/` packages or SQLite journal.

The reviewed offline records are Release **51253573716** at `f4700663a69b3b07aa6c81d2dc5cda422f16ca27`, then **51419482839** at `8509b81a7cb59b0ca25de62f9bfe2928cd02b43a`. Each merged `main` revision passed Build, deployment and smoke at that revision. Docs run **51259456180** skipped deployment and does not qualify. These are fixed inputs, not a live status lookup.

Both revisions used `product/app.py` blob `eb3d63daa2726e039f94f9facc6cc647bcd7406d` and `product/src/calculator.py` blob `bcaf0bfdbe3813d68cd7b995ea654b77768208de`. A copy of these two files is kept in `factory/rehearsal_app/`, and the rehearsal reads the app only from there. The copy stays the same when the sample app in `product/` changes, so the rehearsal does **not** test the current sample app. Do not edit the copy: if one of its files is changed or missing, the rehearsal reports `blocked` before it runs any app code. A shallow checkout supplies the bytes, **not** the trust decision. The first run stages two local packages once. Each pinned SHA-256 covers the revision plus LF (`version.txt`), app and calculator, in order, separated by NUL, with source CRLF normalized to LF. These are not historical ZIP hashes. Only verified source bytes execute; the same staged package is checked again before switching.

From the repository root with no prior rehearsal, run each command separately. A positive run number up to 999999 identifies one attempt. Exit 0 means local promotion only; **exit 1 is expected** for failures, interruptions and blocks.

```text
python -I -S -B factory/rehearsal.py 1 rollback
python -I -S -B factory/rehearsal.py 2 interrupt
python -I -S -B factory/rehearsal.py 2
python -I -S -B factory/rehearsal.py 3
python -I -S -B factory/rehearsal.py 3
```

With passing measurements, run 1 injects a wrong revision after switching. Expect `failed`, the predecessor's `served` revision, `smoke_result` of `5` for 2 + 3 and two switches. Run 2 stops after the committed route change. Restart observes the candidate (`restart_observed`) before restoring and verifying the predecessor. Run 3 promotes and verifies the candidate. Its replay returns the same record with five cumulative switches. A completed ID always replays its historical result, not current status. A new ID requires the healthy predecessor. An exclusive SQLite lock serializes trials; a new request during unfinished work reconciles that work instead.

The app's loaded version must agree with the package. The rehearsal checks the package again while the route update is still uncommitted. Before replay, recovery or a new switch, it checks every stored report against its checksum, run, outcome and pinned releases. A changed or unreadable record blocks the operation. These checks detect inconsistent local data, not deliberate changes to both a record and its checksum. Use a fresh directory for a new rehearsal; older journals without checksums cannot be resumed by this version.

If the route change raises an error, the rehearsal discards any uncommitted update and checks the actual route. Even if the candidate started serving, the run must restore the predecessor rather than report promotion. Only the predecessor route, served revision and correct answer together confirm recovery. A missing acknowledgement is recorded separately from this check.

A failed trial rechecks the predecessor rather than reporting its earlier smoke result. On restart, the route and switch count must agree with the last completed run and the pending operation. The served revision must also confirm the route before another switch. An unavailable or conflicting observation on restart records an incident. Losing the route on either switch records an incident immediately with an unknown switch count, not zero. Failure time is saved before restoration begins so a restart includes the interruption.

For a separate incident trial, run `1 incident` instead of `1 rollback` in a fresh private working directory using the absolute script path. This also injects a wrong revision with a correct answer after restoration. Expect `incident`, no confirmed recovery time and a persistent block on new switches. Stop and investigate uncertain state; do not delete the journal to retry. After a completed exercise, archive the entire rehearsal directory privately before starting an independent one.

Each version gets two identical passes over 100 synthetic additions. Inspect `healthy` and `candidate`: 200 measurements each, no wrong successes, at most two failures each. `p95_ns` is the 190th shortest including failures. Stop waiting at one second and count a timeout at that deadline. A timed-out WSGI call can finish later, but its result is ignored. At most three workers can remain occupied. A request that never started is a missing measurement, not a timeout. A recorded incorrect success fails the gate even at the deadline. Candidate p95 must be at most 1.5 times the positive predecessor p95. Real local timings vary; a failed gate never switches. `recovery_ns` measures failure detection through verified restoration using the local wall clock across restarts; `slow_recovery` flags five minutes or more. Run `python -B -m pytest factory/tests/test_rehearsal.py -q -p no:cacheprovider --tb=short` for deterministic boundaries and restart tests.

## Check agent release or rollback evidence offline

With `factory` on the Python import path, call [agent_evidence.compare](factory/agent_evidence.py) with two lists of plain records: the intended snapshot (or saved predecessor for rollback) and independently obtained observations. Include every factory role exactly once in each list, even unchanged roles.

- Expected: `{"role": "Planner", "version": 4, "definition": definition}`. Use a positive integer version and the complete prompt definition from `as_dict()`: model, instructions, kind, reasoning with effort, function tools and all other recorded settings. Keep JSON value types and list order; object field order is immaterial.
- Observed: the same fields plus `enabled=True`, `active=True`, `draft=False`. A different version with identical instructions fails. Do not fill in missing flags or substitute an update receipt.
- For a previously absent role, pair `{"role": "Planner", "absent": True}` with `{"role": "Planner", "confirmed_absent": True}` only after confirmed absence. A failed lookup is not confirmation. Extra record fields, including pending updates, are refused.

Read the result's `matched` boolean and `reason`. A match is neither deployment evidence on its own nor permission to release. No service calls or changes are made. Run `python -m pytest factory/tests/test_agent_evidence.py` to exercise matches, failed lookups, partial updates and rollback with local definitions.

## Check a release revision offline

Call [release_identity.matches](factory/release_identity.py) with the expected `target` (`app` or `agents`), `run`, `attempt` and `checkpoint`. The last three are positive decimal strings. Supply four plain records with string fields, as in the [offline examples](factory/tests/test_release_identity.py). Bind all four, including the request receipt, to the same factory repository, `refs/heads/main`, target, full workflow reference, run and attempt.

- `request`: a `push` event supplies `after`. A `workflow_dispatch` supplies an explicit `revision` and `source` of `manual` or `merge`. A merge also needs the independently confirmed `confirmed_merge` commit.
- `workflow`: the event, run revision and, for dispatches, the independently recorded `source`. A manual request cannot replace a merge request. The app uses `release.yml`; agents use `release-agents.yml`.
- `build`: the same release workflow reference, the `build` job, its `success` conclusion and tested revision.
- `observation`: the current checkpoint, checked-out commit (`checkout`) and observed main head (`main`). Use a new checkpoint after waiting and immediately before each activation, with a fresh observation from the same attempt.

Only identical full lowercase commit IDs qualify. `False` means stop; `True` means the supplied evidence matches, not permission to deploy. The caller must supply trusted records and advance the checkpoint. This check cannot independently observe live state. Run `python -m pytest factory/tests/test_release_identity.py` for both targets.

## Replay an interrupted release offline

Use [release_recovery.replay](factory/release_recovery.py) with a trusted run record and an optional independent observation. See the [simulated examples](factory/tests/test_release_recovery.py) or run `python -m pytest factory/tests/test_release_recovery.py`. Replay never starts an activation, contacts a provider or writes a journal.

The record identifies `kind` (`app` or `agents`), positive integer `run`, intended commit `revision`, unique 32-character lowercase hex `operation`, whether a change was `attempted`, and the exact `affected` targets that differ between `previous` and `intended`. Supply `previous_verified=True` only for a verified predecessor. For the app, record the deployment identity, package SHA-256 and revision. For agents, use the full expected snapshots described above, including unchanged roles.

Evidence must independently identify that same kind, run, revision and operation. Include `settled` and the `observed` state: the exact app state plus `served` revision and passing `smoke`, or active agent observations. A role with only `{"role": "Planner", "acknowledged": True}` remains unresolved without discarding other verified roles. Neither an acknowledgement nor workflow status confirms activation.

`stopped` means no attempt; `unchanged` means the intended state was already verified. `partial` and `uncertain` block both activation paths. Only settlement and a complete match establish `activated` or `restored`. The summary lists affected, verified and unresolved targets and the next action. A cleared recovery block is not permission to deploy.

An incomplete stop record stays blocked. `affected` lists planned changes only. For an observation, `verified` and `unresolved` cover the app or all six roles, including unchanged ones. A complete predecessor match verifies the predecessor. Otherwise each target is compared with the intended state. Missing, unavailable, draft and mismatched roles remain unresolved. When any planned change is confirmed but the full snapshot does not match, the outcome is `partial`.

`verified` and `unresolved` describe targets, not settlement. Settlement applies only after a change was attempted; a stopped run with an exact predecessor or intended snapshot does not wait for it. A pending attempted operation with an exact snapshot can have no unresolved targets and still be `uncertain` and `blocked`. Wait for settlement and observe again. Never decide whether to proceed from the target lists alone.

## Run the tests

From the repository root, run `python -m pytest factory` for [factory tests](factory/tests/) and `python -m pytest product` for [product tests](product/tests/). Add `--collect-only -q` to either command to list individual cases without running them.

CI runs the product suite in a sealed container. Keep [web page tests](product/tests/web/) in their subfolder: the product agent only reads and edits test modules directly under `product/tests/`.

## Verify an app package offline

From the repository root, use Python with a local Git installation supporting `--no-lazy-fetch`.
Use a full lowercase commit ID, not a branch or a short ID:

```python
from factory.app_package import build, verify

revision = input("Local commit ID: ")
payload, digest = build(revision)
verified = verify(revision, payload, digest)
```

`build` reads committed `product/app.py` and `product/src` without executing them.
The ZIP timestamp comes from the selected commit alone, independent of Git's log output
encoding. No parent history is required.
It uses literal paths even when the calling shell enables Git globbing or case-insensitive matching. It adds
`version.txt` and returns ZIP bytes and a SHA-256 hex digest. `verify` rebuilds independently;
hand off only its returned bytes. A `PackageError` means stop, including when objects are
unavailable, names conflict, or either input differs. To avoid ambiguous extraction, the package
rejects overlong path components, Windows short-name patterns such as `CALCUL~1.PY`,
control and format characters, line and paragraph separators, and names that collide after
Unicode normalization and case folding. A committed empty directory under `product/src`
also fails rather than disappearing from the file-only ZIP.
Neither call deploys or authorizes a release.

## Connect a Python project

Use a personal repository. The Issue author and the person adding `ready` must both match the repository owner's GitHub ID. Organization-owned repositories do not meet that rule.

1. Add `factory.toml` at the project root. Use two different folders. The factory writes Python modules directly in `source` and `test_*.py` files directly in `tests`. Keep tests compatible with the [isolated test image](factory/sandbox/Dockerfile).

   ```toml
   source = "api/src"
   tests = "api/tests"

   [releases]
   "test-artifact.yml" = ["api/"]
   ```

   Omit `[releases]` to skip release dispatch. A trailing slash matches a directory; other entries match exact files. Keep the project's release workflow push paths in sync and enable `workflow_dispatch`. The merge job uses the rules already on the default branch because a push made with the workflow token does not normally start another workflow.

2. Allow private workflow sharing from the factory and allow its actions in the project. Enable squash merging and Actions-created PRs. Create the labels `ready`, `in-progress`, `in-review`, `blocked` and `done`.
3. Configure the project's `factory` environment and its Azure OIDC trust for the agent consumer identity, not the deployment identity. Set repository secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `FOUNDRY_PROJECT_ENDPOINT`. Pass only those three names to both shared workflows.
4. Add these files under the project's `.github/workflows/`. Pin shared workflows and external actions to full reviewed commit SHAs. Grant each caller the combined permissions of its called jobs; each job narrows those permissions.

| Project file | Trigger | Responsibility |
| --- | --- | --- |
| `build.yml` | `pull_request`, `workflow_dispatch` | Run the project's tests in a job named `test` with read-only access. |
| `approve.yml` | `pull_request_target`, `workflow_dispatch` | Call [approval](.github/workflows/approve.yml). Forward the PR number as numeric input `pr`. Use the same PR event types as the shared workflow. |
| `factory.yml` | `issues` with `types: [opened, labeled]` | Call the [Issue workflow](.github/workflows/factory.yml). |
| `test-artifact.yml` (optional example) | `workflow_dispatch`, matching default-branch pushes | Run the project's own release, such as publishing a test receipt. |

Use `OWNER/FACTORY_REPO/.github/workflows/approve.yml@FULL_SHA` as the job's `uses` value, replacing the placeholders. For the Issue caller, change the filename to `factory.yml`. When updating shared scripts, update their action pins in the reusable workflows before updating the caller pins.

Define a required `workflow_dispatch` number input named `pr` on the approval caller. The dispatch event carries it as text. Convert it before passing it to the shared job:

```yaml
with:
  pr: ${{ github.event.pull_request.number || fromJSON(github.event.inputs.pr) }}
```

## First review and first Issue

The PR installing approval cannot review itself. Run the pinned factory Approver from a separate trusted workflow against the exact setup commit and trusted base. Never run the PR's code in that reviewer. Wait for the actual `Approval bot` status and `test` check. Workflow changes require a local handoff: from a trusted factory checkout, set `GH_REPO` to the project, `PROJECT_DIR` to its trusted default-branch checkout and `PR_NUMBER` to the PR number. Run `python factory/merge_pr.py --check`, then `python factory/merge_pr.py` only when ready. It rechecks approval, tests, outstanding reviews and unresolved threads.

Once the workflows are on the default branch, open a small Issue with exact expected results and add `ready`. Follow `in-progress` to `in-review` to `done`. For `blocked`, open the run linked in the progress comment. If the comment shows an open PR instead, check the PR first. If its tests and review never started, check the Issue's **Factory** run in the Actions tab. After an automated merge, verify the release in the **project's** Actions tab against the squash commit.

### Follow progress on the Issue

Each Issue the repository owner opens gets one progress comment. It shows the current state and what to do next:

| State | When | Next |
| --- | --- | --- |
| Waiting to start | The Issue was opened without `ready`. | Add `ready`. |
| Working | The Issue has `ready` and its run started. | Nothing. The comment links to the run. |
| PR opened | The run opened a PR. | Follow the linked PR. |
| Starting review | The factory is asking for another review of the same PR. | If this does not update, check the approval workflow before retrying. |
| Review requested | GitHub confirmed the new review run. | Nothing. The comment links to the PR and run. |
| Approved | The Approver agent approved the PR. The merge attempt has started and waits for the tests. | Nothing while it runs. |
| Paused | Review or merge found the Issue closed or different from the original request. | Reopen it if closed, restore the original title and body and add `ready` again. |
| Merged | The PR was merged. | Nothing. |
| Stopped | The run ended without a PR, or the PR was not approved or merged. | Follow the next step in the comment. |

When a run ends, the comment also lists the results in order: the plan was made, each failed try with its cause, the tests passed, and the Reviewer agent approved. A try fails when it breaks the file rules, fails its tests or needs changes from the Reviewer agent. A stopped run shows one reason:

| Reason | Next |
| --- | --- |
| The safety check refused the request or its code. Azure's own safety filter counts too. | Clarify the Issue and add `ready` again. |
| There was no usable plan, no code changed, all tries were used, or the Reviewer agent refused the change. | Clarify the Issue and add `ready` again. |
| An agent gave no clear decision, or the Azure service had a problem. | Add `ready` again. |
| The code was approved, but its PR could not be opened. | Check the run log, then [finish the PR](#finish-an-interrupted-pr). |
| The reason is not known. | Check the run log. |

The agents' job cannot write to the Issue. It leaves a list of fixed names, and the last job checks them again. If the list is missing or not possible in one run, the comment says that the results are not available.

After the PR is opened, `approve.yml` updates the comment when a review or a merge attempt ends. It adds the approval and the merge below the results. If the PR stops, the comment shows the first reason that applies:

| Reason | Next |
| --- | --- |
| The Approver agent found the tests too weak, found that the code does not do what the Issue asks, or asked for changes that a person needs to check. | Push a correction to the PR. |
| A person asked for changes, or a comment on the PR is unresolved. | Settle or resolve it, then start the approval workflow again. |
| The review broke off without a verdict. | Check the PR, then start the approval workflow again. |
| The tests failed. | Fix what failed, then start the approval workflow again. |
| The tests gave no result within 15 minutes. | Wait until they finish, then start the approval workflow again. |
| The merge had another problem. | Check the PR, then start the approval workflow again. |

To retry a **stopped or paused PR**, fix the blocker and add `ready` again on the Issue. The factory removes `ready` and checks the original request, the open PR, its current commit, passing tests and resolved feedback. It restarts normal review on the same PR or explains what is still wrong. A rejected commit still needs a correction. A new commit starts review by itself.

This does not regenerate code, rerun tests or replace a PR. Repeated `ready` during active work does not start a second run of the agents or review. For interrupted publication, check the original run's failed jobs instead. If a review start is uncertain, check the approval workflow before retrying. To start it manually, open the linked workflow, choose **Run workflow** and enter the PR number. The review comment on the PR still shows only the verdict.

The waiting state needs the `opened` event and the others need `labeled`, so the project's `factory.yml` must pass both. Issues opened by anyone else get no progress comment and start no work. The comment never quotes the Issue, agents, tests or errors. If GitHub refuses an update, the comment can be out of date, but the work continues. **Re-run failed jobs** in Actions keeps the last state on the Issue until that attempt ends.

### Keep generated work tied to the request

With the [Issue binding runtime](specs/SPEC-011-r1.md), the writer publishes `agent/issue-N` and the permanent `factory-request/issue-N` tag together. The tag points to the first commit, which records a fingerprint instead of the Issue body. Restrict tag writes to trusted automation. Never delete or move these tags. Finish any older generated PRs before adopting this runtime.

Review and merge each require an open Issue with the original identity, title and body, exactly one matching `Closes #N` outside HTML comments, and a head at or descended from the tagged commit. The Approver compares the code with those requirements. Generated product reviews publish the verdict without the model's free-form explanation, which could quote the Issue. Restore an accidental edit or use a new Issue for changed requirements. A rejected commit still needs a correction commit.

If the Issue is closed or changed, review pauses with an `error` before calling the Approver. The merge also checks the Issue, even after approval. Restoring the original request does not start a review or merge anything. Restart the approval workflow to review the same commit. This does not clear an earlier rejection or skip any checks.

### Finish an interrupted PR

If the run stops while it opens the PR, open that run in **Actions** and choose **Re-run failed jobs**. The agents do not run again. The run checks the approved files again, compares what is already on GitHub with its own work, and then does only what is missing:

- If the branch and tag are not there, it saves both. If both hold exactly this run's work, it uses them.
- If there is no PR, it opens one. If the Issue's only PR is open, comes from that branch, targets the main branch and closes the Issue, it uses that one.
- It starts the tests and review and marks the Issue as `in-review`.

In every other case it stops before it changes a branch, tag or PR. The log of the `open-pr` job then says which of the branch, request tag or pull request does not match.

There is one exception. After saving the branch and tag, the run checks the PRs once more. If another PR appeared in between, it keeps the branch and tag, opens no PR and says so.

What to do for each mismatch:

- **A PR from another branch**: close it or remove its link to the Issue, then re-run the failed jobs.
- **One closed PR from the branch**: reopen it if you still want it, then re-run the failed jobs.
- **Several PRs from the branch**: a re-run cannot choose. Keep one open and start its checks yourself, as described below.
- **Branch or request tag**: find out who changed it. Do not delete, move or overwrite either one. If the work on the branch is good, continue it through normal review. Otherwise close the Issue and start again with a new one.

The approved files are kept for one day. After that, a re-run cannot download them and stops. If the branch and tag were already saved, open the PR from the branch yourself with one `Closes #N` line. Then run **Build** on that branch and **Approval bot** with the PR number in **Actions**. If neither was saved, add `ready` to the Issue again.

## Propose a factory requirement

Describe one change: **what you want and what counts as success**. Examples are optional. The Planner chooses how to build and test it.

**Starting with just an outcome?** As the repository owner, open a draft PR to main from this repository with one new spec. Include only the matching title and Product ask. The Planner can fill in the criteria. If it needs a product decision, it keeps one comment up to date. Copy its `/answer` line into a new PR comment and give numbered answers on the following lines:

```text
/answer 123456
1: yes
2: Show Not available
```

Use the current number from the comment, not this example. Put `/answer` first, with no quoted text above it. `yes` accepts the suggestion. To change a suggested goal, give the full goal instead. Use short plain text and no private information. You can answer a subset, then use the updated comment for the rest. Editing the draft starts a fresh round.

The factory keeps the confirmed goal in Product ask and records each detail question and answer under Tests. The Planner can use different wording. The independent Spec Validator checks the criteria against those decisions before approval.

After saving the spec, the publisher waits briefly if GitHub still shows the previous commit. It requests review only when the draft shows the exact saved commit. If it stops, compare the PR head with the **Clarify a draft request** run before retrying. Don't mark an incomplete draft ready yourself.

Here is [SPEC-012](specs/SPEC-012-r1.md) in the new form. This is an example, not a replacement for the approved record.

```markdown
# SPEC-012-r1

## Product ask

I want a connected project to check work against my original request so a later edit can't get the wrong change approved.

## Acceptance criteria

- The reviewer sees the original request.
- Work cannot merge if the request has changed.
- Rejected work needs a correction and a fresh review.
```

Add one new file in a spec-only PR. For example, use `specs/SPEC-016-r1.md` with the matching title `# SPEC-016-r1` if 016 is the next unused number. Write the ask on one line (up to 400 characters). A completed spec needs 1 to 99 testable acceptance criteria covering the entire ask. To include examples, put `## Tests` between Product ask and Acceptance criteria. Use a separate `- ` bullet for each example and criterion. Omit Tests rather than leaving it empty. Implementation PRs still need verification evidence, independent approval and passing tests.

The factory creates one Issue and numbers the criteria for you. To change a request, submit the complete new version with the next revision number, such as `SPEC-016-r2`. Don't edit the original. Earlier approved specs keep their original task lists.

The trusted approval workflow reads the proposed Git blob, not executable PR code. The Spec Validator must pass before the Approver can approve the same head. An invalid or ambiguous response blocks the approval. This check does not change the owner-only product Issue flow.

The Spec Validator submits one structured result via `submit_spec_review`. Text verdicts, mixed replies and repeated calls stop review. Only `APPROVE` advances to independent review. Question mode remains read-only and separate.

Ordinary and spec reviews require the reviewer to call its review form: `submit_code_review` for the Approver's ordinary review and `submit_spec_review` for both spec reviewers. A finished reply that does not hand in the form exactly once, such as prose only, a different form or two forms, is a review error that names the form. It records no decision and can be retried on the same commit. A cut-off reply keeps its current error. Verified product reviews and tracked task reviews keep their own formats.

When a complete form breaks a reporting rule, that reviewer gets one correction of its own form. In a spec review the Approver starts only after the Spec Validator approves, and its correction is separate. It is told only the refused parts, `review` for the whole form or `finding N`, and the fixed wording of every rule each one broke, never the refused text. Naming `review` names none of its findings. The correction must keep every finding that was not named unchanged and may hold at most as many other findings as were named. Each of those may correct or replace a named finding, and leaving one out withdraws it. It cannot approve if the first form did not. A refused correction is a review error that lists the broken rules, such as `finding 1 quote` or `review correction`. A first reply without exactly one form, with a missing or unexpected field, cut off or stopped by a provider failure gets no correction, and a correction like that ends with the same error.

### After a rejected review

An `Approval bot` failure from GitHub Actions blocks that commit in this repository. Fix the issue and push a **new commit** for review. Editing the PR, reopening it or retrying the same commit cannot clear the rejection. Review and merge both check the full status history. An infrastructure `error` is different: once the service recovers, retry the review on the same commit if it has no rejection. All normal checks still apply.

For a verified product PR, a rejection solely about tests or requested behavior can include a private `repair=tests` or `repair=behavior` step output. Mixed findings, safety concerns and malformed replies stay blocked without a hint. The category is not published in the review comment and does not authorize a change or a merge.

### How task Issues are created

An automated spec merge dispatches **Spec Issues** on `main`. To replay a missed handoff, run `gh workflow run spec-issues.yml --ref main -f pr=64` with the merged spec PR number. The workflow checks the automatic merge, approval run, reviewed blob and current revision. It does not run proposed code or use Azure credentials. The Issues track work; they do not give the product agent permission to edit the factory.

Each task has a repository-local tag prefix such as `factory-task/SPEC-001-r1/T01/`. GitHub accepts only one creation of the `claim` tag. Only that winner sends an Issue creation request. The `issue-N-ID` tag records the number and numeric identity. Both point to the spec merge. These are durable records, not release tags: **do not delete or move them**. Repository writers who can modify tags are trusted; restrict such access before adding contributors.

After a lost response, replay looks for the exact bot-created marker across open and closed Issues. A unique match repairs the link. No match, multiple matches or conflicting records stop the run. Inspect the original run and task records before resolving uncertainty; never clear a claim just to retry. Replays of linked tasks reuse the number without reopening closed Issues.

### Implement a factory task

Use a branch such as `task/SPEC-001-r1/T02`. Put `Closes #67` (using the actual linked Issue number) in the PR and one line per assigned criterion under **How it was tested**, for example `- AC-07: test_missing_evidence passed and rejected the missing result.` Include the actual checks and observed outcomes. The Approver receives the criteria from the pinned spec. The merge script rechecks the task, active revision and evidence lines. The factory's spec-only and product-only PRs and other repositories do not need a task branch.

A replacement revision is a complete new task list. The handoff links the preceding revision's Issues and closes unfinished ones as superseded. Completed Issues stay closed. A missing prior record blocks the replacement handoff rather than dropping the trace.

See [how tracked tasks are reviewed](docs/tracked-task-review.md).

A tracked review error is **not a verdict**. Check `stage=model-request`, `get_task_context` or `submit_task_review` in the job log. `check=provider-error` or `provider-blocked` means the service call failed or was blocked. `output-limit` means a reported limit; `incomplete-response` means the response did not finish. `missing-call`, `extra-output`, `call-shape` and `submission-shape` identify protocol problems. `criterion`, `location`, `finding-rules`, `decision-rules`, `correction` and `report-size` identify rejected evidence. No new comment is posted. A review error can be retried; a rejected commit still needs a new commit.

## Preview linked work

Set `GH_REPO` to this repository and use authenticated `gh`. Run `python factory/activity.py task/SPEC-039-r2/T01 200` for a linked task, omit the PR number for an unstarted task, or supply a generated `agent/issue-N` branch and its PR number. This local preview writes nothing. Missing or inconsistent links stop it without a partial report. A task counts as unstarted only if no PR from its branch in this repository targets `main`, open or closed. If GitHub no longer knows where such a PR came from, the preview stops.

Use one plain closing line, such as `Closes #N`, matching GitHub's sole closing reference. Factory review accepts only `Closes`. A second closing directive for the same Issue still counts as a duplicate, even inside a sentence. For tasks, a single plain `Implementation: Chat-assisted` line is a declaration, not independent proof. Markdown hard breaks can separate these lines. The preview compares GitHub's own rendering of the description with renderings in which candidate lines are tagged. The converter it uses is stateless and stores nothing. A line counts only if GitHub shows its tag in a plain Markdown paragraph, not raw HTML, the source has the same literal text, and the tag changed nothing else that readers see. Quotes, code, tables, links and other formatted examples neither supply evidence nor count as duplicates. Raw HTML text without formatting and escaped or encoded text look like plain lines to readers, so even beside a genuine line they make the closing invalid or the authorship unknown. The preview credits Developer only for a verified original generated proposal, not subsequent edits. It labels opener and merger separately from implementation.

For later edits, the preview checks that the comparison starts at the tagged proposal and ends at the PR head. It will not attribute work from a comparison for another revision.

## See where the time went

Set `GH_REPO` to this repository and use authenticated `gh`. Run `python factory/step_times.py SPEC-053-r1` for one merged spec, or name several to compare them. Each task of a spec is one change. The report runs only when you start it, only reads GitHub records and calls no agent.

| Step | Starts | Ends |
| --- | --- | --- |
| Spec review | The spec PR is opened | The spec PR is merged |
| Issue creation | The spec PR is merged | The task Issue is created |
| Coding | The task Issue is created | The first PR from the task's branch is opened |
| Code review | That first PR is opened | A PR from that branch is merged into main |
| Release | That PR is merged | The last job of the release runs for the merged commit ends, whatever its result |

**These are elapsed times, not working time.** Coding includes time when nobody was working, such as nights and waiting for a free agent. Code review includes fixing rejected commits. The report does not show rejections, failed tests or cost.

- `Unfinished` shows the time so far. `Not started` means the previous step has not ended.
- `No release run found` means GitHub has no release run for that commit. Many changes need none.
- `Unavailable` means a time should exist but could not be read, or the step's end is recorded before its start. It is never counted as zero. It also covers a task whose Issue was being created but is not linked yet. If GitHub does not return the spec itself, all five steps show it.
- `Not confirmed` means the spec is not merged or its records disagree. A PR from the task's branch must close exactly the task's Issue, or the records disagree. The other changes are still shown.

With more than one change, the totals use only finished steps with a known time and count a spec review shared by several tasks once.

## Check agent releases

Run `python factory/deploy_agents.py` to preview changes without calling a model. On `--apply`, each distinct model needed by a new or changed agent must answer a small live request with exactly `READY` before any version is created. This includes instruction-only changes. Unchanged agents require no probe.

Each probe has a 45-second deadline and no retries. If readiness fails, verify the configured deployments and the release identity's inference access. No substitute model is selected. This check does not roll back a later error during version creation.

When applying a changed or new Spec Validator, the release also tests its proposed model, instructions and tools before creating any versions. A complete spec without examples must pass, contradictory criteria must return `CONTRADICTION`, and an omitted outcome must return `COVERAGE`. A mismatch or unavailable evaluation stops the release. Preview and unchanged validators skip these evaluations.

After creating a validator version, the release repeats the complete and contradictory cases against the deployed agent endpoint without overriding its instructions or tools. Both replies must identify the Spec Validator version just created. A failed live check fails the release after creation; it does not roll back the version.

## Read agent traces

In **Run the agents** or **Ask the Approver**, look for JSON lines with the same `trace_id`. Each Foundry session has its own `factory.run` span. Each agent call reports its duration in milliseconds and input/output token counts when available. Missing counts mean unknown, not zero. `OK` means the call returned normally, not that the agent approved the change.

`project_sha` identifies the project revision at session start. Issue runs use the event commit (`GITHUB_SHA`). PR reviews use the reviewed head (`SHA`), not the trusted branch running the review. Missing or malformed revisions appear as `null`; an invalid review revision never falls back to the event commit.

`retry` is zero on the first call for a task. A corrected implementation or a repeated request for a clear decision or plan increments it. Checking the request and checking the code are separate tasks for the Security Guard, not retries. Transport retries inside the SDK are not counted.

`estimated_usd` compares the short and long context prices for the same call, and `model` names the priced model. The Approver uses GPT-6.3 Astra with high reasoning, at most 16,384 output tokens per request and no automatic SDK retries. An incomplete reply stops review. The limit does not guarantee that every PR fits. The Developer uses GPT-6.2 Sol; the four remaining roles use GPT-6 Luna. Before release, run `python factory/deploy_agents.py` without `--apply` to check the proposed changes against Foundry.

These are offline estimates, not Azure charges. [Azure Global Standard retail rates](https://azure.microsoft.com/en-us/pricing/details/azure-openai/) in USD per million ordinary input / cached input / output tokens:

| Model | Short | Long | Checked |
|---|---|---|---|
| Astra | 8 / 0.40 / 40 | 16 / 0.80 / 60 | 2026-12-26 |
| Sol | 2 / 0.10 / 10 | 4 / 0.20 / 15 | 2026-12-23 |
| Luna | 0.10 / 0.01 / 0.50 | 0.20 / 0.02 / 0.75 | 2026-12-23 |

Unknown models, missing or inconsistent usage and cache writes produce `null`, not a zero cost.

For an unpriced call, `cost_reason` gives the first applicable reason: `no_response`, `unknown_model`, `missing_usage`, `missing_cache_read`, `missing_cache_write`, `inconsistent_usage` or `cache_write`. Missing cache counts are not treated as zero. Priced calls omit the reason. The session parent omits both cost fields. Instead, `estimated_usd_by_model` totals the priced calls for each model, and `unpriced_calls` counts the calls left out of those totals. If a configured model is not deployed, the run stops and names it; it never switches to another model.

The OpenTelemetry exporter writes these lines to standard output instead of printing agent replies. It sends nothing to a monitoring service. The trace excludes prompts, responses and exception text. The factory passes test failures and review feedback back to the Developer without printing those details during retries.

## Compare paired evaluations

Run `python factory/scorecard.py < batch.json` in Bash with one [paired evaluation batch](specs/SPEC-006-r2.md). The scorecard is offline: it summarizes supplied results, not agent prompts or code. `fixture` means synthetic input. `measured` is the producer's label, not proof of a live benchmark.

Each task pairs a single agent with the team on the same starting revision and token limit. Delivery counts as completion. Success also requires passing the held-out and regression checks within budget. Each strategy's estimated USD per success includes money spent on unsuccessful attempts. Missing prices or no successes give `null`, not a free run. Invalid batches produce no report and exit nonzero.

The `paired` summary counts the tasks that `both` strategies solved, `single_only`, `team_only` and `neither`, so equal success rates cannot hide different results. The four counts always add up to the task count.

Supply both `short_nusd` and `long_nusd` keys, in billionths of a dollar. Either value may be `null`. One unknown price makes both per-success prices unknown for that strategy only; the attempt still counts toward success and duration.

For the [calculator evaluation](specs/SPEC-007-r1.md), the grader runs two fresh sealed containers against the same proposed source. One runs evaluator-owned clamp cases withheld from generation. The other runs the original regression tests. Neither uses tests supplied by the candidate. Missing test infrastructure stops grading rather than reporting a candidate failure.

`python factory/pilot.py` makes **live, billable calls** using the existing Foundry configuration and a trusted sealed image (`TEST_IMAGE`). It reads the calculator from Git HEAD, ignores uncommitted changes and never saves candidate files. The guarded Developer goes first, then the team. Each gets at most eight agent calls. No new call starts after 50,000 tokens; the last response can exceed that threshold. The JSON result includes the measured pair and its scorecard. One task demonstrates the measurement process, not a statistically reliable comparison.

To measure one pair in GitHub, the repository owner selects **Actions > Paired evaluation > Run workflow**, chooses `main` and starts the run. An eligible dispatch that reaches the pilot can incur charges; the token threshold is not a spending cap. Skipped jobs and reruns make no evaluation calls. The [workflow](.github/workflows/evaluate.yml) checks out the dispatch commit, builds the sealed image and has a 20-minute timeout. It does not publish either solution or deploy anything.

Open **Measure one pair** in the job log. A green job means the measurement worked, even if neither candidate succeeded. Match `batch.tasks[0].revision` to the run commit and compare `scorecard.single.succeeded` with `scorecard.team.succeeded`. A failed or timed-out job is not a zero score.
