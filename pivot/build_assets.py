"""Fill the writeup (docs/index.html) and the deck (docs/slides/index.html) with real results.

    python3 pivot/build_assets.py                      # after analyze_pivot.py
    python3 pivot/build_assets.py --trace <trial dir>  # also extract one execution trace

Both pages carry a <script id="pivot-data" type="application/json"> block. This script
rewrites that block from:
- pivot/results/dev_summary.json and final_summary.json (from analyze_pivot.py);
- pivot/results/trace.json (one trial, written here with --trace);
- pivot/results/narrative.json (hand-written sentences: titles, notes, discussion).
While final_summary.json is missing the pages stay stamped PLACEHOLDER.
"""

import argparse
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "pivot" / "results"
PAGES = [REPO / "docs" / "index.html", REPO / "docs" / "slides" / "index.html"]
BLOCK = re.compile(r'(<script id="pivot-data" type="application/json">)(.*?)(</script>)', re.DOTALL)
MAX_TRACE_TEXT = 180  # characters per trace line, so the replay stays readable


def load(name: str) -> dict[str, object] | None:
    path = RESULTS / name
    return json.loads(path.read_text()) if path.is_file() else None


def clip(text: str, limit: int = MAX_TRACE_TEXT) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def summarize_output(tool: str, output: str) -> str:
    """One short line for a tool result (the replay shows the gist, not the whole JSON)."""
    if tool == "steam_properties" and output.startswith("{"):
        data = json.loads(output)
        if "error" in data:
            return f"error ({data.get('error_type')}): {data['error']}"
        keys = [
            "phase",
            "temperature_F",
            "pressure_psia",
            "specific_enthalpy_Btu_per_lbm",
            "specific_entropy_Btu_per_lbmR",
            "quality",
            "saturation_temperature_F",
            "hf_Btu_per_lbm",
            "hfg_Btu_per_lbm",
        ]
        return " · ".join(f"{k}: {data[k]}" for k in keys if data.get(k) is not None)
    if tool == "load_skill":
        return "steam-properties skill: valid pairs, units, a worked example"
    if tool == "shell":
        match = re.search(r"\[stdout\]\n(.*?)\n\[stderr\]", output, re.DOTALL)
        exit_code = re.match(r"\[exit code (\-?\d+)\]", output)
        body = match.group(1).strip() if match else output
        return f"exit {exit_code.group(1) if exit_code else '?'} · {body}"
    return output


def describe_call(name: str, arguments: object) -> str:
    if not isinstance(arguments, dict):
        return f"{name}({arguments})"
    args: dict[str, object] = arguments  # type: ignore[assignment]
    if name == "steam_properties":
        pairs = [
            f"{args.get(f'input{i}')}={args.get(f'value{i}')} {args.get(f'unit{i}')}".strip()
            for i in (1, 2)
        ]
        return f"steam_properties({', '.join(pairs)})"
    if name == "shell":
        return f"shell: {args.get('command')}"
    if name == "load_skill":
        return f'load_skill("{args.get("name")}")'
    if name == "submit_answer":
        value, unit, flagged = args.get("value"), args.get("unit"), args.get("flagged")
        return f'submit_answer(value={value}, unit="{unit}", flagged={flagged})'
    return f"{name}({json.dumps(args)})"


def extract_trace(trial_dir: Path) -> dict[str, object]:
    """Turn one Harbor trial folder into the replay steps used by both pages."""
    result = json.loads((trial_dir / "result.json").read_text())
    trajectory = json.loads((trial_dir / "agent" / "trajectory.json").read_text())
    diagnostics = json.loads((trial_dir / "agent" / "pivot_diagnostics.json").read_text())
    expected = json.loads((Path(result["task_id"]["path"]) / "tests" / "expected.json").read_text())
    steps: list[dict[str, str]] = []
    calls: dict[str, str] = {}
    for step in trajectory["steps"]:
        if step["source"] == "user":
            question = (
                step["message"].split("\n\n")[1] if "\n\n" in step["message"] else step["message"]
            )
            steps.append({"k": "q", "t": clip(question, 220)})
            continue
        if step.get("message", "").strip():
            steps.append({"k": "think", "t": clip(step["message"])})
        for call in step.get("tool_calls", []):
            calls[call["tool_call_id"]] = call["function_name"]
            steps.append(
                {"k": "call", "t": clip(describe_call(call["function_name"], call["arguments"]))}
            )
            for observed in step.get("observation", {}).get("results", []):
                if (
                    observed["source_call_id"] == call["tool_call_id"]
                    and call["function_name"] != "submit_answer"
                ):
                    steps.append(
                        {
                            "k": "out",
                            "t": clip(summarize_output(call["function_name"], observed["content"])),
                        }
                    )
    reward = float(result["verifier_result"]["rewards"]["reward"])
    submitted = diagnostics.get("submitted") or {}
    verdict = "correct" if reward >= 1 else "wrong"
    steps.append(
        {
            "k": "ok" if reward >= 1 else "bad",
            "t": (
                f"graded: {submitted.get('value')} vs key {expected['answer']:.4g} "
                f"{expected['unit']} → {verdict} (±{expected['rel_tol']:.0%})"
            ),
        }
    )
    agent_result = result.get("agent_result") or {}
    tokens = int(agent_result.get("n_input_tokens") or 0) + int(
        agent_result.get("n_output_tokens") or 0
    )
    arm = diagnostics.get("arm", "?")
    model = str(result["config"]["agent"]["model_name"]).removeprefix("openai/")
    return {
        "title": "One run, step by step",
        "trial": f"{trial_dir.parent.name}/{trial_dir.name}",
        "arm": arm,
        "model": model,
        "reward": int(reward),
        "tokens": tokens,
        "seconds": round(float(diagnostics.get("wall_seconds", 0))),
        "steps": steps,
    }


def build_data() -> dict[str, object]:
    dev, final = load("dev_summary.json"), load("final_summary.json")
    narrative = load("narrative.json") or {}
    trace = load("trace.json")
    source = final or dev
    if source is None:
        return {"placeholder": True}
    models = source["models"]
    data: dict[str, object] = {"placeholder": final is None, "models": models}
    if dev:
        data["dev"] = dev["cells"]
    if final:
        data["final"] = final["cells"]
        data["paired"] = final["paired"]
        data["sensitivity"] = final.get("sensitivity", {})
        rows = [
            dict(row, model=model)
            for model, model_rows in final["lost_gained"].items()
            for row in model_rows
        ]  # type: ignore[union-attr]
        data["lost_gained_all"] = [
            r for r in rows if (r["from"], r["to"]) in {("A1", "B"), ("A0", "A1"), ("A1", "A2")}
        ]
        first = next(
            (r for r in rows if r["model"] == models[0] and (r["from"], r["to"]) == ("A1", "B")),
            None,
        )  # type: ignore[index]
        if first:
            data["lost_gained"] = first
    summaries = [s for s in (dev, final) if s]
    gaps = [s["tool_vs_grader_gap"] for s in summaries]  # type: ignore[index]
    data["gap"] = {
        "max_relative": max(g["max_relative"] for g in gaps),  # type: ignore[index]
        "tasks": sum(g["tasks"] for g in gaps),  # type: ignore[index]
    }
    all_cells = [c for s in summaries for c in s["cells"].values()]  # type: ignore[union-attr]
    data["leak"] = {
        "runs": sum(c["n"] for c in all_cells),
        "leaky": sum(c["leaky_runs"] for c in all_cells),
        "tables": sum(c["table_leaks"] for c in all_cells),
    }
    scored = {
        s["set"]: sum(c["n"] for c in s["cells"].values())  # type: ignore[union-attr]
        for s in summaries
    }
    data["runs"] = {"dev": scored.get("dev", 0), "final": scored.get("final", 0)}
    if trace:
        data["trace"] = {**trace, **narrative.get("trace", {})}  # type: ignore[dict-item]
    notes = automatic_notes(data, dev)
    notes.update(narrative.get("notes", {}))  # type: ignore[arg-type]
    data["notes"] = notes
    for key in ("headline_title", "target_title", "discussion_html"):
        if key in narrative:
            data[key] = narrative[key]
    return data


def automatic_notes(data: dict[str, object], dev: dict[str, object] | None) -> dict[str, str]:
    """Sentences that only restate numbers, so they can be generated."""
    notes: dict[str, str] = {}
    gap = data["gap"]  # type: ignore[assignment]
    notes["gap_sentence"] = (
        f"Across {gap['tasks']} tasks the largest IF97 vs IAPWS-95 difference in the key is "  # type: ignore[index]
        f"{100 * gap['max_relative']:.3f}%, far inside the 1% grading tolerance, so a correct "  # type: ignore[index]
        "tool answer is never marked wrong by the formulation gap."
    )
    leak = data["leak"]  # type: ignore[assignment]
    notes["leak_sentence"] = (
        f"Result: {leak['leaky']} of {leak['runs']:,} runs could import a steam library, and "
        f"{leak['tables']} runs outside A2 read A2's printed tables (all in dev, before they "
        "were removed from the other arms' containers)."
    )
    runs = data["runs"]  # type: ignore[assignment]
    notes["runs_sentence"] = (
        f"{runs['dev']:,} dev runs and {runs['final']:,} held-out runs, scored."  # type: ignore[index]
    )
    if dev:
        models = data["models"]  # type: ignore[assignment]
        parts = []
        for model in models:  # type: ignore[union-attr]
            cell = dev["cells"].get(f"{model}|A1")  # type: ignore[union-attr]
            if cell:
                low, high = cell["ci95"]
                interval = f"95% CI {100 * low:.0f}–{100 * high:.0f}%"
                parts.append(f"{model} {100 * cell['accuracy']:.0f}% ({interval})")
        notes["baseline_sentence"] = "A1 scored " + " and ".join(parts) + "."
    return notes


def inject(page: Path, data: dict[str, object]) -> None:
    text = page.read_text()
    payload = json.dumps(data, indent=1).replace("</", "<\\/")  # never close the script tag early
    new, count = BLOCK.subn(lambda m: m.group(1) + "\n" + payload + "\n" + m.group(3), text)
    if count != 1:
        raise SystemExit(f"{page}: expected one pivot-data block, found {count}")
    page.write_text(new)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trace", type=Path, help="a Harbor trial folder to use as the trace")
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if args.trace:
        (RESULTS / "trace.json").write_text(json.dumps(extract_trace(args.trace), indent=2) + "\n")
    data = build_data()
    for page in PAGES:
        inject(page, data)
    state = "PLACEHOLDER (no final results yet)" if data.get("placeholder") else "final results"
    print(f"updated {len(PAGES)} pages with {state}")


if __name__ == "__main__":
    main()
