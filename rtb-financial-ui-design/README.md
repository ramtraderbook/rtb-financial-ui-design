# RTB Financial UI Design
An orchestrator for financial UI research, visual proposals, iteration and implementation. It preserves financial semantics and delegates final evaluation to `rtb-financial-ui-audit` when available.

## Install and compatibility
Create the discovery directories if needed, then link both `~/.agents/skills/rtb-financial-ui-design` and `~/.claude/skills/rtb-financial-ui-design` to the checked-out `rtb-financial-ui-design` skill directory. Replace `<skill>` with its absolute path. On Windows, run in Command Prompt:

```cmd
mklink /J "%USERPROFILE%\.agents\skills\rtb-financial-ui-design" "<skill>"
mklink /J "%USERPROFILE%\.claude\skills\rtb-financial-ui-design" "<skill>"
```

On Linux or macOS:

```sh
ln -s "<skill>" "$HOME/.agents/skills/rtb-financial-ui-design"
ln -s "<skill>" "$HOME/.claude/skills/rtb-financial-ui-design"
```

Optionally, create a launcher in a directory on your PATH, replacing `<python>` with the absolute path to the Python interpreter and `<skill>` with the absolute skill directory. For POSIX, save this as `rtb-design-deps` and make it executable:

```sh
#!/bin/sh
exec "<python>" "<skill>/scripts/rtb_design_deps.py" "$@"
```

On Windows, save this as `rtb-design-deps.cmd`:

```cmd
@echo off
"<python>" "<skill>\scripts\rtb_design_deps.py" %*
```

Alternatively, run the CLI directly with `python <skill>/scripts/rtb_design_deps.py`. Update the skill with `git pull` once a remote is configured (none yet). See [compatibility](references/agent-compatibility.md) for verified discovery.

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
