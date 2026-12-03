# Smoke tier, dev pass: results (EXPLORATORY)

Run Dec 2–3, 2026 with `pivot/run_roster.py smoke`. 20 dev questions per setup, 1 trial (2 for models that were
partly run twice), the four PIVOT setups, original prompts (no close-the-gap fixes). Accuracy is the share of
graded runs scored correct. "No submit" = tool-setup runs that ended without `submit_answer` (turn limit,
error, incomplete reply), which usually means the model could not drive the tool loop, not that it got the physics wrong.

| Model | Memory only (A0) | + Python (A1) | + Steam tables (A2) | + Steam tool (B) | B − A1 | B no-submit |
|---|---|---|---|---|---|---|
| qwen/qwen3.5-9b | 55% | 55% | 60% | **100%** | +45 | 0/20 |
| deepseek/deepseek-v4-flash | 50% | 40% | 60% | **100%** | +60 | 0/20 |
| anthropic/claude-haiku-5.5 | 75% | 72% | 90% | **98%** | +26 | 0/40 |
| z-ai/glm-4.7-flash | 21% | 40% | 37% | **95%** | +55 | 0/19 |
| liquid/lfm-2.5-24b-a2b | 45% | 35% | 30% | **90%** | +55 | 1/20 |
| minimax/minimax-m3.1-flash | 55% | 60% | 90% | **90%** | +30 | 1/20 |
| ibm-granite/granite-4.2-8b | 0% | 15% | 45% | 65% | +50 | 16/20 |
| x-ai/grok-4.20 | 25% | 45% | 40% | 65% | +20 | 5/20 |
| nvidia/nemotron-3-nano-30b-a3b | 10% | 10% | 30% | 60% | +50 | 8/20 |
| mistralai/mistral-small-3.2-24b-instruct | 10% | 15% | 25% | 50% | +35 | 0/20 |
| openai/gpt-oss-20b | 20% | 25% | 30% | 50% | +25 | 7/20 |
| moonshotai/kimi-k2.5 | 30% | 10% | 30% | 45% | +35 | 0/20 |
| gpt-4o-mini (UNC) | 15% | 10% | 0% | 40% | +30 | 1/20 |
| google/gemma-4-26b-a4b-it | 5% | 0% | 5% | 30% | +30 | 14/20 |
| amazon/nova-micro-v1 | 0% | 8% | 5% | 18% | +10 | 4/40 |
| meta-llama/llama-3.1-8b-instruct | 0% | 0% | 0% | 0% | +0 | 8/20 |
| cohere/command-r7b-12-2024 | 3% | 0% | 0% | 0% | +0 | 17/20 |

**Reading it.** The tool raised accuracy for 15 of 17 models, often by 30–60 points; the two that didn't move
(Llama 3.1 8B, Command R7B) mostly never submitted. Six models reached 90–100% with the tool. Several low B scores
(Granite, Gemma, Nemotron, gpt-oss-20b, Grok) have many no-submits, so they measure tool-calling compatibility with
this harness as much as physics; check their trajectories before drawing conclusions. One trial on 20 questions
gives intervals of roughly ±20 points; this tier picks models for the paper tier, it is not a result.

**Cost.** OpenRouter usage after the run: $4.39 total (the tier was estimated at $1.62; reasoning models were
chattier than the estimate assumed). Key limit $10, $5.61 left.
