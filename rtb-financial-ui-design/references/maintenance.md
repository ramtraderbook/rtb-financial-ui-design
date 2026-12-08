# Maintenance
Use `rtb-design-deps status --json --max-age 360` for cached preflight; `doctor` diagnoses, `check` checks updates, `discover <query>` searches, `install` installs authorized missing base dependencies, `update` updates managed dependencies, and `rollback [id] [--to TS]` restores when supported. Available flags include `--json`, `--offline`, `--max-age MIN`, `--dry-run` and `--project DIR`; `install --include ID` explicitly selects an authorization-required optional dependency. Use `update [ID ...] --force` only to authorize replacing locally modified copies; `rollback ID --to TIMESTAMP` selects a backup. Check command help for supported combinations.

«Actualiza todas las herramientas de diseño de RTB» maps to `rtb-design-deps update`: update design-owned dependencies and delegate shared ones to `rtb-ui-update`. Never run a blanket `skills update` across the machine. Gentle-managed dependencies are report-only; use their owner's mechanism with authorization. Design owns financial-ui-patterns, financial-ui-styles and dashboard-design; shared dependencies belong to audit. If audit is absent, report the gap and continue with available resources.

A global `npx skills update` will not update design-owned dependencies installed from temporary local checkouts. Use `rtb-design-deps update` instead.

For an unreviewed revision, update writes the complete skill-folder diff to the reported review path and prints the diffstat and executable/hook warnings. Read the entire diff and review the exact revision before running `rtb-design-deps update ID --approve FULL_SHA`. Approval requires the matching saved diff; it does not replace review.

## Known residual risks

- Foreign concurrent writers (such as the skills CLI or `rtb-ui-update`) can change the skills lock between the final check and atomic replacement, or create an identical canonical directory after the failed-install cleanup ownership snapshot. Coordinate external writers. Lock recovery retries once on a detected change; an unreadable lock is left unchanged with a manual-repair warning.
- On Windows, a local process able to swap links inside the user's skill directories between the last check and a filesystem operation can still exploit a time-of-check-to-time-of-use (TOCTOU) window. Discovery roots, installed links and nested links are re-checked before mutations, and links found at copy time are refused; these checks do not fully prevent the race.
- Executable-bit verification is untested on Windows: `chmod` cannot set the executable bit there.

Review provenance, local modifications, hooks and permissions; respect locks, backups, verification and rollback. Never overwrite local changes or use administrative privileges without authorization. Offline use cached functional installations. State lives under `~/.rtb-financial-ui-design`, configurable with `RTB_UI_DESIGN_HOME`; manifest is `config/dependencies.json`. Python entry is `scripts/rtb_design_deps.py`; optional wrappers are `scripts/rtb-design-deps.cmd` and `.sh`. Availability and live installation are pending T5.
