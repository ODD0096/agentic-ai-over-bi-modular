# Security

Master outline §10 (agent sandboxes) and §14 (security, ISO alignment, AI governance).

What exists today:
- Tenancy by database per organisation; identity forwarded and checked by the API (`auto_ontology/server/identity.py`).
- One governed capability gateway for agent tools; text-to-SQL only in chat (ADR-14, `server/text_sql_policy.py`).
- Agents read and propose; approvals stay with named people (`server/work/`, four-eyes on decision-critical prompts).
- Per-area security tests (`*_security.py`), the generic notice in [`../../SECURITY.md`](../../SECURITY.md).
- The AutoML worker runs isolated: internal network without egress, read-only, unprivileged (ADR-0002).

Not yet here (see the traceability matrix): a threat model, the ISO/IEC control matrix, the agent sandbox runtime and
its threat tests, an AI provider admin with sealed secrets.
