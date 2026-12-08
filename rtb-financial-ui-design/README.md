# RTB Financial UI Design
An orchestrator for financial UI research, visual proposals, iteration and implementation. It preserves financial semantics and delegates final evaluation to `rtb-financial-ui-audit` when available.

## Install and compatibility
Use one directory junction per discovery root on Windows (symlinks on Linux), each pointing to `<repo>/rtb-financial-ui-design`: `~/.agents/skills/rtb-financial-ui-design` for Gentle Shell, Pi and Codex, and `~/.claude/skills/rtb-financial-ui-design` for Claude Code. The `~/bin/rtb-design-deps` bash shim and `~/bin/rtb-design-deps.cmd` call the corresponding scripts in `<repo>/rtb-financial-ui-design/scripts/`. Update the skill itself with `git pull` in `<repo>`. See [compatibility](references/agent-compatibility.md) for verified discovery.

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
Design-owned dependencies are managed by `rtb-design-deps`, shared ones delegated to audit's `rtb-ui-update`, and Gentle-managed tools are report-only. On Windows Server 2022, `rtb-design-deps install` installed `financial-ui-patterns` and `financial-ui-styles` (rgourley/financial-ui-suite @ `f060c1a`) and `dashboard-design` (abdiraimov-otabek/dashboard-design-skill @ `2bbb2b5`) from pinned staged checkouts. Each has a real copy in `~/.agents/skills` and a junction in `~/.claude/skills`; status reported zero missing dependencies.

Run `rtb-design-deps status --json --max-age 360` or `rtb-design-deps doctor`; `rtb-design-deps update` selectively updates the RTB ecosystem, not every installed skill. See [maintenance](references/maintenance.md) and [catalog](references/external-tools.md).

## Limitations
Live Gentle Design canvas flow (T6), Linux, and the POSIX flock and process-group branches remain unverified. Optional tools require authorization. Audit is independent and may be absent; then final audit is reported as unavailable. Never send private financial data to external services without approval.
