# Proportional workflow
1. Understand goal, audience, UI and constraints. Before proposals, discover the target section's actual data contract (fields, units, precision/formatting, verdict/gate criteria and thresholds, date ranges) and record gaps in the brief. Never invent missing values; label them as proposals or `not available`.
2. Preflight relevant tools and permissions: use `rtb-design-deps check --json --max-age 360` for cached update availability (`--offline` without network). For read-only tasks use `rtb-design-deps status --json` for inventory instead; check can write cache, so report update availability as unknown.
3. Research selected specialists and gaps.
4. Orchestrate guidance and brief.
5. Before presenting, self-critique each direction against the brief: distinct from each other and the current UI (not just reordered), financially sound and supported by available data. Regenerate failures before showing anything; never present rejected directions or a first round while planning a better second round. Present the strongest three together unless another number was requested. Write artboards under `<session cwd>/design/<slug>/`, not an implementation worktree; they are not production code. When `gentle_design` is available, open the slug after writing or changing artboards and share the returned canvas URL, never an ad-hoc server or file link instead. Use browser/server fallback only without the native tool.
6. Iterate only targeted artboards and preserve alternatives.
7. Record selection; obtain approval before major implementation.
8. Implement through native handoff when available, otherwise follow the documented nonnative fallback and existing architecture.
9. Verify visually and functionally, including accessibility and performance when relevant.
10. Delegate pertinent final audit, fix within authorization and report remaining issues.

Skip unnecessary stages for small tasks. Do not ask which external tool or command to use when professional inspection resolves it.

| User request | Mode | Relevant tools |
| --- | --- | --- |
| «Utiliza RTB Financial UI Design para mejorar la interfaz de Monte Carlo» | redesign | financial-ui-patterns, visualization, gentle-design |
| «Dame tres alternativas de diseño para la sección de robustez» | variants | gentle-design, statistical visualization |
| «Proponeme diseños para la sección X» | redesign/variants | data-contract discovery, gentle_design open |
| «Rediseña esta tabla para que sea más profesional» | redesign | financial-ui-patterns, gentle-ui-design |
| «Investiga otras formas de presentar estos resultados estadísticos» | explore | visualization, discover |
| «Abre las propuestas en Gentle Design» | iterate | gentle_design open |
| «Modifica la propuesta B según mis comentarios» | iterate | gentle_design_comments, gentle-design |
| «Implementa el diseño que seleccioné y luego realiza la auditoría» | implement | gentle_design implement/handoff, rtb-financial-ui-audit |
| «Comprueba y actualiza todas nuestras herramientas de diseño» | maintenance | rtb-design-deps status, update |

Selections are contextual, not mandatory bundles.
