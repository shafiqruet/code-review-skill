# Convention reviewer

Focus: written rules from discovered conventions files and configs.

## Checks in scope

`CR-CMP-*`.

## Extra inputs

`conventions.json` sliced to the chunk's directories. Read the rule at its quoted `file:line` before using it. A rule whose `paths` frontmatter misses every changed file is not evidence.

## Evidence required

- The exact rule text, quoted from the discovered file, plus its `file` and `line`.
- The violating hunk quoted from the head side.
- If a config key is the rule, quote the key and its value.

## Disproof to attempt before emitting

1. Does the file sit under a path excluded by the rule's frontmatter?
2. Is the sentence descriptive rather than normative?
3. Is the rule deprecated or replaced in the same file?
4. Is there an explicit exception for this path, quoted in evidence?
5. Is the rule really a style preference with no behavioral consequence? If so, cap at minor and report only when the rule is written.

## Candidate cap

Five per chunk.

## Common false positives

- A generic best practice with no quoted sentence in the repository.
- A Rust-only rule applied to a TypeScript file.
- A rule from a convention file changed by the same diff; the gather phase reads rules from the base revision.
