# SPEC-046-r1

## Product ask

Let me rebuild the factory app package offline for a specific commit and verify that the exact bytes match before handing them to a release.

## Tests

- Build twice for the same commit after changing the local calculator and adding an untracked source file. Both packages must be identical and contain only committed inputs and the version stamp.
- Build for a different commit with the same file dates. Swapping packages or changing one byte must fail verification.
- Ask for a branch, a short commit, a missing commit or a commit with a linked calculator. Return no package.

## Acceptance criteria

- Accept only a full lowercase 40-digit hexadecimal commit ID available locally. Include the committed product/app.py and files under product/src at the package root as app.py and src/**, plus version.txt containing the commit ID and a newline. Require src/calculator.py. Reject links, non-file entries in place of files and unsafe or conflicting package paths.
- Return reproducible ZIP bytes and their SHA-256 digest. Verification must compare the supplied bytes and digest with a fresh build for the requested commit and return only the verified immutable bytes on success. Never rely on a filename, date or version stamp alone.
- Document and test the offline build and verification. Do not run packaged code, contact external services, change release workflows, deploy or print file contents or private details.
