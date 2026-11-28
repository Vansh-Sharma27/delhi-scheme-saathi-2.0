# ADR-0007: Incremental expansion, caller migration, and façade removal

**Date**: 2026-11-28
**Status**: proposed
**Deciders**: Project maintainer (acceptance pending)

## Context

This retrospectively records the strategy specified in migration v3 and used during Phases 1–6; acceptance of this record is pending. Tests and operational scripts originally imported and monkeypatched concrete legacy paths. A single large relocation would make structural mistakes difficult to distinguish from behavioral drift.

## Decision

Use Strangler Fig and Branch by Abstraction: introduce ports, redirect callers, then relocate implementations behind temporary re-export façades. Migrate callers in reviewable green slices before contracting the old surface. Phase 6 removes façades and test-only override dispatch only after their callers use canonical constructors and injected fakes; it does not retain permanent dual APIs.

## Alternatives Considered

### Alternative 1: Big-bang directory move and rewrite
- **Pros**: Fewer transitional files.
- **Cons**: Large simultaneous import, lifecycle, and behavior changes.
- **Why not**: A failed transcript or incident tool would not identify which change caused the regression.

### Alternative 2: Keep the legacy API indefinitely
- **Pros**: Old imports remain valid.
- **Cons**: Multiple construction paths, global state, and unclear ownership persist.
- **Why not**: Compatibility is a migration mechanism, not the intended final architecture.

## Consequences

### Positive
- Signed logical commits and frozen golden fixtures support review and bisection.
- Consumers migrate before their old entrypoints disappear.

### Negative
- Temporary compatibility code and repeated verification add migration work.
- After contraction, external tools must use canonical paths; old imports intentionally stop working.

### Risks
- Ignored scripts can escape caller audits. Any recovered copy of missing local-only tooling needs auditing before reuse. [PR #8](https://github.com/Vansh-Sharma27/delhi-scheme-saathi-2.0/pull/8) records the consumer audit and historical merge/tag deviations; they are not repaired by rewriting history.
