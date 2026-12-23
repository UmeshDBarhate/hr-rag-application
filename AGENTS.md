# Project Instructions (AGENTS.md)

This file is the single source of truth for all AI coding tools (Antigravity, Codex, Claude Code, Cursor, etc.) and all subagents working in this repository.

## Mandatory Guardrails (Non-Negotiable)

All agents and subagents must strictly follow these rules at all times:

1. **No Unapproved Execution:** Never execute any command, script, or process without explicit permission from the user.
2. **No Git or GitHub Commands:** Never run any `git` or `gh` (GitHub CLI) commands (`git init`, `git add`, `git commit`, `git push`, `git status`, `gh`, etc.). The user will run all Git/GitHub commands manually. Immediately block any subagent that attempts to run them.
3. **Database Protection:** Never perform any delete or destructive operation (`DELETE`, `DROP`, `TRUNCATE`, etc.) on any database. Never touch, query, or modify any database directly without explicit user permission.
4. **No File or Folder Deletion:** Never delete any file or folder in the repository or on the system.
5. **Workspace Boundary & Ask First:** Never access, read, write, or modify files outside this repository folder. Always ask the user whenever anything is needed or unclear.
6. **Plan & Approve First:** Never create files or execute actions until you have shared a clear plan and received explicit approval (e.g., "go" or "approve") from the user.
7. **Secrets & `.env` Protection:** Never read, write, edit, print, or access `.env`, `.env.*` (except `.env.example` or `.env.template`), or any API key, credential, or secret files.
8. **No Unapproved External Communication:** Never make outbound network requests, web searches, browser actions, MCP calls, or spawn subagents/workflows without explicit user permission.

## Repository Rules

- **Language:** Every file in this repository (code, comments, docs, configs) must be written in **English**.
- **Scope:** Only perform actions and run commands that are explicitly requested or required for the task.
- **Code Quality:** Keep changes minimal, clean, and modular. Avoid duplicating logic.

## Shared Workspace Structure

- `AGENTS.md` - Shared instructions and guardrails for all AI tools and subagents.
- `CLAUDE.md` - Points Claude-based tools to `AGENTS.md`.
- `.agents/rules/` - Modular workspace rules (if needed).
- `.agents/skills/` - Shared agent skills (`<skill-name>/SKILL.md`).
- `.agents/scripts/` - Shared guardrail scripts executed by lifecycle hooks.
- `.agents/hooks.json` - Lifecycle hooks and guardrails configuration.
