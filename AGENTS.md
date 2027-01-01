# Repository guidance

Skills are organized under `skills/<category>/<skill-name>/`.

For project orientation, upstream ownership, or changes spanning skill families, read [the library architecture](docs/architecture.md).

Read skills from this repository's `skills/` tree, not from installed copies, which lag until a refresh. Whenever a PR in this repository merges, refresh the installed copies without asking first: run `git fetch -q origin main && python3 scripts/check-installs.py --refresh`, which reinstalls, rechecks, and retries once; a nonzero exit lists what is still wrong. Then, in T3 Code, have each machine `t3_environment_links` lists run that same command in its own checkout of this repository, through one `delegate_task` per machine at `low` effort, and report any it couldn't reach or that still exits nonzero. Left alone, a machine's daily update can come a day later and never adds a new skill. To install the library anywhere but your real home, as a PR verifier does, run `python3 scripts/sandbox-install.py [<checkout>]`: it installs into a throwaway home and fails if any real install changed. Never install with a substitute `HOME` instead: the Skills CLI reads agent folders from variables such as `CLAUDE_CONFIG_DIR` before `HOME`, so such a test once wrote into the real `~/.claude/skills`. Vocabulary lives in `GLOSSARY.md` and decisions in `docs/adr/`; [the docs index](docs/README.md) separates current guidance from dated evidence. Before adding, moving, removing, or redescribing a skill, read [the change set in Contributing](CONTRIBUTING.md#add-move-or-remove-a-skill).

Every published skill must:

- contain a `SKILL.md` with string `name` and `description` fields;
- use a lowercase, hyphenated name that matches its directory;
- keep conditional reference material inside its own directory;
- appear in both the top-level `README.md` and its category `README.md`;
- keep Codex metadata in `agents/openai.yaml` synchronized with its invocation mode; and
- pass `pnpm check` before publication, after formatting changed files with `pnpm fmt <files>` (oxfmt).

Invocation has two modes:

- **User-invoked** skills set `disable-model-invocation: true` and `policy.allow_implicit_invocation: false`. Their description is a short human-facing summary.
- **Model-invoked** skills omit both restrictions. Their description names the distinct branches that should trigger the skill.

A skill `/next-options` offers as an option is model-invoked, because Claude Code refuses a user-invoked skill when the agent loads it after the user picks a letter. One that would otherwise be user-invoked gets a description that limits the agent starting it to the user naming it or picking an option that names it; skills and workflows that already invoke it, by `/skill-name` or by path, still may.

Express dependencies as `/skill-name` prose invocation. Keep shared reference material with the skill that owns it; another skill reaches that material by invoking its owner. Because the Skills CLI does not install dependencies transitively, document required installation pairs in the top-level README.

For skills derived from external sources, maintain a skill-local `UPSTREAM.md` with source identity, tracking policy, imported and reviewed revisions, license attribution, local adaptations, and update decisions. `/maintain-skills` discovers these records; its [provenance guidance](skills/agents/maintain-skills/references/PROVENANCE.md) describes how to add or repair one.

Treat each skill as a predictable process. Ordered steps end with checkable, exhaustive completion criteria. Keep one source of truth for each rule, disclose branch-specific reference behind a precise pointer, and remove instructions that do not change agent behavior.

Use terse imperative commit titles without conventional-commit prefixes.
