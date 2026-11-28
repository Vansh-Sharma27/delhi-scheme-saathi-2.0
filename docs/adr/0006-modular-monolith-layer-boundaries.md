# ADR-0006: Modular monolith with enforced layer boundaries

**Date**: 2026-11-28
**Status**: proposed
**Deciders**: Project maintainer (acceptance pending)

## Context

This is a retrospective record of the v3 migration target, implemented through Phases 1–6, not a new architecture proposal or a backdated approval. The imported chatbot mixed HTTP wiring, SQL, provider clients, and conversation policy. We need replaceable adapters without changing its observable behavior or introducing distributed-service overhead.

## Decision

Keep one deployable application rooted at `src/dss/`. Interfaces call application services, application services use domain values and ports, and infrastructure implements the ports. Bootstrap alone constructs the concrete graph; four import-linter contracts enforce project-layer direction and the conversation dependency order. Domain retains the baseline Pydantic value models but does not import application services, adapters, or interface wiring.

## Alternatives Considered

### Alternative 1: Separate microservices
- **Pros**: Independent deployment and scaling.
- **Cons**: Network contracts, distributed state, and operational overhead.
- **Why not**: There is no demonstrated deployment or ownership need sufficient to justify behavior changes during this migration.

### Alternative 2: Rename packages without enforcing dependencies
- **Pros**: Small initial change.
- **Cons**: New names conceal the same coupling.
- **Why not**: Package existence alone does not meet the migration's success definition; CI must reject forbidden imports, including indirect ones.

## Consequences

### Positive
- Ports make external services replaceable and testable with injected fakes.
- One codebase serves the container, Lambda API, worker, and scripts.

### Negative
- Bootstrap owns explicit wiring, and callers must respect package boundaries.
- Domain models are not framework-free; their existing Pydantic behavior is intentionally preserved.

### Risks
- Shared helpers can become an escape hatch. Import contracts, the frozen corpus, and focused equivalence tests remain mandatory. See [PR #8](https://github.com/Vansh-Sharma27/delhi-scheme-saathi-2.0/pull/8) for verification and historical process deviations.
