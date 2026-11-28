# Architecture Decision Records

These records preserve decisions and context as of their dates. Accepted records are not rewritten as implementation paths move; use [the current architecture](../ARCHITECTURE.md) for package ownership and current limitations. ADR-0003 remains proposed and unimplemented. Its original local-only context does not establish today's AWS deployment state.

Why things are the way they are. Each record states the problem, the decision,
what else was considered, and what it costs — so a decision does not have to be
reconstructed from the code months later.

Add one when a choice has real alternatives and a rationale that is not obvious
from reading the result. Skip it for anything a reader would infer anyway.
Superseded records stay in place and link to their replacement rather than being
edited or deleted.

Use [template.md](template.md) for new entries.

| ADR | Title | Status | Date |
|-----|-------|--------|------|
| [0001](0001-namespace-chat-sessions.md) | Namespace /api/chat sessions rather than relying on authentication | accepted | 2026-07-26 |
| [0002](0002-redact-credentials-in-logging-layer.md) | Redact credentials in the logging layer, not at call sites | accepted | 2026-07-26 |
| [0003](0003-webhook-secret-in-secrets-manager.md) | Webhook secret in Secrets Manager, with no CloudFormation default | proposed | 2026-07-26 |
| [0004](0004-split-conversation-into-package.md) | Split conversation.py into a package with a named-phase pipeline | accepted | 2026-07-26 |
| [0005](0005-import-baseline-into-new-repository.md) | Import the hackathon baseline into a new repository rather than carrying its history | accepted | 2026-08-09 |
| [0006](0006-modular-monolith-layer-boundaries.md) | Modular monolith with enforced layer boundaries | proposed | 2026-11-28 |
| [0007](0007-incremental-facade-migration.md) | Incremental expansion, caller migration, and façade removal | proposed | 2026-11-28 |
| [0008](0008-domain-eligibility-evaluator.md) | Extract eligibility evaluation into the domain | proposed | 2026-11-28 |
| [0009](0009-four-surface-composition-root.md) | One composition root with explicit four-surface lifecycles | proposed | 2026-11-28 |

ADRs 0006–0009 are retrospective drafts added with explicit maintainer permission. They record the implemented migration target but remain **proposed** until reviewed; their creation does not imply retroactive approval of every historical process deviation.
