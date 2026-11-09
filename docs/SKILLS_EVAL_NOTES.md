# Skills eval and skills support: notes, 2026-11-08

Nothing was pushed and no PR was opened. Everything is in local commits.

| Repo / worktree | Branch | Commit |
| --- | --- | --- |
| `agent_evals-skills` | `mmines/skills-eval` (off upstream `main`) | `feat: add mmines_changelog_skill...` |
| `590_agents-skills` | `mmines/skills` (off `overnight/agent-bootstrap-2026-11-07`) | `feat: discover Agent Skills...` + this doc |

The PR title and body are in `agent_evals-skills/PR_DRAFT.md`. That file is **not committed**, so it won't end up in the PR.

## 1. What a "skill" is

A skill is a **folder** with a `SKILL.md` file in it. This is the Agent Skills standard (agentskills.io), and Claude Code and Codex use it too:

```
changelog-entry/
├── SKILL.md        <- required
└── scripts/...     <- optional extra files
```

`SKILL.md` starts with YAML "frontmatter" between `---` lines:

```markdown
---
name: changelog-entry
description: How this team records changes... Use whenever you add a changelog entry.
---
# The actual instructions (the "body")
```

**Why it works this way (progressive disclosure):** at startup the agent puts only each skill's `name` and `description` in the system prompt, about 50 tokens each. The model reads a full body only when a task matches, so 20 installed skills don't cost 20 full documents on every call.

**Where agents look:** `<project>/.agents/skills/` and `~/.agents/skills/`. When two skills have the same name, the project one wins.

## 2. The eval: `mmines_changelog_skill`

- **Instruction:** "Add a changelog entry for the bug fix in the latest commit of this repository."
- **The hidden convention:** the skill, at `/root/.agents/skills/changelog-entry/SKILL.md` in the container, says to write `changes/<8-char hash>.toml` with `kind`, `module` and `summary`, and never `CHANGELOG.md`.
- **Why the agent can't guess it:** nothing in `/app` mentions it. Any normal guess (`CHANGELOG.md`) fails.
- **Why the skill is user-level and not in `/app`:** an agent without skills support could find `/app/.agents/skills` just by listing the repo. In that case the eval would test browsing, not skills support. Caleb hit exactly this in his PR (#56).
- **Honest weakness:** a no-skills agent that ran `find / -name SKILL.md` would pass. Also, the skill holds a team-specific fact, not general know-how. Both points are explained in the PR draft.

### Results (real model, your `.env` default deployment)

| Agent source | Trials | Reward |
| --- | --- | --- |
| oracle / nop | 1 / 1 | 1.0 / 0.0 |
| `72d5b32` (just before skills were added) | 3 | **0/3** (wrote `CHANGELOG.md` every time) |
| `f6d8447` (the overnight skills version) | 1 | **0/1** |
| `mmines/skills` (this branch) | 3 | **3/3** (called `load_skill` first every time) |

The Harbor job folders are under `agent_evals-skills/jobs/`. Browse them with `uv run --locked harbor view jobs`.

## 3. Why the overnight skills version failed, and what changed

The overnight version only read flat `.md` files **bundled inside the agent package**, and it used the first line as the description. That's the right idea (progressive disclosure), but two things were wrong:

1. **It never looked in the environment.** A skill that ships with a repo or is installed for the user was invisible, so it failed this eval exactly like the no-skills agent did.
2. **It used a non-standard format**, so skills written for Claude Code or Codex wouldn't load.

The changes, all in `src/agents590/masons_special_agent/skills.py`:

- **Discovery:** it scans bundled skills, then `~/.agents/skills`, then `<cwd>/.agents/skills`. A later scope with the same name overrides an earlier one.
- **Parsing:** a small YAML reader for just `name` and `description`, so there's no new dependency.
  - It's lenient on purpose, as agentskills.io recommends. `description: Use when: X` (an unquoted colon) is technically invalid YAML, but it's common, so it's accepted.
  - A missing `name` falls back to the folder name.
  - A missing description skips the skill, because the model could never know when to use it.
- **Catalog size cap (12,000 characters):** your Mac has **206** skills in `~/.agents/skills`. Listed in full, that catalog was about 67,000 characters on *every* model call, roughly 17k tokens times up to 30 calls. When the full list doesn't fit, it first shortens the descriptions, then falls back to names only.
- **`load_skill`:** returns the body without the frontmatter, wrapped in `<skill_content>`. It also gives the skill's folder and lists its extra files, but doesn't read them.
  - The name is still looked up in a dict and never turned into a path, so `load_skill("../../.env")` can't read anything.
- **Bundled skills** moved to `skills/<name>/SKILL.md` with frontmatter.
- **`tests/conftest.py`** points `HOME` at an empty temporary folder for every test.
  - Without it, the test suite read your real 206 skills and `test_long_agents_md_is_truncated` failed.
  - A test whose result depends on the machine it runs on is a bug in the test.

**Tests:** `tests/test_skills.py` was rewritten test-first. It covers parsing edge cases, discovery and precedence, the size cap, `load_skill`, and an end-to-end fake-model run of the eval scenario. `make check` is clean and `make test` passes (149 tests).

## 4. Things to know / risks

- **Prompt injection:** project-level skills come from the repo, so a malicious repo can plant instructions. This is the same trade-off as AGENTS.md. The spec suggests trusting project skills only in folders you've marked as trusted. That isn't done here.
- **`read_file` is limited to the working directory**, so the model reads a skill's extra files with `cat` through the shell. The `load_skill` output tells it to.
- **This branch is stacked on the unpushed overnight branch.** It includes all of the overnight changes, so review that branch first.

## 5. What you need to do in the morning

1. Read the diff: `git -C ../590_agents-skills show 2f98865`, and the task in `agent_evals-skills/tasks/mmines_changelog_skill/`.
2. Check the 590H policy on AI-written code before submitting. The overnight doc raised this too.
3. If you're happy with it, submit the eval:
   ```sh
   cd "../agent_evals-skills"
   git push -u fork mmines/skills-eval
   gh pr create --draft --repo comp590h-26f/agent_evals --head MasonMines2006:mmines/skills-eval --title "Mason - skills eval"
   ```
   Paste the body from `PR_DRAFT.md`, then delete that file.
4. Decide how you want the agent changes to reach your class branch. Nothing in `590_agents` was pushed.
