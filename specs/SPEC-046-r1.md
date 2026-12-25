# SPEC-046-r1

## Product ask

Let me rebuild the factory app package offline for a specific commit and verify that the exact bytes match before handing them to a release.

## Tests

- Build twice for the same commit after changing the local calculator and adding an untracked source file. Both packages must be identical and contain only committed inputs and the version stamp.
- Build for a different commit with the same file dates. Swapping packages or changing one byte must fail verification.
- Ask for a branch, a short commit, a missing commit or a commit with a linked calculator. Return no package.

## Acceptance criteria

- Build only for an available local commit identified by its full 40-character lowercase hexadecimal ID. Include exactly the committed product/app.py as app.py, all regular files under product/src as src/** and version.txt containing the ID and a newline. Ignore working files and untracked files. Fail explicitly with no package for a branch, short ID, missing object, missing app.py or src/calculator.py, link, non-file input, unsafe path or conflicting name.
- Return byte-identical ZIPs and the same SHA-256 digest on repeated builds for the same commit, regardless of checkout edits or file dates. Verify the supplied bytes and digest against a fresh build for the requested commit. Return only the verified immutable bytes on an exact match. On any mismatch or build error, report failure and return no bytes for handoff. This includes a one-byte edit, a wrong digest and a package from a different commit even when its dates match.
- Document and test the offline build and verification. Do not run packaged code, contact external services, change release workflows, deploy or print file contents or private details.
