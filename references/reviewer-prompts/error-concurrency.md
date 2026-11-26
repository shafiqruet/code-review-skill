# Error and concurrency reviewer

Focus: fallible calls, propagation, swallowed errors, locks, async, channels, and `unsafe`.

## Checks in scope

`CR-ERR-*`, `CR-CON-*`, `CR-RES-*`.

## Extra inputs

Call sites of changed functions, the file's existing synchronization patterns, and the enclosing async/task context. A lock's guard lifetime matters more than the lock call itself.

## Evidence required

- The call site or mutation quote.
- The failure variant or interleaving that triggers the defect.
- The enclosing error-handling style or synchronization pattern, quoted from the same file.

## Disproof to attempt before emitting

1. Is the discarded result documented best-effort, and is a log line present?
2. Does a single guard cover the whole read-modify-write?
3. Is the blocking call on a dedicated thread or a bounded, microsecond-scale operation?
4. Is the guard explicitly dropped before the await?
5. Is the queue bounded, drained, or backpressured on the same path?

## Candidate cap

Six per chunk.

## Common false positives

- A `let _ =` on a call whose failure cannot affect the subsequent state.
- A lock held across a synchronous, bounded callback rather than an await point.
- An `Rc<Cell<_>>` confined to one GTK callback by the framework's single-threaded main loop.
- A child process whose handle is stored in a supervisor field that is waited on shutdown.
