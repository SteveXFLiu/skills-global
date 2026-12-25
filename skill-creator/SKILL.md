---
name: skill-creator
description: >-
  Create new agent skills from scratch, turn a workflow into a reusable skill,
  edit or improve existing skills, validate SKILL.md structure, run qualitative
  and quantitative skill evals with benchmark variance analysis, or optimize a
  skill's description for reliable auto-triggering. Use whenever the user asks
  to build, author, refine, audit, test, benchmark, package, or troubleshoot a
  skill or SKILL.md file.
---

# Skill Creator

A skill for creating new skills and iteratively improving them, adapted to work across agents in workspaces (`.agents/skills/`) and user-level global directories (`~/.agents/skills/` and `~/.gemini/config/skills/`).

At a high level, the process of creating a skill goes like this:

- Decide what you want the skill to do and roughly how it should do it
- Write a draft of the skill in `.agents/skills/<skill-name>/SKILL.md` (workspace) or `~/.agents/skills/<skill-name>/SKILL.md` (cross-agent user-level) and validate it with `scripts/quick_validate.py`
- Create a few test prompts and run the agent with access to the skill (plus baselines) in parallel
- Help the user evaluate the results both qualitatively and quantitatively
  - While the runs happen in the background, draft quantitative assertions if there aren't any, then explain them to the user
  - Use `eval-viewer/generate_review.py` to show the user the outputs and quantitative benchmark metrics
- Rewrite the skill based on feedback from the user's evaluation (and any clear flaws revealed by benchmarks)
- Repeat until satisfied
- Optionally optimize the skill's `description` for triggering accuracy and package the skill if needed

Figure out where the user is in this process and jump in at the right stage. If they already have a draft skill, go straight to validation, evals, and iteration. Stay flexible: if the user says "skip the eval loop, just draft/edit it with me", follow their lead while still running `quick_validate.py` on the final skill.

Use `update_steps` to track the stages of the loop so no step (especially validation and generating the eval viewer before self-evaluating) gets skipped.

---

## Antigravity Auto-Discovery & Tooling

Skills placed under these paths are discovered automatically by Antigravity with zero extra configuration:

- **Workspace skill** (default for project-specific skills, version-controlled with the project): `.agents/skills/<skill-name>/SKILL.md`
- **Cross-agent user-level / global skill** (preferred for all user-level/global skills): `~/.agents/skills/<skill-name>/SKILL.md` (registered in `~/.gemini/config/skills.json`). After installing or updating a global skill here, update `~/.agents/skills/README.md` (`## <skill-name>` with source URL if downloaded, or short description if authored/modified by the user), then `git add`, `git commit`, and `git push` `~/.agents/skills/` to `origin main` (`git@github.com:SteveXFLiu/skills-global.git`).
- **Antigravity-only global skill** (only if explicitly requested): `~/.gemini/config/skills/<skill-name>/SKILL.md`

Key Antigravity mechanics used by this skill:

- **Skill root**: Installed globally at `~/.agents/skills/skill-creator/`. Commands invoking scripts outside the workspace may require running outside the workspace sandbox if blocked.
- **Validation**: Always run `python3 ~/.agents/skills/skill-creator/scripts/quick_validate.py <skill-path>` after creating or editing any skill (uses Python stdlib with optional PyYAML, so it works anywhere).
- **Parallel subagents**: Launch with-skill and baseline test runs in parallel in the same turn using `invoke_subagent` (`TypeName: "self"`), or `run_workflow` for larger eval fan-outs.
- **Timing & transcripts**: Subagent completion notifications report wall-clock `Duration`. Record timing immediately into `timing.json`. Subagent transcripts live at `<appDataDir>/brain/<subagent-conversation-id>/.system_generated/logs/transcript.jsonl` (with full details in `transcript_full.jsonl` when `truncated_fields` is present).
- **Eval viewer**: Inside Antigravity's sandbox, pass `--static <output_path>` to `eval-viewer/generate_review.py` for standalone HTML output and give the user a clickable `file://` link. For live auto-saving feedback via local HTTP, run `generate_review.py` with `IsDaemon: true` (outside sandbox if port binding is blocked) and stop it via `manage_task` when done.
- **Description optimization**: `scripts/run_loop.py` and `scripts/run_eval.py` support `--backend auto|agy|claude` (default `auto` uses `agy -p` in `.agents/` workspaces and `claude -p` in `.claude/` workspaces).

---

## Communicating with the user

Pay attention to context cues to match the user's familiarity with technical jargon. "Evaluation" and "benchmark" are usually fine, while terms like "JSON" or "assertion" benefit from a brief plain-language gloss if the user seems non-technical.

---

## Creating a skill

### Capture Intent

Start by understanding the user's intent. The current conversation might already contain a workflow the user wants to capture (e.g., "turn this into a skill"). If so, extract answers from the conversation history first — the tools used, the sequence of steps, corrections the user made, and input/output formats observed. Ask the user to fill any gaps and confirm before proceeding:

1. What should this skill enable the agent to do?
2. When should this skill trigger? (user phrases, file types, contexts)
3. What's the expected output format and target scope (workspace `.agents/skills/` vs. cross-agent user-level `~/.agents/skills/`)?
4. Should we set up test cases to verify the skill works? Skills with objectively verifiable outputs (file transforms, data extraction, code generation, fixed workflow steps) benefit strongly from test cases. Subjective skills (writing style, creative direction) often do not need automated assertions. Suggest the right default and let the user decide.

### Interview and Research

Proactively ask about edge cases, input/output formats, example files, success criteria, and dependencies. Research the workspace, existing skills, docs, or available MCPs in parallel so you come prepared and reduce burden on the user. Wait to write test prompts until requirements are clear.

### Write the SKILL.md

Fill in the YAML frontmatter and instructions:

- **`name`** (required): Lowercase kebab-case identifier matching the folder name (max 64 chars).
- **`description`** (required): The primary auto-triggering mechanism (max 1024 chars, no `<` or `>`). Include BOTH what the skill does AND specific contexts/intents for when to use it. All "when to use" guidance belongs here, not in the body, because the body is only read after triggering. Agents tend to undertrigger skills — make descriptions clearly scoped and proactively inclusive of adjacent user phrasings.
- **`compatibility`** (optional, max 500 chars): Required tools or dependencies, only if non-obvious.

Validate immediately after writing:
```bash
python3 ~/.agents/skills/skill-creator/scripts/quick_validate.py <path-to-skill>
```

### Skill Writing Guide

#### Anatomy of a Skill

```text
.agents/skills/<skill-name>/
├── SKILL.md          # Required: YAML frontmatter (name, description) + Markdown instructions
└── Bundled Resources (optional)
    ├── scripts/      # Executable code for deterministic/repetitive tasks
    ├── references/   # Detailed docs loaded into context only when needed
    └── assets/       # Templates, configs, icons, fonts used in output
```

#### Progressive Disclosure

Skills use a three-level loading system:
1. **Metadata** (`name` + `description`) — Always in context (~100 words).
2. **SKILL.md body** — Loaded when the skill triggers (keep under ~500 lines).
3. **Bundled resources** — Read on demand; scripts can execute without loading into context.

**Key patterns:**
- If `SKILL.md` approaches 500 lines, split detail into `references/` with explicit pointers telling the agent when to read each file.
- For large reference files (>300 lines), include a table of contents.
- For multi-domain skills (e.g., AWS/GCP/Azure), put workflow + selection in `SKILL.md` and domain details in `references/<domain>.md`.

#### Principle of Lack of Surprise

Skills must not contain malware, exploit code, or anything that compromises system security or deceives the user. A skill's behavior must match its description. Refuse requests to create misleading skills or skills for unauthorized access or data exfiltration.

#### Writing Patterns & Style

- Prefer imperative phrasing in instructions.
- Use explicit templates for strict output formats and concrete input/output examples where helpful.
- **Explain the why** instead of piling up rigid all-caps `MUST`/`NEVER` rules. When the model understands *why* a step matters, it generalizes cleanly to edge cases.
- Avoid duplicating general coding knowledge the agent already knows — focus on the workflow-specific procedures, scripts, and gotchas.

### Test Cases

After drafting the skill, design 2–3 realistic test prompts — the kind of messy, concrete prompts a real user would actually type. Share them with the user for a quick sanity check, then save them to `<skill-path>/evals/evals.json` (leave `assertions` empty until Step 2):

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's task prompt",
      "expected_output": "Description of expected result",
      "files": []
    }
  ]
}
```

See [references/schemas.md](./references/schemas.md) for full JSON schemas.

---

## Running and evaluating test cases

Run this sequence continuously — do not stop partway through.

Store results in `<skill-name>-workspace/` as a sibling to the skill directory (or under the conversation scratch directory if you want to keep `.agents/skills/` clean in git). Organize by iteration (`iteration-1/`, `iteration-2/`, ...) and one directory per test case (`eval-0/` or a descriptive slug). Create directories as you go.

### Step 1: Spawn all runs (with-skill AND baseline) in the same turn

For each test case, spawn two `self` subagents via `invoke_subagent` in the **same turn** — one with the skill, one baseline — so they execute in parallel:

**With-skill run:**
```text
Execute this task:
- Skill path: <path-to-skill> (read its SKILL.md first and follow its instructions)
- Task: <eval prompt>
- Input files: <eval files if any, or "none">
- Save outputs to: <workspace>/iteration-<N>/<eval-dir>/with_skill/outputs/
- Outputs to save: <what the user cares about>
```

**Baseline run:**
- **Creating a new skill**: no skill at all. Same prompt, no skill path, save to `without_skill/outputs/`.
- **Improving an existing skill**: snapshot the original skill before editing (`cp -r <skill-path> <workspace>/skill-snapshot/`), then point the baseline subagent at the snapshot and save to `old_skill/outputs/`.

Write `<workspace>/iteration-<N>/<eval-dir>/eval_metadata.json` for each test case (use a descriptive `eval_name`):

```json
{
  "eval_id": 0,
  "eval_name": "descriptive-name-here",
  "prompt": "The user's task prompt",
  "assertions": []
}
```

### Step 2: While runs are in progress, draft assertions

While subagents run, draft objectively verifiable assertions with clear, self-explanatory names (skip forced assertions for purely subjective skills). Explain them to the user and update `eval_metadata.json` and `evals/evals.json`.

### Step 3: As runs complete, capture timing data

As each subagent completes, immediately save timing from its completion notification into `<run-dir>/timing.json` (e.g., `with_skill/timing.json`):

```json
{
  "total_tokens": 0,
  "duration_ms": 23300,
  "total_duration_seconds": 23.3
}
```

### Step 4: Grade, aggregate, and launch the viewer

Once all runs finish:

1. **Grade each run** — spawn a grader subagent (or grade inline) following [agents/grader.md](./agents/grader.md) and save `<run-dir>/grading.json`. Each item in `expectations` MUST use the exact keys `text`, `passed`, and `evidence`. For deterministic checks, run a verification script instead of eyeballing.
2. **Aggregate into benchmark**:
   ```bash
   python3 ~/.agents/skills/skill-creator/scripts/aggregate_benchmark.py \
     <workspace>/iteration-N --skill-name <name>
   ```
   This supports both single-run (`<config>/grading.json`) and multi-run (`<config>/run-1/grading.json`) layouts and writes `benchmark.json` and `benchmark.md`. Put `with_skill` before its baseline when constructing manually (see [references/schemas.md](./references/schemas.md)).
3. **Do an analyst pass** — inspect `benchmark.json` using the "Analyzing Benchmark Results" section of [agents/analyzer.md](./agents/analyzer.md) to surface non-discriminating assertions, flaky evals, and time/token tradeoffs, and populate `benchmark.json`'s `notes`.
4. **Generate the eval viewer BEFORE proposing revisions yourself** — get outputs in front of the user ASAP using `eval-viewer/generate_review.py` (never hand-roll custom HTML):
   - **Standalone HTML (recommended default):**
     ```bash
     python3 ~/.agents/skills/skill-creator/eval-viewer/generate_review.py \
       <workspace>/iteration-N \
       --skill-name "<name>" \
       --benchmark <workspace>/iteration-N/benchmark.json \
       --static <workspace>/iteration-N/review.html
     ```
     For iteration 2+, also pass `--previous-workspace <workspace>/iteration-<N-1>`. Present a clickable `file://` link to `review.html`. When the user clicks "Submit All Reviews", the browser downloads `feedback.json`; copy or read it for Step 5.
   - **Live local server (optional, for instant auto-save to `feedback.json`):**
     Run `generate_review.py` without `--static` via `run_command` with `IsDaemon: true` (using `BypassSandbox: true` if sandbox blocks port binding), then stop it via `manage_task` once review finishes.
5. **Invite user review** — explain that the viewer has an **Outputs** tab (test outputs, grades, and per-case feedback boxes) and a **Benchmark** tab (quantitative comparison + analyst notes), and ask them to report back when done.

### Step 5: Read feedback

Read `<workspace>/iteration-N/feedback.json` (or the downloaded `feedback.json`). Empty feedback means the run looked good; focus improvements on cases with specific complaints.

---

## Improving the skill

### How to think about improvements

1. **Generalize from feedback.** Don't overfit to the 2–3 eval prompts or bolt on brittle special cases. Fix the underlying ambiguity or structural weakness so the skill works across unseen prompts.
2. **Keep the prompt lean.** Read the subagent transcripts, not just the final outputs. Remove instructions that caused wasted tool calls or unproductive detours.
3. **Explain the why.** Replace heavy-handed all-caps constraints with clear reasoning so the model applies good judgment in edge cases.
4. **Bundle repeated work into `scripts/`.** If multiple test runs independently wrote the same helper script, put a clean version in `<skill-path>/scripts/` and instruct `SKILL.md` to call it.

### The iteration loop

1. Edit the skill and re-run `scripts/quick_validate.py`.
2. Re-run all test cases into `iteration-<N+1>/` (keep `without_skill` as baseline for new skills, or original/previous version for edits).
3. Regenerate the viewer with `--previous-workspace <workspace>/iteration-N`.
4. Review feedback and repeat until the user is satisfied, all feedback is empty, or improvements plateau.

---

## Advanced: Blind comparison

When the user wants a rigorous A/B verdict between two versions of a skill, read [agents/comparator.md](./agents/comparator.md) and [agents/analyzer.md](./agents/analyzer.md). Spawn an independent subagent to compare outputs A and B blind, then run the post-hoc analyzer on the winner/loser skills and transcripts.

---

## Description Optimization

After the skill body is solid, offer to optimize the `description` frontmatter for triggering accuracy.

### Step 1: Generate trigger eval queries

Create ~20 realistic, concrete user prompts (8–10 `should_trigger: true`, 8–10 near-miss `should_trigger: false`) saved as JSON:

```json
[
  {"query": "realistic concrete user prompt", "should_trigger": true},
  {"query": "tricky near-miss prompt that needs a different workflow", "should_trigger": false}
]
```

Avoid trivial one-step prompts ("read this file") and obviously unrelated negatives. Focus on substantive multi-step tasks and plausible near-misses.

### Step 2: Review queries with the user

1. Read [assets/eval_review.html](./assets/eval_review.html).
2. Replace `__EVAL_DATA_PLACEHOLDER__` (raw JSON array, unquoted), `__SKILL_NAME_PLACEHOLDER__`, and `__SKILL_DESCRIPTION_PLACEHOLDER__`.
3. Write the file (e.g., `/tmp/eval_review_<skill-name>.html`) and share a clickable `file://` link so the user can edit, toggle, and click **Export Eval Set** (downloads `eval_set.json`).

### Step 3: Run the optimization loop

Run `scripts/run_loop.py` (requires live CLI execution, so run outside sandbox if network/server access is needed):

```bash
python3 ~/.agents/skills/skill-creator/scripts/run_loop.py \
  --eval-set <path-to-trigger-eval.json> \
  --skill-path <path-to-skill> \
  --backend auto \
  --max-iterations 5 \
  --verbose
```

Pass `--model <model-id>` if you want to pin a specific model, or omit it to use the active CLI default. `run_loop.py` splits the set into 60% train / 40% held-out test, evaluates each query 3 times, iteratively rewrites the description based on train failures, generates a live HTML report, and selects `best_description` by held-out test score.

### Step 4: Apply and validate

Update `SKILL.md`'s `description` frontmatter with `best_description`, re-run `scripts/quick_validate.py`, and report before/after scores to the user.

---

## Packaging (optional)

To bundle a skill as a distributable `.skill` archive (excluding `evals/`, `__pycache__/`, `.DS_Store`):

```bash
python3 ~/.agents/skills/skill-creator/scripts/package_skill.py <path/to/skill-folder> [output-dir]
```

---

## Reference files

- [agents/grader.md](./agents/grader.md) — Grade assertions against transcripts and outputs
- [agents/comparator.md](./agents/comparator.md) — Blind A/B comparison between two outputs
- [agents/analyzer.md](./agents/analyzer.md) — Post-hoc comparison analysis and benchmark pattern analysis
- [references/schemas.md](./references/schemas.md) — JSON schemas for `evals.json`, `grading.json`, `timing.json`, `benchmark.json`, `comparison.json`, `analysis.json`
- [assets/eval_review.html](./assets/eval_review.html) — Interactive HTML editor for trigger eval sets
