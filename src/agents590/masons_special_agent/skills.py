"""Agent Skills: folders of instructions the model loads only when it needs them.

This follows the open Agent Skills standard (https://agentskills.io/specification),
which Claude Code, Codex and other agents also use, so a skill written for one
of them works here too:

- A skill is a FOLDER containing a `SKILL.md` file (plus optional extra files,
  such as `scripts/` or `references/`).
- `SKILL.md` starts with YAML "frontmatter" between two `---` lines. It must
  have a `name` and a `description` (what the skill does and when to use it).
  Everything after the frontmatter is the instructions ("body").

Where skills are found, from lowest to highest priority (a later one with the
same name replaces an earlier one, so a project can override a personal skill):

1. the skills bundled with this agent (the `skills/` folder next to this file)
2. user level:    ~/.agents/skills/<name>/SKILL.md
3. project level: <working directory>/.agents/skills/<name>/SKILL.md

"Progressive disclosure": only each skill's name and description go into the
system prompt, which is cheap. The model calls the `load_skill` tool to read a
skill's body when a task matches, so unused skills cost almost no tokens.
"""

from dataclasses import dataclass
from pathlib import Path

from agents590.masons_special_agent.tracing import logger

BUNDLED_SKILLS_DIR = Path(__file__).parent / "skills"
# `.agents/skills` is the cross-agent convention recommended by agentskills.io.
SKILLS_SUBDIR = Path(".agents") / "skills"
SKILL_FILE = "SKILL.md"
# load_skill lists a skill's extra files (without reading them); cap the list.
MAX_LISTED_RESOURCES = 50
# The skills catalog rides along with every model call, so cap its size
# (about 3,000 tokens). See catalog_lines() for how it shrinks to fit.
MAX_SKILLS_PROMPT_CHARS = 12_000
SHORT_DESCRIPTION_CHARS = 100


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    location: Path  # absolute path to the SKILL.md file

    @property
    def directory(self) -> Path:
        return self.location.parent


def split_frontmatter(text: str) -> tuple[list[str], str] | None:
    """Split SKILL.md text into (frontmatter lines, body), or None if malformed."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            body = "\n".join(lines[index + 1 :]).strip()
            return lines[1:index], body
    return None  # the closing `---` is missing


def unquote(value: str) -> str:
    """Remove matching YAML quotes: '"a b"' -> 'a b'."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        inner = value[1:-1]
        return inner.replace('\\"', '"') if value[0] == '"' else inner.replace("''", "'")
    return value


def top_level_fields(lines: list[str]) -> dict[str, str]:
    """Read the top-level `key: value` pairs from frontmatter lines.

    This is a deliberately small YAML reader (so the agent needs no YAML
    library). It understands plain, quoted and folded (`>`) or literal (`|`)
    values, which is what real SKILL.md files use for `name` and `description`.
    Nested maps such as `metadata:` are skipped. It is also lenient on purpose:
    `description: Use when: X` (an unquoted colon) is strictly invalid YAML,
    but many skills contain it, so the value is everything after the FIRST colon.
    """
    fields: dict[str, str] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        # Indented lines belong to a value above; skip blanks, comments and junk.
        if not line.strip() or line[0] in " \t#" or ":" not in line:
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value in ("", ">", ">-", "|", "|-"):
            # The value continues on the following indented lines.
            block: list[str] = []
            while index < len(lines) and (lines[index][:1] in (" ", "\t") or not lines[index]):
                block.append(lines[index].strip())
                index += 1
            if value.startswith(">"):
                value = " ".join(part for part in block if part)
            elif value.startswith("|"):
                value = "\n".join(block).strip()
            else:
                value = ""  # a nested map (like `metadata:`), which we don't need
        fields[key.strip()] = unquote(value)
    return fields


def read_skill_file(path: Path) -> tuple[dict[str, str], str] | None:
    """Return (frontmatter fields, body) for a SKILL.md, or None if unusable."""
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError) as error:
        logger.info("skipping skill %s: %s", path, error)
        return None
    parts = split_frontmatter(text)
    if parts is None:
        logger.info("skipping skill %s: no '---' frontmatter block", path)
        return None
    frontmatter, body = parts
    return top_level_fields(frontmatter), body


def parse_skill_file(path: Path) -> Skill | None:
    """Read a SKILL.md's name and description, or return None to skip it.

    Following agentskills.io's advice, problems that don't stop the skill from
    working only get a log line: a missing `name` falls back to the folder name.
    A missing description does skip the skill, because the model could never
    tell when to use it.
    """
    parsed = read_skill_file(path)
    if parsed is None:
        return None
    fields, _body = parsed
    description = fields.get("description", "").strip()
    if not description:
        logger.info("skipping skill %s: it has no description", path)
        return None
    name = fields.get("name", "").strip() or path.parent.name
    if name != path.parent.name:
        logger.info("skill %r is in a folder named %r", name, path.parent.name)
    return Skill(name=name, description=description, location=path.resolve())


def skills_in(root: Path) -> list[Skill]:
    """Every skill directly inside *root* (root/<folder>/SKILL.md)."""
    if not root.is_dir():
        return []
    skills: list[Skill] = []
    for folder in sorted(root.iterdir()):
        skill_file = folder / SKILL_FILE
        if not folder.is_dir() or not skill_file.is_file():
            continue  # loose files like README.md are not skills
        skill = parse_skill_file(skill_file)
        if skill is not None:
            skills.append(skill)
    return skills


def discover_skills(
    cwd: Path, home: Path | None = None, bundled_dir: Path = BUNDLED_SKILLS_DIR
) -> dict[str, Skill]:
    """Find every skill, keyed by name; project beats user beats bundled."""
    home = home if home is not None else Path.home()
    # Lowest priority first, so a later scope with the same name overrides it.
    roots = [bundled_dir, home / SKILLS_SUBDIR, cwd / SKILLS_SUBDIR]
    found: dict[str, Skill] = {}
    for root in roots:
        for skill in skills_in(root):
            if skill.name in found:
                logger.info("skill %r in %s overrides %s", skill.name, root, found[skill.name])
            found[skill.name] = skill
    return dict(sorted(found.items()))


CATALOG_HEADER = (
    "\n\nSkills: each one holds instructions for a specific kind of task. When the task"
    " matches a skill's description, call load_skill with its name BEFORE you start,"
    " then follow it. The skill's instructions override your usual habits.\n"
)


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def catalog_lines(skills: dict[str, Skill]) -> list[str]:
    """Pick the most detailed catalog that fits in MAX_SKILLS_PROMPT_CHARS.

    The catalog is sent with EVERY model call, so it must stay small even when
    someone has hundreds of skills installed in ~/.agents/skills. Each step
    gives less detail per skill but keeps every skill's name, so the model can
    still load any of them.
    """
    budget = MAX_SKILLS_PROMPT_CHARS - len(CATALOG_HEADER)
    attempts = [
        # 1. Full description and location.
        [f"- {s.name}: {s.description} ({s.location})" for s in skills.values()],
        # 2. Shortened description, no location.
        [f"- {s.name}: {shorten(s.description, SHORT_DESCRIPTION_CHARS)}" for s in skills.values()],
        # 3. Names only.
        [f"- {s.name}" for s in skills.values()],
    ]
    for lines in attempts:
        if len("\n".join(lines)) <= budget:
            return lines
    # Still too long (thousands of skills): keep as many names as fit.
    kept: list[str] = []
    for line in attempts[-1]:
        if len("\n".join([*kept, line])) > budget - 40:
            break
        kept.append(line)
    return [*kept, f"[{len(skills) - len(kept)} more skills not listed]"]


def skills_prompt(skills: dict[str, Skill]) -> str:
    """The system-prompt "catalog": each skill's name, description and location."""
    if not skills:
        return ""
    return CATALOG_HEADER + "\n".join(catalog_lines(skills))


def list_resources(directory: Path) -> list[str]:
    """Relative paths of a skill's extra files (not SKILL.md), capped."""
    files = sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file() and path.name != SKILL_FILE
    )
    return files[:MAX_LISTED_RESOURCES]


def load_skill(name: str, skills: dict[str, Skill]) -> str:
    """Return a skill's instructions (frontmatter removed), or an error message."""
    # Looking the name up in the dict (instead of building a path from it) means
    # a name like "../../.env" can never read a file that isn't a real skill.
    skill = skills.get(name)
    if skill is None:
        return f"[error] Unknown skill {name!r}. Available skills: {', '.join(skills)}"
    parsed = read_skill_file(skill.location)
    if parsed is None:
        return f"[error] Could not read skill {name!r} at {skill.location}"
    _fields, body = parsed
    resources = "\n".join(f"  <file>{path}</file>" for path in list_resources(skill.directory))
    return (
        f'<skill_content name="{skill.name}">\n{body}\n\n'
        f"Skill directory: {skill.directory}\n"
        "Relative paths in this skill are relative to the skill directory. It may be outside"
        " the working directory, so read its files with the shell (e.g. `cat <absolute path>`).\n"
        f"<skill_resources>\n{resources}\n</skill_resources>\n</skill_content>"
    )
