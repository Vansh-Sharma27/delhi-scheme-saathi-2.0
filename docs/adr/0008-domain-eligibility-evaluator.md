# ADR-0008: Extract eligibility evaluation into the domain

**Date**: 2026-11-28
**Status**: proposed
**Deciders**: Project maintainer (acceptance pending)

## Context

This retrospectively records the Phase 4 boundary choice specified in migration v3; it does not approve new eligibility rules. The original repository mixed SQL retrieval with Python eligibility checks and returned evaluated matches. Changing candidate selection or evaluation order could silently alter recommendations.

## Decision

Repositories return raw `SchemeCandidate` values. `SchemeMatcher` retrieves candidates, invokes the pure domain evaluator, filters topic mismatches, removes candidates with failing evaluated fields, ranks, and truncates in that order. Presenters format domain-supplied facts. Preserve SQL prefilters, fetch limits, ranking, thresholds, and the original evaluator's coverage; adding mandatory criteria is separate behavior work.

## Alternatives Considered

### Alternative 1: Keep evaluated matches in the repository port
- **Pros**: Fewer caller changes.
- **Cons**: Adapters still own business policy, making alternate retrieval implementations inconsistent.
- **Why not**: It preserves the boundary conflict instead of resolving it.

### Alternative 2: Retrieve everything and redesign eligibility at once
- **Pros**: A cleaner single evaluation stage and potentially broader rules.
- **Cons**: Changes candidate limits, performance, and user-visible recommendations.
- **Why not**: The migration must first reproduce the original behavior, including its omissions.

## Consequences

### Positive
- Generated profiles/schemes can compare the evaluator with an independent frozen original.
- Retrieval, matching policy, and fact formatting have separate owners.

### Negative
- Some age/income filtering remains in SQL to preserve candidate selection.
- Known unimplemented criteria remain unimplemented; recommendations are not official eligibility determinations.

### Risks
- Missing admission, residency, and other requirements can still produce unsafe advice. Those remain release/content blockers, not an invitation to change the frozen evaluator or corpus inside a structural move. [PR #8](https://github.com/Vansh-Sharma27/delhi-scheme-saathi-2.0/pull/8) separates migration verification from release readiness.
