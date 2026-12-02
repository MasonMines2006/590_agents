"""Rebuild pivot/models.toml from OpenRouter's public model list (no key needed).

    uv run --locked python pivot/make_models_toml.py [models.json]

With a file argument it reads that saved copy of https://openrouter.ai/api/v1/models;
without one it downloads the list. The tier choices (SMOKE, PAPER) are the only hand-made
part and live below. Prices change, so re-run this before a paid batch.
"""

import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_roster as rr  # noqa: E402 (the path must be set first)

OUTPUT = Path(__file__).resolve().parent / "models.toml"
MODEL_LIST_URL = "https://openrouter.ai/api/v1/models"
MIN_CONTEXT = 16_000  # 8,192 output tokens plus the prompt must fit

# UNC deployments that exist (probed Dec 2, 2026). gpt-5.6-luna/terra already have frozen
# results from the original study, so they are listed but in no tier.
UNC_MODELS = [
    ("gpt-4o-mini", "openai", "gpt-4o", "4o-mini", 128000, ["smoke", "paper", "all"], ""),
    ("gpt-4o", "openai", "gpt-4o", "4o", 128000, ["paper", "all"], ""),
    ("gpt-4.1", "openai", "gpt-4.1", "4.1", 1047576, ["paper", "all"], ""),
    ("gpt-4.1-mini", "openai", "gpt-4.1", "4.1-mini", 1047576, ["all"], ""),
    ("gpt-4.1-nano", "openai", "gpt-4.1", "4.1-nano", 1047576, ["all"], ""),
    ("o1", "openai", "o-series", "o1", 200000, ["all"], "reasoning model"),
    ("o3-mini", "openai", "o-series", "o3-mini", 200000, ["paper", "all"], "reasoning model"),
    ("gpt-5-nano", "openai", "gpt-5", "5-nano", 400000, ["paper", "all"], "reasoning model"),
    ("gpt-5-mini", "openai", "gpt-5", "5-mini", 400000, ["paper", "all"], "reasoning model"),
    ("gpt-5", "openai", "gpt-5", "5", 400000, ["all"], "reasoning model"),
    ("gpt-5.1", "openai", "gpt-5", "5.1", 400000, ["all"], "reasoning model"),
    ("gpt-5.2", "openai", "gpt-5", "5.2", 400000, ["paper", "all"], "reasoning model"),
    ("gpt-5.4", "openai", "gpt-5", "5.4", 1050000, ["all"], "reasoning model"),
    ("gpt-5.4-mini", "openai", "gpt-5", "5.4-mini", 400000, ["all"], "reasoning model"),
    ("gpt-5.4-nano", "openai", "gpt-5", "5.4-nano", 400000, ["all"], "reasoning model"),
    ("gpt-5.5", "openai", "gpt-5", "5.5", 1050000, ["paper", "all"], "reasoning model"),
    ("gpt-5.6-sol", "openai", "gpt-5.6", "5.6-sol", 1050000, ["all"], "reasoning model"),
    ("gpt-6.1-sol", "openai", "gpt-6", "6.1-sol", 1050000, ["all"], "found by probing"),
    ("gpt-5.6-luna", "openai", "gpt-5.6", "5.6-luna", 1050000, [], "frozen results exist"),
    ("gpt-5.6-terra", "openai", "gpt-5.6", "5.6-terra", 1050000, [], "frozen results exist"),
]

SMOKE = {
    "openai/gpt-oss-20b", "anthropic/claude-haiku-5.5", "qwen/qwen3.5-9b",
    "meta-llama/llama-3.1-8b-instruct", "google/gemma-4-26b-a4b-it",
    "mistralai/mistral-small-3.2-24b-instruct", "deepseek/deepseek-v4-flash",
    "x-ai/grok-4.20", "amazon/nova-micro-v1", "cohere/command-r7b-12-2024",
    "z-ai/glm-4.7-flash", "ibm-granite/granite-4.2-8b", "nvidia/nemotron-3-nano-30b-a3b",
    "moonshotai/kimi-k2.5", "minimax/minimax-m3.1-flash", "liquid/lfm-2.5-24b-a2b",
}  # fmt: skip

PAPER = {
    "openai/gpt-3.5-turbo-16k", "openai/o3", "openai/gpt-oss-20b", "openai/gpt-oss-120b",
    "anthropic/claude-haiku-4.5", "anthropic/claude-haiku-5.5", "anthropic/claude-sonnet-4.5",
    "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5",
    "qwen/qwen-2.5-72b-instruct", "qwen/qwen3-32b", "qwen/qwen3.5-9b",
    "qwen/qwen3-235b-a22b-2507", "x-ai/grok-4.20",
    "meta-llama/llama-3.1-8b-instruct", "meta-llama/llama-3.3-70b-instruct",
    "meta-llama/llama-4-maverick", "google/gemma-4-31b-it", "google/gemma-3-12b-it",
    "google/gemini-3.5-flash-lite", "mistralai/ministral-8b-2512",
    "mistralai/mistral-small-3.2-24b-instruct", "mistralai/mistral-large-2512",
    "deepseek/deepseek-chat-v3-0324", "deepseek/deepseek-v4-flash",
    "cohere/command-r7b-12-2024", "moonshotai/kimi-k2.5", "z-ai/glm-4.7-flash",
}  # fmt: skip


def family_line_generation(model_id: str) -> tuple[str, str, str]:
    """(family, line, generation) guessed from the id; good enough to group and sort."""
    author, _, slug = model_id.partition("/")
    slug = slug.removesuffix(":free")
    if author == "openai":
        if slug.startswith("gpt-oss"):
            return "openai", "gpt-oss", "oss"
        if match := re.match(r"gpt-(3\.5|4o|4\.1|4|5|6)(\.\d+)?", slug):
            major = match.group(1)
            line = {"3.5": "gpt-3.5", "4o": "gpt-4o", "4.1": "gpt-4.1", "4": "gpt-4"}.get(
                major, f"gpt-{major}"
            )
            return "openai", line, slug.removeprefix("gpt-")
        if re.match(r"o\d", slug):
            return "openai", "o-series", slug
        return "openai", slug, slug
    if author == "anthropic":
        match = re.match(r"claude-(\w+)-([\d.]+)", slug)
        return ("anthropic", match.group(1), match.group(2)) if match else ("anthropic", slug, "")
    if author == "qwen":
        match = re.search(r"qwen-?(\d+(?:\.\d+)?)", slug)
        return "qwen", "qwen", match.group(1) if match else "plus"
    if author == "x-ai":
        match = re.search(r"grok-([\d.]+)", slug)
        return "grok", "grok", match.group(1) if match else ""
    if author in ("meta-llama", "meta"):
        match = re.search(r"llama-([\d.]+)", slug)
        return "meta", "llama" if match else "muse", match.group(1) if match else ""
    if author == "google":
        match = re.search(r"(gemini|gemma)-?([\d.]+)", slug)
        return ("google", match.group(1), match.group(2)) if match else ("google", slug, "")
    if author == "deepseek":
        match = re.search(r"(v\d+(?:\.\d+)?|r1)", slug)
        return "deepseek", "deepseek", match.group(1) if match else ""
    family = {"z-ai": "glm", "mistralai": "mistral", "moonshotai": "kimi"}.get(author, author)
    return family, slug, ""


def skip_reason(model: dict[str, object]) -> str | None:
    """Why a listed model is not a candidate at all (not worth an entry of its own)."""
    model_id = str(model["id"])
    outputs = model["architecture"]["output_modalities"]  # type: ignore[index]
    if model_id.startswith("~"):
        return "alias"
    if model_id.endswith(":batch"):
        return "batch"
    if float(model["pricing"]["prompt"]) < 0:  # type: ignore[index]
        return "router"
    if outputs != ["text"]:
        return "not text-only output"
    if "audio" in model_id or "safeguard" in model_id:
        return "not a chat model"
    return None


def toml_string(text: str) -> str:
    return json.dumps(text)


def cost_fields(price_in: float, price_out: float) -> tuple[float, float]:
    probe = rr.Model("", "", "", "", "", False, 0, price_in, price_out, ())
    return rr.run_cost(probe, 20, 1), rr.run_cost(probe, 20, 3)


def main() -> None:
    if len(sys.argv) > 1:
        raw = json.loads(Path(sys.argv[1]).read_text())
    else:
        with urllib.request.urlopen(MODEL_LIST_URL, timeout=60) as response:  # noqa: S310
            raw = json.load(response)
    listed: list[dict[str, object]] = raw["data"]

    rows: list[tuple[str, str, str, dict[str, object]]] = []
    small_context: list[str] = []
    no_tools: list[str] = []
    skipped = {
        "alias": 0,
        "batch": 0,
        "router": 0,
        "not text-only output": 0,
        "not a chat model": 0,
    }
    for model in listed:
        reason = skip_reason(model)
        if reason is not None:
            skipped[reason] += 1
            continue
        model_id = str(model["id"])
        if "tools" not in model["supported_parameters"]:  # type: ignore[operator]
            no_tools.append(model_id)
        elif int(model["context_length"]) < MIN_CONTEXT:  # type: ignore[call-overload]
            small_context.append(model_id)
        else:
            family, line, generation = family_line_generation(model_id)
            rows.append((family, line, generation, model))
    rows.sort(key=lambda row: (row[0], row[1], row[2], str(row[3]["id"])))

    out = [
        f"# Models for the PIVOT multi-model study. Generated {date.today()} by",
        "# pivot/make_models_toml.py from OpenRouter's public list; do not hand-edit prices.",
        "# Costs: dollars at list price, no cache discount, using the per-run token basis in",
        "# pivot/MULTI_MODEL.md. dev_cost = 80 runs (20 tasks x 4 arms x 1 trial);",
        "# matrix_cost = 240 runs (x 3 trials). Reasoning-heavy models can cost up to ~2x more.",
        "# tiers: smoke (dev pass, one cheap model per family), paper (full held-out matrix),",
        "# all (everything that supports tool calling). pivot/run_roster.py reads this file.",
        "",
        "# --- UNC Azure deployments: free to you (UNC pays), subject to UNC quota -------------",
        "# Probed Dec 2, 2026 with a request rejected before the model runs.",
        "",
    ]
    for spec, family, line, generation, context, tiers, note in UNC_MODELS:
        out += [
            "[[unc]]",
            f"spec = {toml_string(spec)}",
            f"family = {toml_string(family)}",
            f"line = {toml_string(line)}",
            f"generation = {toml_string(generation)}",
            f"context = {context}",
            "price_in = 0.0",
            "price_out = 0.0",
            "dev_cost = 0.0",
            "matrix_cost = 0.0",
            f"tiers = {json.dumps(tiers)}",
            f"note = {toml_string(note)}",
            "",
        ]
    out += ["# --- OpenRouter models with tool calling (one OPENROUTER_API_KEY) ----------", ""]
    for family, line, generation, model in rows:
        model_id = str(model["id"])
        price_in = round(float(model["pricing"]["prompt"]) * 1e6, 4)  # type: ignore[index]
        price_out = round(float(model["pricing"]["completion"]) * 1e6, 4)  # type: ignore[index]
        dev, matrix = cost_fields(price_in, price_out)
        tiers = ["all"]
        if model_id in PAPER:
            tiers.insert(0, "paper")
        if model_id in SMOKE:
            tiers.insert(0, "smoke")
        out += [
            "[[model]]",
            f"spec = {toml_string('openrouter/' + model_id)}",
            f"family = {toml_string(family)}",
            f"line = {toml_string(line)}",
            f"generation = {toml_string(generation)}",
            f"context = {int(model['context_length'])}",  # type: ignore[call-overload]
            f"price_in = {price_in}",
            f"price_out = {price_out}",
            f"dev_cost = {dev:.2f}",
            f"matrix_cost = {matrix:.2f}",
            f"tiers = {json.dumps(tiers)}",
            "",
        ]
    out += ["# --- Excluded ------------------------------------------------------------------", ""]
    out += [
        f"# Also left out without an entry: {skipped['alias']} '~' alias ids (duplicates of a",
        f"# named model), {skipped['batch']} ':batch' variants (asynchronous batch pricing, not",
        f"# interactive), {skipped['router']} routers (price varies),",
        f"# {skipped['not text-only output']} image/video/audio-output models,",
        f"# {skipped['not a chat model']} audio or safeguard models.",
        "",
    ]
    for model_id in sorted(no_tools):
        out += [
            "[[excluded]]",
            f"spec = {toml_string('openrouter/' + model_id)}",
            'reason = "no tool calling (OpenRouter lists no tools parameter)"',
            "",
        ]
    for model_id in sorted(small_context):
        out += [
            "[[excluded]]",
            f"spec = {toml_string('openrouter/' + model_id)}",
            f'reason = "context under {MIN_CONTEXT:,} tokens: output cap plus prompt do not fit"',
            "",
        ]
    OUTPUT.write_text("\n".join(out))
    print(f"wrote {OUTPUT}: {len(rows)} models, {len(no_tools) + len(small_context)} excluded")


if __name__ == "__main__":
    main()
