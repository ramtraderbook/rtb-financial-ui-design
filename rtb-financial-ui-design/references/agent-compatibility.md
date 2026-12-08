# Agent compatibility
Detect actual tools and skill discovery before use; all rows are pending T5 live verification, not claims of complete compatibility.

| Agent | Discovery directory | Canvas and comments | Browser and fallback | Status |
| --- | --- | --- | --- | --- |
| Gentle Shell | `~/.agents/skills` | Native gentle_design and gentle_design_comments when available | Existing browser or file path if absent | pending T5 |
| Pi without gentle-pi | `~/.agents/skills` | Do not assume native canvas; file contracts | Existing Playwright/Chrome DevTools MCP if available, otherwise file path | pending T5 |
| Codex | `~/.agents/skills` | File contracts, no assumed canvas | Existing browser tool if available, otherwise file path | pending T5 |
| Claude Code | `~/.claude/skills` | File contracts, no assumed canvas | Existing browser tool if available, otherwise file path | pending T5 |

Fallback uses self-contained HTML and the native manifest/comment contracts; never recreate the canvas. Check actual availability, do not claim unobserved capabilities. Windows and Linux use Python; shell wrappers are optional.
