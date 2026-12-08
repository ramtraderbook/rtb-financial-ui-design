# RTB Financial UI Design
An orchestrator for financial UI research, visual proposals, iteration and implementation. It preserves financial semantics and delegates final evaluation to `rtb-financial-ui-audit` when available.

## Install and compatibility
From the repository root, run `python rtb-financial-ui-design/scripts/install_skill.py` (or `python3` where needed). The bootstrap creates discovery junctions on Windows or symlinks on POSIX and command shims in `~/bin`; add that directory to your PATH. The shims use the absolute interpreter that ran the installer; rerun the installer if that interpreter changes. An install record tracks owned shims and links, and exact previous-release shims using the current interpreter migrate automatically. Use `--bin-dir` to choose another shim directory, `--dry-run` to preview, or `--uninstall` to remove owned links and shims. It refuses foreign destinations and redirected discovery ancestors. Update the skill with `git pull` once a remote is configured (none yet). See [compatibility](references/agent-compatibility.md) for verified discovery.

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

Use `rtb-design-deps check --json --max-age 360` for cached update availability (`--offline` without network), `rtb-design-deps status --json` for inventory, or `rtb-design-deps doctor`; `rtb-design-deps update` selectively updates the RTB ecosystem, not every installed skill. See [maintenance](references/maintenance.md) and [catalog](references/external-tools.md).

## Limitations
Live Gentle Design canvas flow, Linux, and the POSIX flock and process-group branches remain unverified. Real `update` and `rollback` have only been exercised in tests and isolated homes, not on this machine. Optional tools require authorization. Audit is independent and may be absent; then final audit is reported as unavailable. Never send private financial data to external services without approval.
