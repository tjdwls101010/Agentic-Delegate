---
name: delegate
description: "Start background workers on three engines — GPT through the Codex CLI, Claude through headless Claude Code, Gemini or Claude models through Google's Antigravity CLI — and manage them like subagents: a handle at once, progress, steering mid-turn, stopping and resuming, mixed groups, text or JSON-schema results, each engine's models and limits, and scheduling a Claude worker on this Mac through GitHub Actions. Use for work that should go to a worker you can watch and collect, an independent model's review, workers in parallel, a long task in the background, or a run at a set time. Triggers include: delegate, 위임, 작업자, codex, 코덱스한테, GPT한테, 클로드 작업자, 클로드한테 시켜, gemini, 제미나이, 제미나이한테, antigravity, 안티그래비티, agy, 백그라운드, 병렬로, 교차 검증, 예약 작업자, 매일 ~시에 돌려. Not for Claude Code's Agent tool, subagents, agent teams or its own scheduled tasks and /loop, Codex Cloud or app-server, Antigravity's own /swarm, /teamwork, /schedule or app, or general questions about GPT, Gemini or the Claude API."
allowed-tools: Bash(uv run "${CLAUDE_SKILL_DIR}/scripts/cli.py" *)
---

# Workers on three engines as managed subagents

Call it as `uv run "${CLAUDE_SKILL_DIR}/scripts/cli.py" <command> …`, written out in full on one line: the pre-approval matches the command text, so a path kept in a shell variable, a `$(…)` or a pipe added to the call, or a command continued with `\` asks for permission every time. Replies are made to be read as printed. `--help` lists the commands, and `<command> --help` owns every flag, default, refusal, output field and exit code.

## Choosing the engine

**Another family gives an independent reading, and the model decides the family, not the engine.** A GPT worker, or a Gemini model on an agy worker, is trained apart from you, so it can catch what you and your own tests agree to miss; a Claude worker, and a Claude model on an agy worker, is your own family and tends to read the way you do.

**What each worker brings with it is input you did not write.** A Claude worker runs in the user's whole Claude Code environment — CLAUDE.md files, the user's skills through its Skill tool, hooks, plugins, MCP servers, memory — under its profile; it cannot start or message this skill's workers, but it can start its own built-in subagents, which spend the same Claude limits. A GPT worker reads the project's and the user's `AGENTS.md` and has the skills installed for Codex, its apps and its web tools, but none of the MCP servers, plugins or hooks in the user's config.toml, and no Skill tool. An agy worker reads the `AGENTS.md` and `GEMINI.md` files up to the repository root and the user's global ones under `~/.gemini`, runs the user's Antigravity hooks and plugins, and finds skills under `.agents/skills` and those the user's `~/.gemini/config/skills.json` lists — it reads one itself when the prompt names it, since `/name` is off; it has web search but no tool that reads a page or drives a browser — work that needs a page's text needs the text in the prompt, or `full`'s shell —, none of Claude Code's MCP servers or hooks, and subagents of its own that spend the same Google limits. Every worker reads the user's own global instructions where its engine looks for them. Either way, say in the prompt what matters for this task.

**Each engine draws on its own account's limits, and the Claude subscription is the one you and your built-in subagents are spending too;** an agy worker on a Claude model spends Google's limits, not that one, and agy's Gemini and Claude models sit in separate usage groups that run out apart. Every member of a group draws on its own engine's limits. `models` shows what each engine offers now — codex with a description of each model, claude as aliases, each the newest of its family, agy with each model's usage group — with their efforts and how much of each account's limit is left; whether the account can use a model shows on its first turn. An alias moves to its family's newest model, so when runs must stay comparable across rounds, name the full model id an earlier run recorded (`status --run`'s `model`).

**A Claude worker takes a message mid-turn (`send`) and can have its turn interrupted; an agy worker takes one as its next turn, after the one under way; a GPT worker takes none. Only a Claude worker can be scheduled.**

## Handing work over

**The profile decides what a worker can do, and so what it can show you.** `read-only` on every engine reads anything and runs tests and builds in a sandbox, so a review or an investigation can bring back what it ran, not only what it read — unless a GPT worker's reply says `read_only: strict` — but it writes only temp and `~/.cache`, so a test that writes into its checkout fails, and on codex and claude nothing can listen on localhost unless the user's sandbox settings allow it, so a test that serves itself or a browser it starts fails before it checks anything (agy's sandbox lets it listen). A Claude worker's hooks, MCP tools and web fetches run outside that sandbox under the user's own permission rules, on every profile, so `read-only` does not stop what those can do. On a Claude or agy worker the user's settings can widen a profile further: the reply's `profile_exceptions` names how. `write` changes files in its directory; Claude Code keeps a Claude worker out of its own configuration under `.claude/` (skills, hooks, settings, plans) there. `full` is for the network or writes outside the directory, and the engines differ most here: a GPT worker and an agy worker run with no sandbox at all, a Claude worker in auto mode, where a classifier reviews each call.

**An agy worker that needed an approval stops there and still completes.** A call that asks for approval nobody can give — a command asking to leave the sandbox, in `write` an edit outside its directory — is auto-denied and ends the turn on the spot, with what the turn already did left in place: the run is `completed` with no answer, `possibly_blocked` flags the turn and `permission_denials` says what was refused. (A call a deny rule refuses, and a command the sandbox stops, fail without ending the turn.) Decide by the action denied and what the work needs: `full` takes the sandbox away from everything else the run does too.

**Git is yours, as far as the prompt can make it.** Workers are told to leave commits, branches, pushes and merges to you and to report what they changed, but each also reads the user's global instructions, which can say otherwise; after a writing run, `git status` and `git log` in its directory show what it did.

**Handing a task to another engine does not carry the conversation.** Make sure the previous run has ended — one that is `finishing` has its answer in but is still running something — then start fresh in the same directory with the same brief and the profile that allows the same work there — the names are shared, what they allow is not, most of all `full` — adding where the previous worker stopped, what its last message said, and that any change it left is an unverified draft.

**A verification loop stops on a predicate the work can satisfy.** "Until nothing new comes back" never ends, because each new look finds something. Stop on something the work runs out of: no finding reachable in ordinary use, a named property that holds, a `--schema` answer over a set you can bound. A reviewer reading its own list, or text it has seen before, is anchored on its earlier reading: when the text has been reworked, a fresh reviewer given the earlier findings and which you rejected and why reads it without that anchor; resuming suits checking whether particular findings were addressed, and replays a transcript that grows every turn.

| Yours | Here | Not available |
|---|---|---|
| `Agent` | `start`, then its reply's `next.command` in the background | |
| `Workflow` `parallel()` | `batch`: several `--task` on one engine, or a `--tasks-file` whose lines name their engine, for several | |
| a next stage | `batch` with a `--tasks-file` of one `kind: resume` line per member, once every member has ended | a stage that starts itself |
| a word to a running subagent | `send` to a Claude worker (`--interrupt` ends its current turn) or an agy worker (its next turn) | the same to a GPT worker, or an interrupt to an agy worker: wait, or stop it and resume |
| teammates messaging each other | | run rounds: collect, then resume each member with the others' findings |
| a scheduled or recurring agent | `schedule`, for a Claude worker, through this repository's runner | a scheduled GPT or agy worker |

## Several runs at once

**Decide isolation when you start.** Members share your tree by default; when two may edit the same files, start them with `--worktree`, which gives each fresh writer without a `--cwd` (its own or the batch's) a checkout of your local HEAD, without your uncommitted changes or what git ignores — a Claude member gets what `.worktreeinclude` names. A resumed member stays where its session, thread or conversation ran, so resuming never isolates writers that shared your tree.

**A group outlives the session**: its name stays reserved and its checkouts stay on disk until `clean`. Collect with `result --group`, which cuts each member's message short: read a member whose `shown_bytes` is below its `bytes` with `result --run`. Moving changes out of the checkouts into your tree is yours to do.

## Waiting, steering and collecting

**A detached worker announces nothing.** Run the reply's `next.command` in a background Bash call, as given; its exit notifies you, and the background call's output is the result. Then use the turn for other work or hand it back; don't invent work to fill the wait.

**A wait that comes back before the end is a decision point.** `returned_because` says why — a member that failed, or `attention` with what the worker was doing. Wait again with its `next`, correct a Claude worker still in its turn with `send`, or `stop` it.

**A result read is not a result checked.** `permission_denials` is what a Claude or agy worker could not do, so decide whether that needs another profile; `files_changed` misses files a shell command wrote, on every engine; `git status` and `git log` in its directory, against how you left it, show what changed.

**If this is your only turn**, run `next.command` in the foreground with `--wait-timeout` added and the Bash call's own timeout above it; if the budget runs out first, hand back the run id and say the work is unfinished.

## When a limit runs out

A run the limit ended is `quota_exhausted`, with when the limit resets when the engine said so and, as `instead`, a start in the same directory on the same profile on one of the other `engines`; `start` refuses up front when a fresh reading already shows the limit used up, and for agy it also offers `same_engine` when its other usage group still has room. Another engine is another account's limits, but the family is the model's: when the run was the cross-check, keep a model of the family the check needed — agy's Claude models are your own family. An agy run that hits its limit mid-turn is `failed` for now, with no `instead`: its `quota` shows whether its group is used up. Choose by the work, and say in a line which you chose and why; waiting for the reset is a cost too.

## Scheduling a Claude worker

**Every run draws on the subscription's limits with nobody watching**, for as long as the schedule stands, so how often it runs and its `--timeout` are a cost the person sets; a scheduled run is not held back by a used-up limit, it starts, fails and says so in its summary, and no trigger runs that time again. A run that waits inside itself for a later event — a data release, a market open — spends its timeout waiting, and when the timeout passes it stops mid-work, leaving whatever it opened (a branch, a pull request) as it was: schedule it for when its input exists. **`schedule` commits the prompt to the repository's default branch without a pull request**, and it stays in git history after `unschedule`. **Some fixes are the owner's to choose**: scheduling in a public repository (`--public-ok`) lets anyone's pull request run code on this Mac and anyone read its runs' logs and summaries — the prompt, the answer, the changes — and where the reply's `runner.problems` offers more than one fix, such as how the runner's service gets the Claude login, each exposes that login differently.

## When something goes wrong

- `doctor` checks each engine's environment without starting a worker. A run that fails says why in `status --run <id>` (`error`, `stderr_tail`); `log --run` shows what it did.
- Auth that works in your terminal but not for a GPT worker: compare `doctor`'s `codex_home` with the terminal's first, since two environments resolving different `CODEX_HOME`s is the likeliest cause.
- `mode_mismatch` means a Claude or agy worker did not start in its profile's permission mode (for Claude, auto mode on a model without it): treat what it may do as unknown, or choose another model or profile.
- Beyond `log`: a GPT run's turns are in its rollout, `<doctor's codex_home>/sessions/**/rollout-*-<thread_id>.jsonl`, one `turn_context` line per turn with its model, effort, cwd and permissions; the user can reopen a Claude session with `claude --resume <native_id>` in its directory, or an agy conversation with `agy --conversation <native_id>` — give them that command. An agy worker that cannot start because agy is not logged in: the user runs `agy` once in a terminal and signs in.
- A scheduled run that ends red says why in its summary's first alert; without a summary, in the job's log, and a job no runner took fails on its run page after waiting. `Not logged in` there is the runner's service, not the worker: `doctor`'s `schedule.runners.problems` names what it can see from here.
- If the command itself is not found: without `uv` nothing here runs, and installing it is the fix; with `uv`, the skill's path did not resolve: `ls "${CLAUDE_SKILL_DIR}/scripts"`.
