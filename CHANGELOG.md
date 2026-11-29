# Changelog

## v0.1.0

### Stage 4 · Review and release

- Require positive form elicitation for MCP playlist creation. Decline, cancellation and
  unavailable confirmation return `CONFIRMATION_REQUIRED` without consuming the token.
- Close and wait for the local-check server before cleaning up its temporary fixture database.
- Add a fixture stdio rehearsal covering FR-1 through FR-5, the seed-to-playlist workflow,
  the consent decision, private output, replay rejection and resource discovery.
- Add the live review script and preflight, user quick start, final API and architecture
  documentation, and release and traceability records.

### Stages 1–3 · Requirements, design and implementation

- Establish SRS v1.5.0, the PARA vault, Agent Skills and the peer-reviewed CI workflow.
- Define the provider contract, quota and caching design, OAuth and playlist confirmation.
- Implement the fixture and live providers and eight MCP tools for discovery, recommendations,
  engagement and private playlist creation. Add metadata and quota resources.
- Add offline tests, separate scheduled read-only live smoke tests, and `local-check` over stdio.
