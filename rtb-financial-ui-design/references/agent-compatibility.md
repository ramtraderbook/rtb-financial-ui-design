# Agent compatibility
Detect actual tools and skill discovery before use. On Windows Server 2022 (2026-12-08), one non-interactive prompt per agent listed `rtb-financial-ui-design`, `rtb-financial-ui-audit`, `financial-ui-patterns`, `financial-ui-styles` and `dashboard-design`. This verifies discovery, not complete compatibility.

| Agent | Discovery directory | Canvas and comments | Browser and fallback | Status |
| --- | --- | --- | --- | --- |
| Gentle Shell | `~/.agents/skills` | Native gentle_design and gentle_design_comments when available | Existing browser or file path if absent | Discovery verified: Pi with `PI_CODING_AGENT_DIR=~/.gentle-shell/agent` |
| Pi without gentle-pi | `~/.agents/skills` | Do not assume native canvas; file contracts | Existing Playwright/Chrome DevTools MCP if available, otherwise file path | Discovery verified: Pi 1.7.0 (`pi -p`) |
| Codex | `~/.agents/skills` | File contracts, no assumed canvas | Existing browser tool if available, otherwise file path | Discovery verified: 0.169.0 (`codex exec -s danger-full-access`) |
| Claude Code | `~/.claude/skills` | File contracts, no assumed canvas | Existing browser tool if available, otherwise file path | Discovery verified: 2.1.337 (`claude -p`) |

The default Codex Windows sandbox failed before loading skills, as also observed for the sibling audit skill; the discovery probe used the setting above. On Windows with Gentle Shell, native canvas opening, comment receipt and resolution, a comment-driven visual edit of one artboard (the comment was applied to that artboard only, the others stayed byte-identical, and the comment was resolved after browser verification), and handoff from `in_progress` to `implemented` with loopback preview were verified live. Linux/POSIX (including flock and process-group branches) remains unverified. Real `update`, `rollback` and reinstall of a managed dependency were verified live on Windows with Gentle Shell.

Fallback uses self-contained HTML and the native manifest/comment contracts; never recreate the canvas. Check actual availability, do not claim unobserved capabilities. Windows and Linux use Python; shell wrappers are optional.
