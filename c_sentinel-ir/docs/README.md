# docs/

Project documentation: architecture, API, patterns, the event schema, and the reports.

| Path | Purpose |
|------|---------|
| `soc-events.md` | **The event schema contract.** Fixed at build step 3; every service obeys it; Phase 2 depends on it |
| `api.md` | The endpoint catalogue: base URL, every route, method, request body, response body, auth requirement, status codes |
| `architecture.md` | The architecture in prose, with the diagram and the decisions behind it |
| `console.md` | The operator console: how to run it, its architecture, the screen-to-feature map, the design decisions, how it was built and verified, and its limits |
| `patterns.md` | The two claimed patterns: what each is, how it is implemented here, where the code lives, and how to see it working |
| `specs/` | The original course specification PDFs, kept in-repo so the source of truth travels with the project |
| `detection-rules.md` | The detection rules: what each one reads, when it fires, what it recommends |
| `rag-demonstration.md` | Real question types and both refusals, each with its evidence and answer |
| `coursework/` | The reports the project was first assessed on, kept as a record |
| `diagrams/` | Diagram sources and exports |
| `evidence/` | Screenshots and captures taken *during* the build, for the report and the video |

`diagrams/` and `evidence/` hold artefacts rather than specifications and are documented by this
README rather than each carrying their own.

## The rule for this folder

Documentation is written at the step that produces it, not at the end. `docs/api.md` gains a section
when an endpoint is built, not in step 13. Step 13 assembles and polishes; it does not discover.
