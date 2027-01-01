# MeowPaw 🐾

A squad of persona-driven [Claude Code](https://code.claude.com/docs) skills, plus a few agents that combine them, for everyday engineering work: code review, security audits, performance tuning, incident hotfixes, legacy archaeology, plan audits, UI/UX design and audits, faster and leaner test suites, project documentation, project catch-up, learning from other people's projects, and devil's-advocate questioning. One more skill, `okarin`, runs a whole task and calls the others when they are needed.

Every skill works with any language. All except `femme-stall` and `okarin` have stack-specific hints for **C#/.NET, JavaScript/TypeScript, Python, Rust, and C/C++**, and fall back to equivalent idioms for other languages. `wakana-uiux` groups its hints by UI framework instead (web, Blazor, XAML, Qt, egui/Slint, mobile, and terminal).

## The Squad

| Skill | Persona | What it does | Runs in |
|---|---|---|---|
| [`tanya-review`](skills/tanya-review/SKILL.md) | Tanya, the strict code reviewer | Reviews git diffs for logic errors, async/concurrency bugs, query inefficiency, resource and memory leaks, over-engineering, changes that differ from what the commit or PR says, and broken rules from your `CLAUDE.md` or `AGENTS.md`. Findings are grouped as `[BLOCKER]` / `[TO CONFIRM]` / `[NITPICK]`, each with [how it was verified](#how-findings-are-verified). | Fork |
| [`anko-security`](skills/anko-security/SKILL.md) | Anko, the security auditor | Hunts for broken access control and authentication, injection, unsafe deserialization, SSRF, memory-safety bugs, data exposure, vulnerable packages, and missing validation, with exploit scenarios, fixes, and [how each finding was verified](#how-findings-are-verified). Ends with a list of what it didn't check. | Fork |
| [`lloyd-perf`](skills/lloyd-perf/SKILL.md) | Lloyd, the performance optimizer | Finds where the time goes, then proposes optimizations for proven hot paths with before/after benchmarks, or marks the gain `UNMEASURED`. | Fork |
| [`levi-tests`](skills/levi-tests/SKILL.md) | Levi, the test suite cleaner | Measures where the time of a test suite goes, then works in three modes. **Audit** shows what is slow and what can go. **Speed** makes the same tests faster. **Trim** also merges and removes tests, but only those that an experiment shows to be useless or repeated, and only after you agree. See [how it decides](skills/levi-tests/SKILL.md#what-a-test-is-worth). | Main conversation (edits files) |
| [`klaus-hotfix`](skills/klaus-hotfix/SKILL.md) | Klaus, the incident commander | Looks for the fastest safe way to restore service, diagnoses crashes, deadlocks, and leaks, then proposes the smallest safe hotfix (marked `FIXES CAUSE` or `TREATS SYMPTOM`), a rollback condition, and recovery checks. | Fork |
| [`frieren-legacy`](skills/frieren-legacy/SKILL.md) | Frieren, the legacy archaeologist | Maps old code, uncovers hidden side effects (each marked `VERIFIED` or `INFERRED`), and plans a test-first, incremental refactor. | Fork |
| [`shiro-plan`](skills/shiro-plan/SKILL.md) | Shiro, the plan auditor | Checks a plan against the real code, then audits it for race conditions, data-integrity gaps, breaking changes, and missed edge cases, and says [how each risk was verified](#how-findings-are-verified). Gives a verdict: `READY`, `READY WITH CHANGES`, or `NOT READY`. | Fork |
| [`wakana-uiux`](skills/wakana-uiux/SKILL.md) | Wakana, the UI/UX designer and auditor | Works in three modes. **Design** returns a layout, every state, and an HTML mockup saved outside your project. **Review** judges a UI change or screenshot. **Audit** checks flows, consistency, and accessibility (WCAG 2.2 AA). Review and Audit open with a verdict: `NOT READY`, `READY AFTER FIXES`, or `READY`. Findings are grouped as `[BLOCKER]` / `[FRICTION]` / `[POLISH]`. | Fork |
| [`leo-catchup`](skills/leo-catchup/SKILL.md) | Leo, the project catch-up observer | Rebuilds project context and checks it against the real code: what's done, in progress, or blocked, what needs your attention, and the exact resume point. | Fork |
| [`izaya-learner`](skills/izaya-learner/SKILL.md) | Izaya, the information broker | Studies an open-source repository or an article, reads the real source instead of trusting the README, and compares it with your project. Proposes at most 5 ideas in priority order, each with the files to change, the effort, the license limits, and a cheap way to try it, plus what not to copy. | Fork |
| [`ginko-document`](skills/ginko-document/SKILL.md) | Ginko, the keeper of documents | Works in four modes. **Audit** finds documents that are wrong, lost, or hard to read. **Organize** shows you a plan, then moves the files and updates every link to them. **Edit** checks a document against the code and fixes what is stale. **Write** adds a new document from facts in the code. See [the structure it uses](skills/ginko-document/SKILL.md#the-structure). | Main conversation (edits files) |
| [`femme-stall`](skills/femme-stall/SKILL.md) | Femme, the devil's advocate | Pushes back on plans, decisions, and ideas. Asks targeted questions to separate facts from assumptions, then recommends a clear direction. | Main conversation (interactive) |
| [`okarin`](skills/okarin/SKILL.md) | Okarin, the lab leader | Runs one task from request to checked result: picks a lane, calls the specialists it needs, writes the code, then has Tanya review it. See [The Okarin workflow](#the-okarin-workflow). | Main conversation (edits files) |

> **Fork** skills run in an isolated sub-agent context (`context: fork`) and return a report. They can't see your conversation, so put the stack trace, plan, screenshot path, or scope in the request itself. They are report-only: the file-editing tools are blocked, and their instructions forbid changing files through the shell. Ask Claude to apply the fixes you want from the report. `femme-stall` runs in the main conversation because it needs several rounds of questions and answers with you, and so does `okarin`, because it writes the code and has to see what you discussed. `ginko-document` and `levi-tests` run there too, because they edit files and wait for your answer before they move or delete something.

## Agents

A skill gives you one report. An agent stays with you: it remembers earlier rounds and can use several skills in one pass. Each one is a short file that loads the skills below, so every checklist lives in one place.

| Agent | Skills it loads | Use it to | Edits files |
|---|---|---|---|
| [`frieren`](agents/frieren.md) | `leo-catchup`, `frieren-legacy` | Explore a codebase over many questions. | No |
| [`shiro`](agents/shiro.md) | `femme-stall`, `shiro-plan` | Take an idea to a plan that is ready to code. | Only the plan file, when you ask |
| [`wakana`](agents/wakana.md) | `wakana-uiux` | Refine a design round by round, then apply it. | When you say so |
| [`tanya`](agents/tanya.md) | `tanya-review`, `anko-security`, `lloyd-perf`, and `wakana-uiux` for UI changes | Get one merge verdict on a change, then a re-check after the fixes. | No |
| [`klaus`](agents/klaus.md) | `klaus-hotfix`, `lloyd-perf` | Work through an incident until the service has recovered. | When you say so |

> The `skills` field in an agent file works only when Claude starts the agent for you. In a `claude --agent` session, the agent reads the skill files itself, so Claude Code may ask for permission to read them. `tanya` always reads `wakana-uiux` this way, and only when the change has a UI.

## The Okarin workflow

`/okarin <task>` picks one lane:

| You want | Steps |
|---|---|
| An answer | Reads the code, with Frieren or Leo if needed. Changes nothing. |
| A bug fixed | Reproduce, find the cause, failing test, fix, reproduce again. Klaus goes first if production is down. |
| A feature | Femme if the goal is unclear, a short plan, Shiro if the plan is risky, Wakana for new screens, then build and use it. |
| A refactor | Frieren for old code, lock the behavior with tests, then small steps. |
| Something faster | Lloyd measures, one change, measure again. |

A change that is not small then goes to the [`tanya`](agents/tanya.md) agent, because whoever wrote the code should not be the one to approve it. Blockers get fixed and re-checked at most twice before Okarin asks you. It commits only if you or your `CLAUDE.md` say to, and never pushes or deploys unless you ask.

Okarin works best with every skill and the `tanya` agent installed. If one is missing, it says so in the report. Each specialist is a separate run, so a task costs more than doing it without the workflow.

## Installation

### Let Claude install it

Click the copy button in the corner of this block, then paste the prompt into Claude Code:

```text
Install MeowPaw (Claude Code skills and agents) from https://github.com/phuc4real/MeowPaw.

1. Ask me whether to install for all my projects or only this one.
   - All projects: use $CLAUDE_CONFIG_DIR if it is set, otherwise ~/.claude.
   - This project: use .claude in the project root.
2. Clone the repository into a new temporary folder.
3. Copy every folder in skills/ to <target>/skills/ and every .md file in
   agents/ to <target>/agents/. Create those folders if they are missing.
   If a skill or agent with the same name already exists and differs, show me
   which ones and ask before replacing them. Leave everything else there alone.
4. Check that each copied skill has its SKILL.md and each agent file is there,
   then delete the temporary clone.
5. List what you installed and where. Tell me to run /reload-skills if a skill
   doesn't appear, or to restart Claude Code if an agent doesn't appear.
```

To update later, paste the same prompt again.

### Install it yourself

Copy the skills and agents you want into a Claude Code directory. An agent needs the skills it loads.

- **Personal (all projects):** `~/.claude/skills/` and `~/.claude/agents/`
- **Project only:** `<your-project>/.claude/skills/` and `<your-project>/.claude/agents/`

```bash
git clone https://github.com/phuc4real/MeowPaw.git

# Personal install (macOS / Linux / Git Bash)
mkdir -p ~/.claude/skills ~/.claude/agents
cp -r MeowPaw/skills/* ~/.claude/skills/
cp MeowPaw/agents/*.md ~/.claude/agents/
```

```powershell
# Personal install (Windows PowerShell)
New-Item -ItemType Directory -Force "$HOME\.claude\skills", "$HOME\.claude\agents" | Out-Null
Copy-Item -Recurse -Force MeowPaw\skills\* "$HOME\.claude\skills\"
Copy-Item -Force MeowPaw\agents\*.md "$HOME\.claude\agents\"
```

`ginko-document` and `levi-tests` each have a script that needs Python 3.8 or later and no packages. Without Python, `ginko-document` does the same work with `git grep`, only slower, and `levi-tests` has to read the test results itself.

Claude Code picks up new and changed skills and agents within the current session. If a skill doesn't appear, run `/reload-skills`. If an agent doesn't appear, restart Claude Code.

To update a manual install, run `git pull` in the `MeowPaw` folder, then run the copy command again. If you symlink the skill folders instead of copying them, `git pull` is enough.

## Usage

Call a skill by its slash command or by asking for the persona by name:

```text
/tanya-review
/tanya-review the last 3 commits
Tanya, review my staged changes.
Anko, audit the order endpoints for vulnerabilities.
Lloyd, parseCsv in src/parser.ts is slow — optimize it and give me a benchmark.
Klaus, here's the stack trace from prod, what's going on?
Frieren, explain what LegacyBillingService does before I touch it.
Shiro, review the migration plan in docs/migration.md for edge cases.
Wakana, design the empty and error states for the orders page.
Wakana, review the checkout screen in screenshots/checkout.png.
Wakana, audit the settings pages for accessibility.
Leo, catch me up on this project — where did we leave off?
Izaya, study https://github.com/owner/repo and tell me what our search could learn from it.
Izaya, read this post and see if any of it fits my project: https://example.com/post
Ginko, our docs are a mess. Put them in order.
Ginko, version 0.4.0 is out. Update every document that is now wrong.
/ginko-document write a guide for adding a new exporter
Levi, the tests take ten minutes. Find out why.
/levi-tests trim tests/Orders.Tests
Femme, poke holes in my idea to rewrite the backend in Rust.
Okarin, the order list skips the last page. Find out why and fix it.
```

Start a whole session as an agent from your terminal, or hand it one task from a normal session:

```text
claude --agent wakana
@agent-tanya is this branch ready to merge?
```

### If you don't name a target

| Skill | What it does |
|---|---|
| `tanya-review` | Reviews your uncommitted changes. If there are none, reviews the current branch against the default branch, then falls back to the latest commit. |
| `anko-security` | Audits the whole repository, starting from its entry points. |
| `wakana-uiux` | Reviews the first of these that touches the UI: your uncommitted changes, the current branch, the latest commit. If none does, audits every screen. If you ask for a design without saying what of, stops and lists what it needs to know. |
| `frieren-legacy` | Maps the codebase at a high level and suggests where to start. |
| `leo-catchup` | Covers the whole project. |
| `ginko-document` | Uses what you last asked for in the conversation. If there is nothing, audits every document and changes none. |
| `izaya-learner` | Stops and asks for a source or a topic. With a topic only, finds up to 3 sources and studies the best one or two. |
| `lloyd-perf` | Explains how to profile the project to find the hot path. |
| `levi-tests` | Uses what you last asked for in the conversation. If there is nothing, audits the whole suite and changes nothing. |
| `klaus-hotfix` | Lists the data it needs, such as a stack trace or logs. |
| `shiro-plan` | Stops and asks for a plan, design, or module. |
| `okarin` | Uses what you last asked for in the conversation, or asks for a task. |

### How findings are verified

`tanya-review`, `anko-security`, and `shiro-plan` label each finding with how far they got:

| Label | Meaning |
|---|---|
| `PROVEN` | It ran the code and saw the problem. The report has the command and the output, so you can run it again. |
| `TRACED` | It followed the case through the code, with `file:line`, and nothing stops it. |
| `SUSPECTED` | Something it could not see decides it. The report names the check that would settle it. |

`frieren-legacy` and `wakana-uiux` use `VERIFIED` and `INFERRED` instead. `levi-tests` uses `PROVEN` and `TRACED` for why a test may go: it put in the fault and saw which tests fail, or the test cannot fail at all. `izaya-learner` adds `CLAIMED`, for what only a README or an article says.

### Response language

By default, skills reply in **Vietnamese**, with technical terms kept in English. If you write to them in another language, they reply in that language. Fork skills only see the request, so a bare `/tanya-review` always gets the default. To change the default, edit the `## Output Format` section of each `SKILL.md`. This is about reports: `ginko-document` writes the documents themselves in the language your project already uses.

## Customizing

Each skill is a single `SKILL.md` file, plus a script for `ginko-document` and `levi-tests`, with:

1. **Frontmatter:** `name`, `description` (decides when Claude triggers the skill), and `argument-hint`. Fork skills also set `context: fork` and `disallowed-tools`, which blocks the file-editing tools.
2. **Input:** the request (`$ARGUMENTS`) and what to do when it names no target.
3. **Step 0:** detects the stack.
4. **Checklist:** language-agnostic principles.
5. **Stack Hints:** a table of concrete idioms and tools per language. Add a row to support another stack.
6. **Verify Before You Report** (`tanya-review`, `anko-security`, and `shiro-plan`): the evidence labels, and what is safe to run. `anko-security` also lists what not to report, and defines its severity levels in the section after it.
7. **Rules:** limits such as report-only.
8. **Output Format:** the shape of the report.

`femme-stall` runs in the main conversation and isn't tied to a stack, so it replaces items 2–5 with a question workflow. `okarin` has no checklist of its own: it holds only the lanes and the order of work. `wakana-uiux` adds a table of modes, a step that renders the real UI, and a design workflow. `izaya-learner` learns your project first, then has one step to get the source safely, one to study it, and one to compare. `ginko-document` has one list of steps per mode and the structure that it sorts documents into. Change that structure to match your own habits. `levi-tests` has seven steps that the modes share, and a table of what makes a test worth keeping.

An agent file in `agents/` holds only what differs from the skills: which ones to load, how to adapt them to a conversation, and the order of work. Change a checklist in the skill, not in the agent.

## Contributing

Issues and pull requests are welcome, especially new stack-hint rows, sharper checklist items, or new personas. Please keep each skill focused and its `SKILL.md` concise.

## License

[MIT](LICENSE) © 2026 Phuc Le
