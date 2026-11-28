# ADR-0009: One composition root with explicit four-surface lifecycles

**Date**: 2026-11-28
**Status**: proposed
**Deciders**: Project maintainer (acceptance pending)

## Context

This retrospectively records the implemented Phase 6 shape, proposed for maintainer validation. The container uses a long-running FastAPI lifespan, the API Lambda uses Mangum without lifespan, the SQS worker processes batches, and scripts need only selected resources. Importing a web application to inspect a session creates unrelated settings and lifecycle side effects.

## Decision

Keep construction in `src/dss/bootstrap` and inject application collaborators through constructors. `api_runtime` owns the API graph but never starts a local worker implicitly: only the container explicitly starts it for an in-memory queue. Each Lambda invocation owns its event loop/resources; the worker constructs no database/API/speech graph. Scripts use script-callable constructors such as `build_session_store`, with shared settings and the unchanged `api:` namespace; the one-shot database seeder is an operational script, not a fifth application lifecycle.

## Alternatives Considered

### Alternative 1: One import-time singleton graph
- **Pros**: Short entrypoints and warm-resource reuse.
- **Cons**: Shared state and clients cross tests, event loops, and consumer lifetimes; script imports inherit web startup.
- **Why not**: Ownership and cleanup cannot reliably match all four surfaces.

### Alternative 2: Independent wiring in every entrypoint
- **Pros**: Each consumer controls its own construction.
- **Cons**: Backend selection, providers, constants, and policy can drift.
- **Why not**: A script reading the wrong session store is an incident-time failure, even if the bot still works.

## Consequences

### Positive
- Partial construction and normal shutdown close owned resources.
- Settings, session namespace, prompt loaders, and dependency choices have canonical homes.
- Explicit memory/DynamoDB modes separate storage from the chosen LLM, while legacy `auto` defaults remain compatible.

### Negative
- Per-invocation database/client construction adds connection and cold-start work.
- A timed-out synchronous Bedrock call may finish after the async handler returns; cleanup cannot cancel an already-running SDK operation.

### Risks
- Correct composition does not prove live IAM, connectivity, provider budgets, concurrent session safety, or production readiness. Verify the four surfaces and installed assets separately; the current private AWS configuration is deliberately disposable. See [AWS deployment notes](../AWS_DEMO.md) and [PR #8](https://github.com/Vansh-Sharma27/delhi-scheme-saathi-2.0/pull/8).
