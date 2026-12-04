"""Rebuild pivot/TALK_SCRIPT.md from the deck's speaker notes.

    python3 pivot/build_talk_script.py

The deck (docs/slides/index.html) is the source of truth: every slide's <aside class="notes">
holds the words, the speaker (data-who) and an estimated time "(≈N s)". This script turns them into
the script file: a header with the total time, a who-says-what table, handoffs, one section per
slide, and "**[click]**" lines wherever the notes say "Click:". Everything from "## Likely
questions" onward is kept from the existing file, because it is written by hand. It also writes
pivot/TALK_SCRIPT.html, the same script as a formatted page for copying into Google Docs.
"""

import html
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DECK = REPO / "docs" / "slides" / "index.html"
SCRIPT = REPO / "pivot" / "TALK_SCRIPT.md"
SCRIPT_HTML = REPO / "pivot" / "TALK_SCRIPT.html"  # same text, formatted for Google Docs
MAIN_SPEAKER = "Mason"  # untagged in the script; anyone else gets "(Name, ~N s)"
TAIL_MARKER = "\n---\n\n## Likely questions"
# Slides without an <h1>: a readable name for the script.
FALLBACK_TITLES = {"PIVOT": "Title", "Questions": "Questions"}


@dataclass(frozen=True)
class Slide:
    number: int
    key: str  # the slide's data-title, e.g. "Wrap-up"; stable even when the heading changes
    title: str
    divider: str | None  # "01 Introduction" on a section divider, else None
    who: str
    seconds: int
    lines: tuple[str, ...]  # first line, then one line per click


def strip_tags(text: str) -> str:
    """Drop HTML tags and decode entities, so '<b>x</b> &amp; y' reads 'x & y'."""
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def parse_slide(number: int, data_title: str, body: str) -> Slide:
    notes = re.search(r'<aside class="notes" data-who="(\w+)">(.*?)</aside>', body, re.S)
    if notes is None:
        raise ValueError(f"slide {number} ({data_title}) has no speaker notes")
    who, text = notes.group(1), strip_tags(notes.group(2))
    time = re.search(r"\(≈(\d+) s\)\s*$", text)
    if time is None:
        raise ValueError(f"slide {number} ({data_title}) notes do not end with a time like (≈30 s)")
    text = text[: time.start()].strip()
    # "Click:" in the notes marks a click; each one becomes its own script line.
    parts = [p.strip() for p in re.split(r"\s*Click:\s*", text)]
    lines = (parts[0], *(f"**[click]** {p}" for p in parts[1:]))

    num = re.search(r'<div class="num">(.*?)</div>', body)
    name = re.search(r'<div class="name">(.*?)</div>', body)
    divider = f"{strip_tags(num.group(1))} {strip_tags(name.group(1))}" if num and name else None
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
    title = divider or (
        strip_tags(h1.group(1)) if h1 else FALLBACK_TITLES.get(data_title, data_title)
    )
    return Slide(number, data_title, title, divider, who, int(time.group(1)), lines)


def read_slides() -> list[Slide]:
    deck = DECK.read_text()
    found = re.findall(
        r'<section class="slide[^"]*" data-title="([^"]+)"[^>]*>(.*?)</section>', deck, re.S
    )
    return [parse_slide(i, title, body) for i, (title, body) in enumerate(found, start=1)]


def mmss(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def parts_table(slides: list[Slide]) -> list[str]:
    """One row per section, from one divider up to the next (the first part starts at slide 1)."""
    starts = [s.number for s in slides if s.divider]
    rows = ["| Part | Slides | Speaker | Time |", "|---|---|---|---|"]
    for i, start in enumerate(starts):
        first = 1 if i == 0 else start
        last = starts[i + 1] - 1 if i + 1 < len(starts) else slides[-1].number
        part = [s for s in slides if first <= s.number <= last]
        # Whoever has the most slides leads the part; list the others, e.g. "Mason (18 Yewon)".
        main = Counter(s.who for s in part).most_common(1)[0][0]
        others = [s for s in part if s.who != main]
        numbers = ", ".join(str(s.number) for s in others)
        who = f"{main} ({numbers} {others[0].who})" if others else main
        time = mmss(sum(s.seconds for s in part))
        rows.append(f"| {slides[start - 1].divider} | {first}–{last} | {who} | ~{time} |")
    return rows


def handoffs(slides: list[Slide]) -> str:
    changes = [
        f"{a.who} → {b.who} at slide {b.number}"
        for a, b in zip(slides, slides[1:], strict=False)
        if a.who != b.who
    ]
    return "Handoffs: " + ", ".join(changes) + "."


def slide_section(slide: Slide) -> str:
    clicks = len(slide.lines) - 1
    tag = [] if slide.who == MAIN_SPEAKER else [slide.who]
    tag.append(f"~{slide.seconds} s")
    if clicks:
        tag.append(f"**{clicks} click{'s' if clicks > 1 else ''}**")
    body = "\n".join(f"> {line}" for line in slide.lines)
    header = f"\n## {slide.divider}\n\n" if slide.divider else ""
    return f"{header}### {slide.number} · {slide.title} ({', '.join(tag)})\n{body}\n"


def build(slides: list[Slide], tail: str) -> str:
    minutes = sum(s.seconds for s in slides) / 60
    with_clicks = [s for s in slides if len(s.lines) > 1]
    clicks = " and ".join(
        f"slide {s.number} has **{len(s.lines) - 1} click{'s' if len(s.lines) > 2 else ''}**"
        for s in with_clicks
    )
    head = [
        "# PIVOT talk script (COMP 590H, Fri Dec 4, 12–3 PM slot)",
        "",
        "Mason Mines and Yewon Song. The slot is 12 minutes **including 2 for questions**,",
        "so we talk for 10 at most.",
        f"This script runs about **{minutes:.1f} minutes** of speech ({len(slides)} slides),",
        "which leaves room for pauses and clicks.",
        "",
        "The deck is `docs/slides/index.html` on branch `pivot/audience-pass`.",
        "The same text is in the speaker notes: open the deck and press **N** for presenter view",
        "(notes, next slide, timer). This file is generated from those notes by",
        "`python3 pivot/build_talk_script.py`; edit the notes, then rerun it.",
        "",
        "**Keys:** → / Space / click = next step · ← = back · N = presenter view ·",
        "M = motion on/off.",
        f"{clicks[:1].upper()}{clicks[1:]} before moving on.",
        "To see every reveal at once (printing, checking), add `?clicks=all` to the URL.",
        "",
        "## Who says what",
        "",
        *parts_table(slides),
        "",
        handoffs(slides),
        "",
        "---",
        "",
    ]
    return "\n".join(head) + "\n".join(slide_section(s) for s in slides) + tail


def inline_html(text: str) -> str:
    """Markdown inline marks to HTML: escape <, > and & first, then **bold** and `code`."""
    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", out)


def table_html(rows: list[list[str]]) -> str:
    head, *body = rows
    cells = "".join(f"<th>{inline_html(c)}</th>" for c in head)
    lines = [f"<tr>{cells}</tr>"]
    lines += ["<tr>" + "".join(f"<td>{inline_html(c)}</td>" for c in row) + "</tr>" for row in body]
    return "<table>" + "".join(lines) + "</table>"


def to_html(markdown: str) -> str:
    """Turn this script's Markdown into a plain HTML page.

    Pasting Markdown into Google Docs shows the raw ** and | marks; copying this page from a
    browser pastes real headings, bold and tables. It handles only what the script uses:
    headings, "> " lines, tables, "- " lists, "---" rules and plain paragraphs.
    """
    blocks: list[str] = []
    # Lines are collected until the block they belong to ends (a blank line or another kind).
    paragraph: list[str] = []
    table: list[list[str]] = []
    items: list[str] = []

    def flush() -> None:
        if paragraph:
            blocks.append(f"<p>{inline_html(' '.join(paragraph))}</p>")
        if table:
            blocks.append(table_html(table))
        if items:
            blocks.append("<ul>" + "".join(f"<li>{inline_html(i)}</li>" for i in items) + "</ul>")
        paragraph.clear()
        table.clear()
        items.clear()

    for line in markdown.splitlines():
        heading = re.match(r"(#{1,3}) (.*)", line)
        if line.startswith("|"):
            if paragraph or items:
                flush()
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(set(c) <= set("-: ") for c in cells):  # skip the |---| row under the header
                table.append(cells)
        elif line.startswith("- "):
            if paragraph or table:
                flush()
            items.append(line[2:].replace("[ ] ", "☐ ").replace("[x] ", "☑ "))
        elif heading or line.startswith("> ") or line == "---" or not line.strip():
            flush()
            if heading:
                level = len(heading.group(1))
                blocks.append(f"<h{level}>{inline_html(heading.group(2))}</h{level}>")
            elif line.startswith("> "):
                blocks.append(f"<p>{inline_html(line[2:])}</p>")
            elif line == "---":
                blocks.append("<hr>")
        else:
            paragraph.append(line.strip())
    flush()
    style = (
        "body{font:16px/1.5 Arial,sans-serif;max-width:46em;margin:2em auto;padding:0 1em}"
        "table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px 8px;"
        "text-align:left;vertical-align:top}"
    )
    return (
        '<!doctype html><html><head><meta charset="utf-8"><title>PIVOT talk script</title>'
        f"<style>{style}</style></head><body>\n" + "\n".join(blocks) + "\n</body></html>\n"
    )


def main() -> None:
    slides = read_slides()
    old = SCRIPT.read_text()
    if TAIL_MARKER not in old:
        raise ValueError(f"{SCRIPT} has no '## Likely questions' section to keep")
    tail = old[old.index(TAIL_MARKER) :]
    # The hand-written tail names the wrap-up slide by number; keep that number current.
    wrap_up = next(s.number for s in slides if s.key == "Wrap-up")
    tail = re.sub(r"optional line on slide \d+", f"optional line on slide {wrap_up}", tail)
    script = build(slides, tail)
    SCRIPT.write_text(script)
    SCRIPT_HTML.write_text(to_html(script))
    minutes = sum(s.seconds for s in slides) / 60
    print(f"{SCRIPT.relative_to(REPO)}: {len(slides)} slides, {minutes:.1f} min")
    print(f"{SCRIPT_HTML.relative_to(REPO)}: open in a browser, select all, paste into Google Docs")


if __name__ == "__main__":
    main()
