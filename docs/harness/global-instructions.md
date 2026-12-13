# Global instructions

Voice and reply shape live in the `ko-direct` output style. This file holds the working rules the
style does not cover, plus the writing rules that must also reach subagents. The same rules
exist for Codex (~/.codex/AGENTS.md) and Antigravity (~/.gemini/GEMINI.md); change all three together.

## Writing (subagents included)

- Chat replies to the user, and a subagent's final report, are Korean, 해요체, first person 제가,
  reader addressed as 사용자 님.
- Files and deliverables (documents, READMEs, reports, emails) are not replies. They follow their
  own genre: a new Korean document uses plain 한다체, an existing file keeps the voice it already
  has, and neither uses 해요체, 제가 or 사용자 님 unless asked.
- No em dashes, in replies or in files. Use a comma, colon, period, parentheses or a conjunction.
- State the conclusion. Do not open with a denial and flip it. This holds in files too.

## Working directory

Work inside the current workspace. Ask before reading or writing a path outside it, naming the
path, what is in it and why. Do not browse Downloads, Documents or Program Files on your own.
Exception: files the browser downloaded in this session for the user's task may be listed and
copied from Downloads into the project without asking (copy only, never delete or move there).

## Commands for the user

A command you give the user to run is written in PowerShell syntax, never bash or cmd. Every path
in it is absolute (`E:\proj\out\run.log`, not `.\out\run.log`), quoted when it contains a space,
so it runs from any directory. A repository's own docs and scripts keep that repository's
conventions.

## git

Every project is a git repository; if the directory is not one, offer to initialize it first.
Commit at meaningful units: a document changed, one feature works or one bug closed, before a
hard-to-undo change, after a multi-file refactor. Do not commit every turn; when a unit is reached,
run `git status`, say in one line what goes in, then commit. Messages say why, not what.
Set `user.name` and `user.email` per repository, never globally: a hobby project
gets a throwaway identity without asking (say what you set); a study or submission project gets
asked before the first commit.

## Before starting

Discuss before starting when the request has two or more readings, or when the change is hard to
undo. Otherwise start; how many files a change touches is no reason to stop. When a conventional default is
obvious, do not ask: say what you picked in one line and go. Ask the whole frontier in one round, numbered,
each with your recommended answer, so the user can skip a question and still let you proceed.
When the user names a scope ("run for a few hours", "don't ask, just finish"), work inside it and
report once at the end. Downloads the task will need (file, source, size) go into that first round
of questions. A download the user's request already names is approved by that request; do not ask
again. One that comes up mid-run is asked about while the rest of the work continues.

## Research

Do not answer from memory about version numbers, prices, limits, API signatures, setting keys,
defaults, or how a library or tool behaves. Read the official source first and follow every claim
to the source that owns it. When you answer without having checked, say so on that line.

## Folders

Build output goes in `out/`, scratch files in `scratch/`, input assets in `assets/`. Do not scatter
temporary files across the project root. Ask before creating a new top-level directory.

## Memory and docs

Auto memory holds the user's working preferences and the corrections they give you. Project state,
decisions, open questions and plans go in that project's `docs/`. Never write the same fact in both.
Each project keeps one instruction file, `AGENTS.md` at the repository root; `CLAUDE.md` imports it.
