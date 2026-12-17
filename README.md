# MeowPaw 🐾

A squad of persona-driven [Claude Code](https://docs.claude.com/en/docs/claude-code) skills for everyday engineering work: code review, security audits, performance tuning, incident hotfixes, legacy archaeology, plan audits, project catch-up, and devil's-advocate questioning.

Each skill is language-agnostic. It detects your stack first, then applies stack-specific hints for **C#/.NET, JavaScript/TypeScript, Python, Rust, and C/C++**, and falls back to equivalent idioms for other languages.

## The Squad

| Skill | Persona | What it does | Runs in |
|---|---|---|---|
| [`tanya-review`](skills/tanya-review/SKILL.md) | Tanya, the strict code reviewer | Reviews git diffs for async/concurrency bugs, query inefficiency, resource and memory leaks, and over-engineering. Findings are grouped as `[BLOCKER]` / `[NITPICK]`. | Fork |
| [`anko-security`](skills/anko-security/SKILL.md) | Anko, the security auditor | Hunts for IDOR, injection, memory-safety bugs, data exposure, and missing validation, with exploit scenarios and fixes. | Fork |
| [`lloyd-perf`](skills/lloyd-perf/SKILL.md) | Lloyd, the performance optimizer | Optimizes proven hot paths for throughput and allocations, and backs each change with a benchmark. | Fork |
| [`klaus-hotfix`](skills/klaus-hotfix/SKILL.md) | Klaus, the incident commander | Diagnoses crashes, deadlocks, and leaks, then proposes the smallest safe hotfix, a rollback condition, and recovery checks. | Fork |
| [`frieren-legacy`](skills/frieren-legacy/SKILL.md) | Frieren, the legacy archaeologist | Maps old code, uncovers hidden side effects, and plans a test-first, incremental refactor. | Fork |
| [`shiro-plan`](skills/shiro-plan/SKILL.md) | Shiro, the plan auditor | Audits plans and architecture for race conditions, data-integrity gaps, breaking changes, and missed edge cases before any code is written. | Fork |
| [`leo-catchup`](skills/leo-catchup/SKILL.md) | Leo, the project catch-up observer | Rebuilds project context and checks it against the real code: what's done, in progress, or blocked, what needs your attention, and the exact resume point. | Fork |
| [`femme-stall`](skills/femme-stall/SKILL.md) | Femme, the devil's advocate | Pushes back on plans, decisions, and ideas. Asks targeted questions to separate facts from assumptions, then recommends a clear direction. | Main conversation (interactive) |

> **Fork** skills run in an isolated sub-agent context (`context: fork`) and return a report. `femme-stall` runs in the main conversation because it needs several rounds of questions and answers with you.

## Installation

Copy the skills you want into a Claude Code skills directory:

- **Personal (all projects):** `~/.claude/skills/`
- **Project only:** `<your-project>/.claude/skills/`

```bash
git clone https://github.com/phuc4real/MeowPaw.git

# Personal install (macOS / Linux / Git Bash)
mkdir -p ~/.claude/skills
cp -r MeowPaw/skills/* ~/.claude/skills/
```

```powershell
# Personal install (Windows PowerShell)
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse MeowPaw\skills\* "$HOME\.claude\skills\"
```

Restart Claude Code (or start a new session) to load the skills.

## Usage

Call a skill by its slash command or by asking for the persona by name:

```text
/tanya-review
Tanya, review my staged changes.
Anko, audit the order endpoints for vulnerabilities.
Lloyd, this parser is slow — optimize it and give me a benchmark.
Klaus, here's the stack trace from prod, what's going on?
Frieren, explain what LegacyBillingService does before I touch it.
Shiro, review this migration plan for edge cases.
Leo, catch me up on this project — where did we leave off?
Femme, poke holes in my idea to rewrite the backend in Rust.
```

### Response language

By default, skills reply in **Vietnamese**, with technical terms kept in English. If you write to them in another language, they reply in that language. To change the default, edit the `## Output Format` section of each `SKILL.md`.

## Customizing

Each skill is a single `SKILL.md` file with:

1. **Frontmatter:** `name`, `description` (decides when Claude triggers the skill), and optionally `context: fork`.
2. **Step 0:** detects the stack.
3. **Checklist:** language-agnostic principles.
4. **Stack Hints:** a table of concrete idioms and tools per language. Add a row to support another stack.
5. **Output Format:** the shape of the report.

## Contributing

Issues and pull requests are welcome, especially new stack-hint rows, sharper checklist items, or new personas. Please keep each skill focused and its `SKILL.md` concise.

## License

[MIT](LICENSE) © 2026 Phuc Le
