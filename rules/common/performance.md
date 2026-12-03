# Performance Optimization

## Model Selection Strategy

**Name a model by its alias, never by its version number.** The CLI resolves an
alias to the newest model of that tier, so the rule stays true when a model is
released or retired. `/model` shows what each alias resolves to in the session.

**`haiku`** (fast and cheap):
- Lightweight agents with frequent invocation
- Worker agents in multi-agent systems
- Simple, well-scoped tasks

**`sonnet`** (daily coding):
- Main development work
- Orchestrating multi-agent workflows
- Complex coding tasks

**`opus`** (complex reasoning):
- Complex architectural decisions
- Research and analysis tasks

**`fable`** (hardest and longest-running tasks):
- Long-horizon agentic work
- Problems the other tiers did not solve

In an agent's frontmatter, `model:` takes one of these aliases. A pinned model ID
there breaks silently on the day the model is retired.

Dated record, 02/12/2026. Until today this section named Haiku 4.5, Sonnet 4.6
and Opus 4.5 — two model families behind. Opus 4.5 is scheduled for retirement
on the Claude API on 22/01/2027, and Sonnet 4.5 was retired on 30/11/2026. On
the Anthropic API the aliases resolved today to Haiku 5.5, Sonnet 5.5 and
Opus 5.5 (source: https://code.claude.com/docs/en/model-config); other providers
resolve some of them to earlier models. That sentence ages; `/model` does not.

## Context Window Management

Avoid last 20% of context window for:
- Large-scale refactoring
- Feature implementation spanning multiple files
- Debugging complex interactions

Lower context sensitivity tasks:
- Single-file edits
- Independent utility creation
- Documentation updates
- Simple bug fixes

## Reasoning Effort + Plan Mode

Current models use adaptive reasoning: the model decides how much to think at
each step, within an **effort level**. The level is the control, not a token
budget.

- **Levels**: `low`, `medium`, `high`, `xhigh`, `max`; which ones exist depends
  on the model
- **Session**: `/effort`, or `--effort` at launch
- **Environment**: `CLAUDE_CODE_EFFORT_LEVEL`
- **Per skill or subagent**: `effort:` in the frontmatter
- **Cap**: `maxEffortLevel` in settings limits every source above

`MAX_THINKING_TOKENS` and `alwaysThinkingEnabled: false` no longer do what this
file said until 02/12/2026. On the models that always think (Opus 5.5,
Sonnet 5.5, Haiku 5.5 and the Fable models) thinking cannot be turned off, and
on adaptive-reasoning models a positive `MAX_THINKING_TOKENS` value is ignored
(source: https://code.claude.com/docs/en/env-vars).

For complex tasks requiring deep reasoning:
1. Raise the effort level for that task instead of for the whole session
2. Enable **Plan Mode** for structured approach
3. Use multiple critique rounds for thorough analysis
4. Use split role sub-agents for diverse perspectives

## Build Troubleshooting

If build fails:
1. Use **build-error-resolver** agent
2. Analyze error messages
3. Fix incrementally
4. Verify after each fix
