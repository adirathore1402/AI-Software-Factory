# SPEC-070-r1

## Product ask

When a spec review asks for changes, show the author the shortest safe excerpts that prove each problem beside the section and line numbers. Make the decision they need to settle clear without exposing private text.

## Tests

- The ask requires the starting version. A criterion requires the final version. If the version changes during a run, the comment quotes both requirements and asks which version to show.
- A specification requires one result when a record exists and another when it is absent. These statements do not conflict.
- A required outcome has no pass condition. Quote the requirement and ask what would demonstrate success. Do not invent an opposing rule or a line for the missing condition.
- A cited statement contains personal data. The report identifies the section, line and type of data to remove without revealing any of the statement. A safe statement elsewhere can still be quoted.

## Acceptance criteria

- For each confirmed problem in a spec pull request, the Spec Validator or Approver gives the reason, section and line of each relevant statement, the decision or correction needed, and how to check the revised spec. A category alone is not a finding.
- Beside each safe reference, show a short, exact excerpt of the reviewed statement that demonstrates the problem. Use only as much text as needed. Display it literally, without creating mentions, links or formatting.
- For a conflict, identify one situation in which both requirements apply, show the incompatible answers and ask which to keep. A missing requirement, equivalent wording or different results under different conditions are not a conflict.
- For an unclear outcome or missing pass condition, identify the request that needs clarification and ask for the missing decision or check. Do not invent a result or require examples.
- Withhold the entire excerpt for a sensitive statement or one whose safety is uncertain. Keep its verified section and line, with a safe reason for withholding it. Never repeat private values, private Issue text, diagnostics or arbitrary reviewer prose in a comment or log.
- Check every reference and every proposed excerpt against the reviewed version before publication. A false reference or inaccurate excerpt is a review error, not an approval or rejection. Publish no partial findings and allow no merge on that error.
- Recheck the current text on later revisions. Drop resolved findings and use only current references and excerpts for remaining ones.
- This replaces only the ban on verified safe spec excerpts in SPEC-054. Keep its other reporting rules, independent checks, rejection history and merge requirements. Other review modes do not change.
