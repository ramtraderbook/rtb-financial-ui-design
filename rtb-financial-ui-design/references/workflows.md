# Proportional workflow
1. Understand goal, audience, UI, data and constraints.
2. Preflight relevant tools and permissions: use `rtb-design-deps check --json --max-age 360` for cached update availability (`--offline` without network). For read-only tasks use `rtb-design-deps status --json` for inventory instead; check can write cache, so report update availability as unknown.
3. Research selected specialists and gaps.
4. Orchestrate guidance and brief.
5. Present distinct proposals through native design when appropriate.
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
| «Rediseña esta tabla para que sea más profesional» | redesign | financial-ui-patterns, gentle-ui-design |
| «Investiga otras formas de presentar estos resultados estadísticos» | explore | visualization, discover |
| «Abre las propuestas en Gentle Design» | iterate | gentle_design open |
| «Modifica la propuesta B según mis comentarios» | iterate | gentle_design_comments, gentle-design |
| «Implementa el diseño que seleccioné y luego realiza la auditoría» | implement | gentle_design implement/handoff, rtb-financial-ui-audit |
| «Comprueba y actualiza todas nuestras herramientas de diseño» | maintenance | rtb-design-deps status, update |

Selections are contextual, not mandatory bundles.
