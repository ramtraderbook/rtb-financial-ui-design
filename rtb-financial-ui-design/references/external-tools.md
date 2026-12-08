# External catalog
Upstreams are references, not necessarily the installed distribution source, and are not copied knowledge. For example, impeccable-design-polish and web-design-guidelines are installed from `nexu-io/open-design`. Check `rtb-design-deps status --json` for the actual source and verify identity, availability and security before use.

| Tool | Upstream | Owner | Priority | Contribution and caution |
| --- | --- | --- | --- | --- |
| gentle-design | https://github.com/Gentleman-Programming/gentle-shell/tree/main/skills/design | Gentle | Native | Canvas and handoff; do not reinstall |
| gentle-ui-design | https://github.com/Gentleman-Programming/gentle-shell/tree/main/skills/gentle-ui-design | Gentle | Native | UX quality; reuse |
| ui-ux-pro-max | https://github.com/nextlevelbuilder/ui-ux-pro-max-skill | Audit | Shared | Alternatives, not mandated aesthetics |
| financial-ui-patterns / financial-ui-styles | https://github.com/rgourley/financial-ui-suite | Design | Base | Financial patterns and style alternatives; review small-community provenance |
| dashboard-design | https://github.com/abdiraimov-otabek/dashboard-design-skill | Design | Base | Dashboard hierarchy; allow justified exceptions |
| impeccable-design-polish | https://github.com/pbakaus/impeccable | Audit | Shared | Refinement; reuse existing installation |
| web-design-guidelines | https://github.com/vercel-labs/agent-skills | Audit | Shared | Web quality and accessibility |
| minimalist-ui, design-review, design-taste-frontend, visualization | Resolve upstream via audit registry | Audit | Shared | Specialized review, style and visualization; avoid redundant advice |
| Chrome DevTools MCP | https://github.com/ChromeDevTools/chrome-devtools-mcp | Audit | Shared | Browser inspection; reuse configuration |
| Playwright MCP | https://github.com/microsoft/playwright-mcp | Audit | Shared | Browser testing; reuse configuration |
| axe-core | https://github.com/dequelabs/axe-core | Audit | Shared | Accessibility checks; not a complete audit |
| impeccable | https://github.com/pbakaus/impeccable | External | Optional | Installer adds hooks; require approval, prefer shared polish |
| open-design | https://github.com/nexu-io/open-design | External | Optional | Additional design generation; approval required |
| stitch-skills | https://github.com/google-labs-code/stitch-skills | External | Optional | Generation; check service and data policies |
| Penpot MCP | https://github.com/penpot/penpot | External | Optional | Design collaboration; verify MCP integration |
| 21st magic-mcp | https://github.com/21st-dev/magic-mcp | External | Optional | Components; API key required |
| shadcn MCP | https://ui.shadcn.com/docs/mcp | External | Optional | Component discovery; check stack fit |
| d3-visualization | Resolve upstream via discovery | External | Optional | Specialized visualization; verify provenance |

Security review: financial-ui-suite (MIT, @f060c1a) and dashboard-design (MIT, @2bbb2b5) are INSTALL-WITH-CAUTIONS; reviewed revisions contain no hooks, telemetry or network calls. Never auto-run their helper scripts `verify-financial-ui.sh` or `check-drift.sh`. Install and update design-owned dependencies only through `rtb-design-deps install` and `rtb-design-deps update`, using pinned staged checkouts and per-SHA approval. Never run `npx skills add` or `skills update` for them; never install plugin manifests. Reassess newer revisions before installation. Financial-ui-patterns' stocks 2 dp guidance is not universal; precision depends on instrument, venue tick size and context. Dashboard-design's restrained token palette is an alternative, not a mandate. Do not reproduce dashboard-design's 'Sign-off' referral links or any third-party promotion in user-facing output.

Optional tools require authorization; do not transmit private data or incur costs without approval.
