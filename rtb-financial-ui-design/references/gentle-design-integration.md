# Native design integration
This skill owns understanding, research, specialist selection, financial integrity, dependency management and audit coordination. Build a brief, then follow `gentle-design`, which owns artboards, manifests, canvas, comments, iterations and implementation handoff. `gentle-ui-design` owns UX guidance. Neither native skill calls this skill; do not recurse.

Brief: goal; audience and primary job; existing UI/system; content and data provenance; financial invariants and constraints; accessibility; requested number of directions; success criteria. For each alternative state concept, objective, advantages, tradeoffs and applicability. Significant redesigns normally use three meaningfully different structures, not color-only variations.

Before a new brief use `gentle_design` action `list`. If system is absent but sources exist, follow native sync; if no sources exist skip automatic sync. If sources are stale, name them and offer sync; obtain approval before resync and do not silently use stale tokens. Reuse approved `design/system.md` and `design/system.html`; never change production tokens for experimental artboards. Propose a starter if no sources exist, not invented project tokens.

Gentle Shell's primary session drives the canvas; subagents may research only. Call `gentle_design` actions `list`, `open`, `stop`, `implement` or `handoff`; implement uses target `<slug>/<artboard>`, handoff uses status `in_progress` or `implemented` and loopback previewUrl when running. Slash commands are optional shortcuts. If not declared, invoke from codemode as `tools.gentle_design({...})` and `tools.gentle_design_comments({...})`.

Use native `design/<slug>/NN-name.html` self-contained artboards, `design.json` and `comments.json`; follow gentle-design for manifest fields, system sync and ODD linkage. Open or refresh after changes. Without native tools, use those same file contracts and an existing Playwright/Chrome DevTools browser or file path; never build a canvas replica.

## Comment loop
List via `gentle_design_comments` (slug and optional file), identify target and selector/excerpt, inspect attached screenshot, understand feedback, consult specialists only if useful, edit only that artboard, verify, then resolve applied IDs. Preserve other artboards and comments. Without the tool, read open entries and set only applied entries to resolved with ISO `resolvedAt`; preserve order and fields. Explain unapplied comments. Avoid full preflight or research for each small edit.

## Implementation
After selection use native implement and its handoff instructions, report in_progress then implemented. Respect pending comments, approved system, components, frontend stack and applicable ODD; translate the artboard into architecture, not wholesale HTML copying. Check visual and functional correspondence.
