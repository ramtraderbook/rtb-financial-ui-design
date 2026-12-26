# RTB Financial UI Design

Read in Spanish: [README.es.md](README.es.md)

## What it is

A design skill for AI coding agents that proposes, iterates and implements interfaces for financial dashboards — trading, backtesting, Monte Carlo, walk-forward and order flow. It was built for the RTB projects (RTB-MT5, RTB-Flow and RTB-Flow Public), but it works for any financial UI. It orchestrates existing design tools, preserves financial semantics, and leaves the final evaluation to `rtb-financial-ui-audit` when that skill is available.

## What it never does

- Change calculations, strategies, formulas or results for appearance.
- Hide losses, use misleading scales or relabel confidence, predictive and percentile bands.
- Invent metrics, units or values; missing data is shown as `not available`.
- Execute trades or any real financial operation.
- Present synthetic examples as real results — mockups are labelled `Synthetic example · not live data`.

See [financial integrity](references/financial-integrity.md) for the full list of protected semantics.

## Requirements

| Requirement | Why |
| --- | --- |
| Python 3 | Runs `rtb-design-deps`, the dependency helper |
| Git | Clones the repository and pulls updates |
| A supported agent | Gentle Shell (Pi), Pi, Claude Code or Codex — see [agent compatibility](references/agent-compatibility.md) |
| Gentle Shell for the native canvas | Canvas and comments only exist in Gentle Shell; other agents work with self-contained HTML files |
| `rtb-financial-ui-audit` | Optional; only for the final evaluation |

## Install

`<skill>` below means the absolute path of the cloned `rtb-financial-ui-design` folder inside this repository.

1. Clone the repository:

```sh
git clone https://github.com/ramtraderbook/rtb-financial-ui-design.git
```

2. Create the discovery directories if needed, then link the skill into both. On Windows, run in Command Prompt:

```cmd
mklink /J "%USERPROFILE%\.agents\skills\rtb-financial-ui-design" "<skill>"
mklink /J "%USERPROFILE%\.claude\skills\rtb-financial-ui-design" "<skill>"
```

On Linux or macOS:

```sh
ln -s "<skill>" "$HOME/.agents/skills/rtb-financial-ui-design"
ln -s "<skill>" "$HOME/.claude/skills/rtb-financial-ui-design"
```

3. Optionally add an `rtb-design-deps` launcher to a directory on your PATH, replacing `<python>` with the absolute path to the Python interpreter. POSIX — save as `rtb-design-deps` and make it executable:

```sh
#!/bin/sh
exec "<python>" "<skill>/scripts/rtb_design_deps.py" "$@"
```

Windows — save as `rtb-design-deps.cmd`:

```cmd
@echo off
"<python>" "<skill>\scripts\rtb_design_deps.py" %*
```

Without the launcher, run `"<python>" "<skill>/scripts/rtb_design_deps.py"` directly.

4. Restart your agent or open a new session so it discovers the skill. Update later with `git pull` inside the cloned repository.

## How to invoke

| Agent | Invocation |
| --- | --- |
| Gentle Shell / Pi | `/skill:rtb-financial-ui-design <request>` |
| Claude Code | `/rtb-financial-ui-design <request>` |
| Codex | `$rtb-financial-ui-design <request>` |
| Any agent | Ask naturally: "Use RTB Financial UI Design to redesign the robustness section" |

## Open the agent in the project you want to design

Start the agent — or the Gentle Shell session — in the project whose interface you want to design. Artboards are written under that project's `design/<slug>/` folder, because Gentle Design serves `design/` from the session working directory. Artboards are proposals, not production code; worktrees are for implementation only.

## How it works

1. **Understand and inspect the data.** The skill establishes goal, audience and constraints, inspects the current UI, and discovers the data contract of the target section: fields, units, precision and formatting, verdict and gate thresholds, date ranges. Missing data is recorded in the brief, never invented.
2. **Propose.** For substantial redesigns or exploration you get the three strongest structurally distinct proposals at once. Small changes take the fast path: inspect, targeted change, proportional checks — no three variants and no full research.
3. **Review.** In Gentle Shell the artboards open in the native canvas and your comments are applied to the specific artboard they target. Other agents receive self-contained HTML files under `design/<slug>/` with the same `design.json` and `comments.json` contracts. No replacement canvas is shipped.
4. **Implement the chosen proposal.** After you select and authorize it, the chosen proposal is implemented in the project's real stack — through native handoff in Gentle Shell, or through the documented file contract elsewhere.
5. **Optional audit.** `rtb-financial-ui-audit` runs the final evaluation, scoring and verification when it is installed. Without it, the final audit is reported as not performed and design remains usable on its own.

See [workflows](references/workflows.md), [Gentle integration](references/gentle-design-integration.md) and [audit integration](references/audit-integration.md) for the complete contracts.

## Example requests

| Intent | English | Spanish |
| --- | --- | --- |
| Design new | "Design a dashboard for the walk-forward results" | «Diseña un panel para los resultados de walk-forward» |
| Redesign | "Redesign this table so it looks more professional" | «Rediseña esta tabla para que sea más profesional» |
| Explore | "Research other ways to present these statistical results" | «Investiga otras formas de presentar estos resultados estadísticos» |
| Compare | "Give me three design alternatives for the robustness section" | «Dame tres alternativas de diseño para la sección de robustez» |
| Iterate on a proposal | "Change proposal B according to my comments" | «Modifica la propuesta B según mis comentarios» |
| Implement and audit | "Implement the design I selected and then run the audit" | «Implementa el diseño que seleccioné y luego realiza la auditoría» |
| Design system | "Inspect the visual system and tell me what is missing" | «Inspecciona el sistema visual y dime qué falta» |
| Maintenance | "Check and update all our design tools" | «Comprueba y actualiza todas nuestras herramientas de diseño» |

## Tips for good requests

- Name the screen or section: "the Monte Carlo robustness table", not "the dashboard".
- Say who it is for: you, a prop firm reviewer, a public visitor.
- Describe what is wrong today: too dense, unreadable at a glance, no comparison between strategies.
- Name constraints you already have: current stack, approved palette, live update rate.

## Maintenance

| Command | What it does |
| --- | --- |
| `rtb-design-deps status` | Inventory of installed design dependencies (`--json` for scripts and read-only work) |
| `rtb-design-deps check` | Update availability (`--json --max-age 360` for cached checks, `--offline` without network) |
| `rtb-design-deps doctor` | Diagnoses the local installation |
| `rtb-design-deps update` | Selectively updates the RTB design ecosystem |
| `rtb-design-deps rollback` | Restores a previous version when supported; restores immediately, and `--dry-run` previews without changing anything |

`rtb-design-deps` manages only this skill's three dependencies: `financial-ui-patterns`, `financial-ui-styles` and `dashboard-design`. Shared dependencies belong to `rtb-financial-ui-audit` and its `rtb-ui-update`; Gentle Shell tools are managed by Gentle Shell and are report-only here. Never run a blanket skills update across the machine. See [maintenance](references/maintenance.md) and the [external catalog](references/external-tools.md).

## Limitations

Verified live on Windows with Gentle Shell: canvas opening, comment receipt and resolution, a comment-driven edit of one artboard, the implementation handoff from `in_progress` to `implemented`, and real `update`, `rollback` and reinstall of a managed dependency — the pre-install diff was reviewed, the approved update installed it, rollback restored the previous local snapshot and reported outdated, and re-running the approved update reinstalled it with `check` reporting up to date and no missing files.

Not verified: runtime on Linux and macOS.

There is no automatic installer for the skill itself; installation is the clone plus the two links above. Optional tools require authorization, and private financial data is never sent to external services without approval.

## License

MIT — see [LICENSE](LICENSE).
