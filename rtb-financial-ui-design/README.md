# RTB Financial UI Design
An orchestrator for financial UI research, visual proposals, iteration and implementation. It preserves financial semantics and delegates final evaluation to `rtb-financial-ui-audit` when available.

## Install and compatibility
Install or link this skill directory into the active agent's recognized skills directory. Gentle Shell, Pi and Codex use `~/.agents/skills`; Claude Code uses `~/.claude/skills`. Live discovery and installation are pending T5; see [compatibility](references/agent-compatibility.md). Python maintenance supports Windows and Linux.

## Use
Ask naturally:
- «Utiliza RTB Financial UI Design para mejorar la interfaz de Monte Carlo».
- «Dame tres alternativas de diseño para la sección de robustez».
- «Rediseña esta tabla para que sea más profesional».
- «Investiga otras formas de presentar estos resultados estadísticos».
- «Abre las propuestas en Gentle Design».
- «Modifica la propuesta B según mis comentarios».
- «Implementa el diseño que seleccioné y luego realiza la auditoría».
- «Comprueba y actualiza todas nuestras herramientas de diseño».

Gentle Shell uses native gentle-design canvas, comments and implementation handoff; other agents use existing browser tools or file paths with the same artboard contracts. No replacement canvas is provided.

## Dependencies and maintenance
Design-owned dependencies are managed by `rtb-design-deps`, shared ones delegated to audit's `rtb-ui-update`, and Gentle-managed tools are report-only. Run `rtb-design-deps status --json --max-age 360` or `rtb-design-deps doctor`; `rtb-design-deps update` selectively updates the RTB ecosystem, not every installed skill. See [maintenance](references/maintenance.md) and [catalog](references/external-tools.md).

## Limitations
Installation, agent discovery and live canvas flow require T5/T6 verification. Optional tools require authorization. Audit is independent and may be absent; then final audit is reported as unavailable. Never send private financial data to external services without approval.
