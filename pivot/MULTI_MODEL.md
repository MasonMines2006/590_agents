# PIVOT on many model families (groundwork for the NURETH-22 paper)

Branch `pivot/multi-provider`. Nothing here changes the frozen results (`pivot-final-*`,
`pivot-primary-results`, `pivot/results/`). The UNC Azure path sends the same requests
as before; a test checks this (`test_unc_responses_history_is_unchanged`).

## How it works

```
--model spec ──► model_providers.provider_for_model()
                   │
   gpt-5.6-luna ───┼──► UNCOpenAISettings ──► ResponsesConversation  (unchanged; reasoning replay)
   anthropic/... ──┼──► AnthropicSettings ──► AnthropicConversation  (Messages API)
   openrouter/...  │
   groq/...        ├──► ChatCompletionsSettings ──► ChatConversation (Chat Completions)
   together/...    │
   ollama/...      │
   local/... ──────┘
                                      │ each returns the same ModelTurn:
                                      ▼ text, tool_calls, status, tokens
                       agent.py model_tool_loop  (same arms, prompt, turn limit, nudge,
                                                  submit_answer, status checks)
```

| What | Responses (UNC) | Anthropic Messages | Chat Completions |
|---|---|---|---|
| system prompt | `instructions` | `system` | first `system` message |
| tool call | `function_call` item | `tool_use` block | `message.tool_calls` |
| tool result | `function_call_output` | `tool_result` in next user turn | `role: tool` message |
| one call per reply | `parallel_tool_calls=False` | `disable_parallel_tool_use` | `parallel_tool_calls=False` (not sent to Ollama) |
| cut off ("incomplete") | `status=incomplete` | `stop_reason=max_tokens` | `finish_reason=length` |
| refused | `status=failed` | `stop_reason=refusal` | `finish_reason=content_filter` |
| reasoning | encrypted, replayed | thinking blocks sent back as the API requires | not sent back |
| tokens recorded | input (incl. cached), cached, output | input + cache reads + cache writes, cache reads, output | prompt, cached, completion |

Every provider: 8,192 output tokens per reply, 15 turns, one "please submit" nudge, the
600 s run limit. Differences you should report in the paper:

- **API timeout.** UNC keeps its 30 s per call (needed to keep old runs comparable). The
  new providers get 120 s, because a timeout is scored as a failure. No automatic retries
  anywhere, so 429s still surface as errors and the runners handle them.
- **Thinking.** Claude Opus 5.5 / Sonnet 5.5 / Haiku 5.5 think by default (adaptive, effort
  left at each model's default). Thinking tokens count against the 8,192 cap, as GPT-5.6's
  reasoning does. Open reasoning models (gpt-oss, Qwen3, DeepSeek) reason within their reply.
- **OpenRouter routing.** OpenRouter may serve one model from several hosts (different
  quantization). Note it as a limitation, or pin hosts later via provider settings.
- **Ollama context.** Ollama's default context window is small. Start the server with
  `OLLAMA_CONTEXT_LENGTH=32768 ollama serve`, or A2 (about 12k input tokens per run) is
  silently truncated.

Keys only come from environment variables (`.env`, loaded by `--env-file` or Harbor's
`env_file`). They are never printed, are kept out of `repr()`, are removed from the
agent's shell (any variable whose name contains `API_KEY` or ends in `_AUTH_TOKEN`), and
are blanked out of tool output. Base URLs are fixed in code, except Ollama and `local/`,
which must be https, or http to `localhost` / `host.docker.internal`.

## Supported providers

| Spec | Example | Env vars | Free? |
|---|---|---|---|
| `<deployment>` or `openai/<deployment>` | `gpt-5.6-luna` | `OPENAI_API_KEY` (UNC) | UNC quota |
| `anthropic/<model>` | `anthropic/claude-haiku-5-5` | `ANTHROPIC_API_KEY` | no (pay as you go) |
| `openrouter/<org>/<model>` | `openrouter/qwen/qwen3-32b` | `OPENROUTER_API_KEY` | `:free` models, see below |
| `groq/<model>` | `groq/openai/gpt-oss-20b` | `GROQ_API_KEY` | free tier, see below |
| `together/<org>/<model>` | `together/openai/gpt-oss-20b` | `TOGETHER_API_KEY` | no |
| `ollama/<model:tag>` | `ollama/qwen3:8b` | `OLLAMA_BASE_URL` (optional) | yes, runs on your machine |
| `local/<model>` | `local/Qwen3-32B` | `LOCAL_OPENAI_BASE_URL`, optional `LOCAL_OPENAI_API_KEY` | yes (vLLM, LM Studio) |

Anthropic model IDs use dashes (`claude-sonnet-5-5`); OpenRouter's use dots
(`anthropic/claude-sonnet-5.5`). Use the Anthropic API directly for Claude.

### Free options and their limits (checked Dec 2, 2026; they change, re-check)

- **Ollama (local):** free and private, but this laptop (16 GB, Intel, no GPU) is far too
  slow: an 8B model on CPU needs minutes per reply and would hit the 300 s Harbor timeout.
  Use it to check wiring with a 1-4B model, or on a GPU machine.
  Inside Harbor, set `OLLAMA_BASE_URL=http://host.docker.internal:11434/v1` in `.env`.
- **OpenRouter `:free` models:** 20 requests/minute; **50 requests/day** until you have
  bought 10 credits in total, then 1,000/day. One held-out matrix is about 690 model calls
  (60 runs per arm × 1.0 / 1.5 / 5.7 / 3.3 calls for A0 / A1 / A2 / B), so 50/day means
  two weeks per model; 1,000/day is one matrix a day. Tool-capable free models right now
  include `google/gemma-4-31b-it:free` and `google/gemma-4-26b-a4b-it:free`.
- **Groq:** its docs list base limits per model, e.g. `openai/gpt-oss-20b` and
  `openai/gpt-oss-120b` at 30 requests/min, 1,000 requests/day, **8,000 tokens/min,
  200,000 tokens/day**. A matrix is about 1.3M tokens, so about 7 days per model at the
  daily cap. Check the limits page in your Groq console for your plan's exact numbers.
- Free tiers will 429 often. `run_final.py` cools down and retries the trial (a 429 is
  infrastructure under the Dec 1 amendment), so free runs are slow but valid. For the
  paper, a few dollars of paid usage (table below) is the practical route.

## Cost of one held-out matrix per model

Basis: the mean tokens per run in `pivot/results/final_summary.json`, averaged over
gpt-5.6-luna and gpt-5.6-terra:

| Arm | input tokens / run | of which cached | output tokens / run |
|---|---|---|---|
| A0 | 667 | 0 | 814 |
| A1 | 1,758 | 350 | 1,073 |
| A2 | 11,603 | 7,206 | 556 |
| B | 5,372 | 2,585 | 230 |
| **240 runs (60 per arm)** | **1.16M** | 0.61M | **0.16M** |

Cost = 1.164M × input price + 0.160M × output price, with **no** cache discount (worst
case). Other models' token use will differ, mostly in output: talkative reasoning models
can use several times more, so the last column triples the output. Prices are list prices
per million tokens (Anthropic's price list; OpenRouter's public model list, Dec 2, 2026;
Groq's model page).

| Model spec | $/M in / out | One matrix | Output ×3 |
|---|---|---|---|
| `anthropic/claude-haiku-5-5` | 0.10 / 0.50 | $0.20 | $0.36 |
| `anthropic/claude-sonnet-5-5` | 2 / 10 | $3.93 | $7.14 |
| `anthropic/claude-opus-5-5` | 4 / 20 | $7.86 | $14.28 |
| `openrouter/openai/gpt-oss-20b` | 0.17 / 0.36 | $0.26 | $0.37 |
| `openrouter/openai/gpt-oss-120b` | 0.03 / 0.19 | $0.06 | $0.12 |
| `groq/openai/gpt-oss-20b` | 0.17 / 0.36 | $0.26 | $0.37 |
| `groq/openai/gpt-oss-120b` | 0.33 / 0.71 | $0.50 | $0.73 |
| `openrouter/qwen/qwen3.5-9b` | 0.085 / 0.125 | $0.12 | $0.16 |
| `openrouter/qwen/qwen3-32b` | 0.08 / 0.28 | $0.14 | $0.23 |
| `openrouter/qwen/qwen3-235b-a22b-2507` | 0.14 / 0.80 | $0.29 | $0.55 |
| `openrouter/meta-llama/llama-3.1-8b-instruct` | 0.05 / 0.08 | $0.07 | $0.10 |
| `openrouter/meta-llama/llama-3.3-70b-instruct` | 0.59 / 0.79 | $0.81 | $1.07 |
| `openrouter/google/gemma-4-31b-it` | 0.20 / 0.40 | $0.30 | $0.43 |
| `openrouter/mistralai/ministral-8b-2512` | 0.15 / 0.15 | $0.20 | $0.25 |
| `openrouter/mistralai/mistral-small-3.2-24b-instruct` | 0.075 / 0.20 | $0.12 | $0.18 |
| `openrouter/deepseek/deepseek-v4-flash` | 0.12 / 0.17 | $0.17 | $0.22 |
| `ollama/...` | local | $0 | $0 |

The dev pass below (20 dev tasks × 4 arms × 1 trial = 80 runs) costs about a third of one
matrix.

## Model list, tiers and the roster runner

`pivot/models.toml` lists every model with tool calling that OpenRouter offered on Dec 2,
2026 (285 models, 10 of them `:free`), each with family, line, generation, context,
price per million tokens, and the cost of one dev pass (80 runs) and one held-out matrix
(240 runs). A `[[unc]]` section lists the UNC deployments (free to you), and `[[excluded]]`
lists 43 models without tool calling or with a context window under 16k (for example
`openai/gpt-4`, `openai/gpt-3.5-turbo-0613`, `microsoft/phi-4`, `google/gemma-3-4b-it`,
`meta-llama/llama-3.2-3b-instruct`, the Perplexity Sonar models). `:batch` variants,
`~` aliases, routers and image/audio models are left out. Claude 3 and Llama 3.2 are no
longer on OpenRouter's tool-capable list. Rebuild with
`uv run --locked python pivot/make_models_toml.py` (downloads the public list) when prices
change.

```bash
uv run --locked python pivot/run_roster.py smoke --dry-run   # prints the plan and cost only
uv run --locked python pivot/run_roster.py smoke             # asks "yes" before paid models
uv run --locked python pivot/run_roster.py paper --stage final --freeze-tag pivot-multi-v1
```

It runs `run_matrix.sh` (dev) or `run_final.py` (final) for each model, skips models whose
dev pass is complete (same check as `plan_missing.py`), checks the keys exist (never prints
them), and needs no confirmation for UNC or `:free` models. A model that hits a rate limit
is reported and the next one starts. `--yes` skips the question (only for unattended runs).

| Tier | Models | Stage | Estimated cost |
|---|---|---|---|
| `smoke` | 17: one cheap model per family (gpt-4o-mini on UNC, gpt-oss-20b, Claude Haiku 5.5, Qwen3.5-9B, Llama 3.1 8B, Gemma 4 26B, Mistral Small 3.2, DeepSeek V4 Flash, Grok 4.20, Nova Micro, Command R7B, GLM 4.7 Flash, Granite 4.2, Nemotron 3 Nano, Kimi K2.5, MiniMax M3.1 Flash, LFM 2.5) | dev pass, 80 runs each | **$1.62** (about $4.87 if you ran a full matrix on them) |
| `paper` | 36: 8 UNC (gpt-4o-mini, gpt-4o, gpt-4.1, o3-mini, gpt-5-nano, gpt-5-mini, gpt-5.2, gpt-5.5) + 28 paid, spanning GPT-3.5 to o3 and gpt-oss, Claude Haiku 4.5/5.5, Sonnet 4.5/5.5, Opus 5.5, Qwen 2.5/3/3.5, Llama 3.1/3.3/4, Gemma 3/4, Gemini 3.5, Mistral 8B/24B/Large, DeepSeek V3/V4, Grok, Cohere, Kimi, GLM | dev pass | **$12.18** |
| `paper` | same 36 | full held-out matrix, 240 runs each | **$36.53** (Claude Opus 5.5 $7.86, GPT-3.5 16k $4.13, Sonnet 4.5 $5.90, o3 $3.61 are the big ones) |
| `all` | 303: every tool-capable model (275 paid), 41 families | dev pass | **$300** |
| `all` | same | full matrix | **$900** (the `-pro` models alone, e.g. gpt-5.4-pro, are about $64 each) |

All costs are list prices without cache discount; reasoning-heavy models can cost up to
about twice as much. Do the `smoke` tier first: it shows which models cannot call tools
properly (`no_submission`) before you pay for the matrix. Paper models that show up as
broken in smoke can be swapped in `models.toml` (edit the `tiers` list).

### What UNC offers (probed Dec 2, 2026)

A request with `max_output_tokens=1` is rejected before any model runs, so it reveals
whether a deployment exists without spending tokens.

- Exist (20): gpt-4o, gpt-4o-mini, gpt-4.1, gpt-4.1-mini, gpt-4.1-nano, o1, o3-mini, gpt-5,
  gpt-5-mini, gpt-5-nano, gpt-5.1, gpt-5.2, gpt-5.4, gpt-5.4-mini, gpt-5.4-nano, gpt-5.5,
  gpt-5.6-sol, gpt-5.6-luna, gpt-5.6-terra, gpt-6.1-sol (luna and terra have frozen results).
- Absent: gpt-35-turbo, gpt-3.5-turbo, gpt-4, gpt-4-turbo, gpt-4.5-preview, gpt-5-chat,
  gpt-5-codex, gpt-5.1-codex, gpt-5.1-mini, gpt-5.2-mini, gpt-5.3, gpt-5.6-mini, o3, gpt-6,
  gpt-6.1, gpt-6-terra, gpt-6.1-terra, gpt-6-luna-pro, gpt-6.1-luna, gpt-6.1-luna-mini,
  gpt-6.2-luna, codex-mini, gpt-4o-2024-11-20.
- Unclear: o1-mini and o4-mini answer `BadRequestForDependentService` (probably deployed but
  broken upstream); not in models.toml.

Non-reasoning deployments accept the request the agent sends (`include=
["reasoning.encrypted_content"]`; checked for gpt-4o-mini and gpt-4.1), so the UNC path
needed no change. One live smoke run (`pivot_b`, one dev question, gpt-4o-mini) finished
normally: 9 model calls, answer submitted, about 13k input and 0.4k output tokens.

## Keys you need

One **OpenRouter** key (`OPENROUTER_API_KEY` in the main checkout's `.env`) covers OpenAI,
Anthropic, Qwen, Grok, Llama, Gemma, Mistral, DeepSeek, Cohere and the rest of the paid
list; the roster uses OpenRouter for everything outside UNC. Add credits (the estimates
above, plus margin) and buy at least 10 credits once to lift the `:free` limit to 1,000
requests/day. The UNC key you already have covers the UNC models. An Anthropic key is
optional (`anthropic/...` specs); note that Claude through OpenRouter is not byte-identical
to the direct API (different default thinking behaviour), so say which you used.

## Earlier first list (superseded by the tiers above)

Spread across families and sizes; all support tool calling. About $6 for all ten held-out
matrices at the table's prices (Sonnet is most of it).

| Size | Model spec | Family |
|---|---|---|
| small | `openrouter/meta-llama/llama-3.1-8b-instruct` | Meta Llama |
| small | `openrouter/qwen/qwen3.5-9b` | Qwen |
| small | `openrouter/openai/gpt-oss-20b` (21B MoE, 3.6B active) | OpenAI open-weight |
| small | `anthropic/claude-haiku-5-5` | Claude |
| medium | `openrouter/mistralai/mistral-small-3.2-24b-instruct` | Mistral |
| medium | `openrouter/google/gemma-4-31b-it` | Gemma |
| large | `openrouter/openai/gpt-oss-120b` | OpenAI open-weight |
| large | `openrouter/qwen/qwen3-235b-a22b-2507` | Qwen |
| large | `openrouter/deepseek/deepseek-v4-flash` | DeepSeek |
| large | `anthropic/claude-sonnet-5-5` | Claude |

Optional: `openrouter/meta-llama/llama-3.3-70b-instruct` (a dense 70B), and
`anthropic/claude-opus-5-5` (about $8-14) as a ceiling. Run a model's dev pass first:
some open models write tool calls as plain text, which shows up as `no_submission`.

## Commands

Run from a checkout of `pivot/multi-provider` (its own `pivot/jobs/`, so the old
`STOPPED-final.txt` does not block anything). Needs Docker, `uv`, and the two sibling
repos, as for the original runs. Put the keys in `.env` (see `.env.example`).

1. One-question smoke test, no Docker (arm B, one dev question, one model call loop):

```bash
uv sync --locked
```
```bash
uv run --locked agents590 pivot_b --env-file .env --model anthropic/claude-haiku-5-5 \
  --cwd "$(mktemp -d)" \
  -i "$(cat ../nureth22-gfe-variants/exports/harbor/pivot-dev-p2778-s22-v0/instruction.md)"
```

2. The same question through Harbor (graded):

```bash
TASKS="pivot-dev-p2778-s22-v0" TRIALS=1 CONCURRENCY=1 \
  pivot/run_arms.sh dev anthropic/claude-haiku-5-5 pivot_b
```

3. Dev pass for one model: the 20-task dev subset, all four arms, one trial each.

```bash
TASKS="$(grep -v '^#' pivot/dev_subset.txt | cut -d' ' -f1 | tr '\n' ' ')" \
  TRIALS=1 CONCURRENCY=2 \
  pivot/run_matrix.sh dev openrouter/qwen/qwen3-32b pivot_a0 pivot_a1 pivot_a2 pivot_b
```
```bash
mkdir -p pivot/multi_results
```
```bash
python3 pivot/analyze_pivot.py dev --out pivot/multi_results
```

Always pass `--out pivot/multi_results`: the default output folder is `pivot/results/`,
which holds the frozen two-model results and must not be overwritten.

4. Freeze, then the held-out matrix (20 tasks × 4 arms × 3 trials = 240 runs per model).
Commit everything first; the runner refuses the final set unless the code matches the tag.

```bash
git tag pivot-multi-v1
```
```bash
FREEZE_TAG=pivot-multi-v1 AMENDED_TAG=pivot-multi-v1 python3 pivot/run_final.py --trials 3 \
  "openrouter/qwen/qwen3-32b pivot_a0" "openrouter/qwen/qwen3-32b pivot_a1" \
  "openrouter/qwen/qwen3-32b pivot_a2" "openrouter/qwen/qwen3-32b pivot_b"
```
```bash
python3 pivot/analyze_pivot.py final --out pivot/multi_results --expected-trials 240
```

`--expected-trials` is 240 × the number of models in `pivot/jobs/` (scores stay hidden
until every planned trial is graded; the default 480 belongs to the frozen run).
`run_final.py` runs balanced rounds and cools down on 429s; with free tiers expect long
cooldowns. Job folders replace `/` and `:` in the spec with `_`
(`final-pivot_b-openrouter_qwen_qwen3-32b-…`); the analysis reads the model from Harbor's
config, so it keeps the full spec. `analyze_pivot.py` reads every job in this checkout's
`pivot/jobs/`, which is why the multi-model runs belong in their own checkout.

## What was tested

- Unit tests with mocked clients for both translation layers (`tests/test_conversations.py`),
  the spec parser (`tests/test_model_providers.py`) and whole runs of arms A0 and B on fake
  Anthropic and Chat Completions models (`tests/test_multi_provider_agent.py`). No test
  makes a live call. All earlier tests pass unchanged.
- Live: no Anthropic, OpenRouter, Groq or Together key was set, and the local Ollama server
  had no model pulled, so no live model run was made. A request to the running Ollama server
  reached `/v1/chat/completions` and came back "model not found", which checks the wiring.
