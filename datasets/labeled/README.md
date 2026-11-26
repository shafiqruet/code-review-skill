# Labeled findings

This directory receives redacted, labeled findings from the §12 evaluation harness. The format is documented in `datasets/README.md`. No data ships in v0.1.

A labeled record must include `finding_id`, `check_id`, `diff_ref`, `label` (`accept|reject|abstain`), `labeler`, `adjudicated`, and optional `notes`. Records without an adjudication are provisional.
