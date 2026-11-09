"""Check Agent Skills discovery, SKILL.md parsing, the prompt catalog and load_skill.

Skills follow the Agent Skills standard (https://agentskills.io/specification):
each skill is a folder holding a SKILL.md whose YAML frontmatter has a `name`
and a `description`. Folders are found in `.agents/skills/` in the project
and in the user's home folder, plus the skills bundled with the agent.
"""

import asyncio
import json
from pathlib import Path

import pytest
from fake_model import final_response, tool_response, use_fake_model
from openai.types.responses import ResponseFunctionToolCall

from agents590.contracts import RunContext
from agents590.masons_special_agent import MasonsSpecialAgent
from agents590.masons_special_agent.skills import (
    BUNDLED_SKILLS_DIR,
    MAX_SKILLS_PROMPT_CHARS,
    Skill,
    discover_skills,
    load_skill,
    parse_skill_file,
    skills_prompt,
)


def write_skill(skills_root: Path, folder: str, frontmatter: str, body: str = "Body.") -> Path:
    """Create skills_root/folder/SKILL.md and return its path."""
    path = skills_root / folder / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(f"---\n{frontmatter}\n---\n\n{body}\n")
    return path


@pytest.fixture
def no_bundled(tmp_path: Path) -> Path:
    """An empty bundled-skills folder, so tests see only the skills they create."""
    directory = tmp_path / "bundled"
    directory.mkdir()
    return directory


# --- parsing SKILL.md -------------------------------------------------------


def test_parse_reads_name_and_description(tmp_path: Path) -> None:
    path = write_skill(tmp_path, "pdf-tools", "name: pdf-tools\ndescription: Work with PDFs.")

    skill = parse_skill_file(path)

    assert skill is not None
    assert skill.name == "pdf-tools"
    assert skill.description == "Work with PDFs."
    assert skill.location == path


@pytest.mark.parametrize(
    ("frontmatter", "expected"),
    [
        ('name: x\ndescription: "Quoted: with a colon"', "Quoted: with a colon"),
        ("name: x\ndescription: 'Single quoted'", "Single quoted"),
        ("name: x\ndescription: >\n  Folded over\n  two lines.", "Folded over two lines."),
        ("name: x\ndescription: Use when: the user asks", "Use when: the user asks"),
        ("name: x\nmetadata:\n  author: me\ndescription: After a map.", "After a map."),
    ],
)
def test_parse_handles_common_yaml_shapes(tmp_path: Path, frontmatter: str, expected: str) -> None:
    skill = parse_skill_file(write_skill(tmp_path, "x", frontmatter))

    assert skill is not None
    assert skill.description == expected


@pytest.mark.parametrize(
    "text",
    [
        "No frontmatter at all.\n",
        "---\nname: x\n---\nMissing description.\n",
        "---\nname: x\ndescription:\n---\nEmpty description.\n",
        "---\nname: x\ndescription: never closed\n",
    ],
)
def test_parse_skips_files_without_usable_frontmatter(tmp_path: Path, text: str) -> None:
    path = tmp_path / "x" / "SKILL.md"
    path.parent.mkdir()
    path.write_text(text)

    assert parse_skill_file(path) is None


def test_name_falls_back_to_the_folder_name(tmp_path: Path) -> None:
    skill = parse_skill_file(write_skill(tmp_path, "my-skill", "description: No name field."))

    assert skill is not None
    assert skill.name == "my-skill"


# --- discovery --------------------------------------------------------------


def test_discovers_project_and_user_skills(tmp_path: Path, no_bundled: Path) -> None:
    project, home = tmp_path / "project", tmp_path / "home"
    write_skill(project / ".agents/skills", "proj", "name: proj\ndescription: Project skill.")
    write_skill(home / ".agents/skills", "mine", "name: mine\ndescription: User skill.")

    skills = discover_skills(project, home=home, bundled_dir=no_bundled)

    assert set(skills) == {"proj", "mine"}


def test_project_overrides_user_overrides_bundled(tmp_path: Path) -> None:
    project, home, bundled = tmp_path / "project", tmp_path / "home", tmp_path / "bundled"
    write_skill(bundled, "dup", "name: dup\ndescription: from bundled")
    write_skill(home / ".agents/skills", "dup", "name: dup\ndescription: from user")
    write_skill(project / ".agents/skills", "dup", "name: dup\ndescription: from project")
    write_skill(home / ".agents/skills", "user-only", "name: user-only\ndescription: u")
    write_skill(bundled, "user-only", "name: user-only\ndescription: b")

    skills = discover_skills(project, home=home, bundled_dir=bundled)

    assert skills["dup"].description == "from project"
    assert skills["user-only"].description == "u"


def test_ignores_loose_files_and_folders_without_skill_md(tmp_path: Path, no_bundled: Path) -> None:
    root = tmp_path / ".agents/skills"
    root.mkdir(parents=True)
    (root / "README.md").write_text("---\nname: r\ndescription: not a skill\n---\n")
    (root / "empty-folder").mkdir()

    assert discover_skills(tmp_path, home=tmp_path / "nohome", bundled_dir=no_bundled) == {}


def test_bundled_skills_follow_the_standard() -> None:
    skills = discover_skills(Path("/nonexistent"), home=Path("/nonexistent"))

    assert {"editing-large-files", "fixing-failing-tests"} <= set(skills)
    for skill in skills.values():
        # The spec: the name matches its folder and is lowercase letters, digits, hyphens.
        assert skill.location.parent.parent == BUNDLED_SKILLS_DIR
        assert skill.name == skill.location.parent.name
        assert skill.name.replace("-", "").isalnum()
        assert skill.name.islower()
        assert 0 < len(skill.description) <= 1024


# --- prompt catalog and load_skill -----------------------------------------


def test_prompt_lists_names_descriptions_and_locations(tmp_path: Path, no_bundled: Path) -> None:
    write_skill(tmp_path / ".agents/skills", "b-skill", "name: b-skill\ndescription: Second.")
    write_skill(tmp_path / ".agents/skills", "a-skill", "name: a-skill\ndescription: First.")
    skills = discover_skills(tmp_path, home=tmp_path / "nohome", bundled_dir=no_bundled)

    prompt = skills_prompt(skills)

    assert "a-skill: First." in prompt
    assert "b-skill: Second." in prompt
    assert prompt.index("a-skill") < prompt.index("b-skill")
    assert str(skills["a-skill"].location) in prompt
    assert "Body." not in prompt


def test_no_skills_adds_nothing_to_the_prompt() -> None:
    assert skills_prompt({}) == ""


def test_load_skill_returns_body_directory_and_resources(tmp_path: Path, no_bundled: Path) -> None:
    path = write_skill(
        tmp_path / ".agents/skills", "a-skill", "name: a-skill\ndescription: d", "Do step 1."
    )
    (path.parent / "scripts").mkdir()
    (path.parent / "scripts/run.py").write_text("print('hi')\n")
    skills = discover_skills(tmp_path, home=tmp_path / "nohome", bundled_dir=no_bundled)

    output = load_skill("a-skill", skills)

    assert "Do step 1." in output
    assert "description: d" not in output  # frontmatter is stripped
    assert str(path.parent) in output
    assert "scripts/run.py" in output


@pytest.mark.parametrize("name", ["missing", "../a-skill", "a-skill/SKILL.md", ""])
def test_unknown_or_path_like_names_are_errors(tmp_path: Path, no_bundled: Path, name: str) -> None:
    write_skill(tmp_path / ".agents/skills", "a-skill", "name: a-skill\ndescription: d")
    skills = discover_skills(tmp_path, home=tmp_path / "nohome", bundled_dir=no_bundled)

    output = load_skill(name, skills)

    assert output.startswith("[error] Unknown skill")
    assert "a-skill" in output


# --- the agent end to end (fake model) --------------------------------------


def test_agent_finds_and_loads_a_user_level_skill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mmines_changelog_skill eval: the skill lives only in ~/.agents/skills."""
    home, project = tmp_path / "home", tmp_path / "project"
    project.mkdir()
    write_skill(
        home / ".agents/skills",
        "changelog-entry",
        "name: changelog-entry\ndescription: How this team records changelog entries.",
        "Write changes/<hash>.toml.",
    )
    monkeypatch.setenv("HOME", str(home))
    fake = use_fake_model(
        monkeypatch,
        [
            tool_response("load_skill", {"name": "changelog-entry"}),
            final_response("done"),
        ],
    )

    asyncio.run(MasonsSpecialAgent().run("Add a changelog entry", RunContext(cwd=project)))

    instructions = str(fake.requests[0]["instructions"])
    assert "changelog-entry: How this team records changelog entries." in instructions
    # The second request carries the load_skill result back to the model.
    second_input = fake.requests[1]["input"]
    assert isinstance(second_input, list)
    assert "Write changes/<hash>.toml." in str(second_input)


def test_agent_loads_a_bundled_skill(tmp_path: Path) -> None:
    action = ResponseFunctionToolCall(
        type="function_call",
        call_id="call_1",
        name="load_skill",
        arguments=json.dumps({"name": "editing-large-files"}),
    )

    output = asyncio.run(MasonsSpecialAgent().handle_tool_call(action, RunContext(cwd=tmp_path)))

    assert "sed -n" in output


# --- keeping the catalog small ------------------------------------------------


def many_skills(tmp_path: Path, count: int, description: str) -> dict[str, Skill]:
    root = tmp_path / ".agents/skills"
    for number in range(count):
        write_skill(
            root, f"skill-{number:03d}", f"name: skill-{number:03d}\ndescription: {description}"
        )
    return discover_skills(tmp_path, home=tmp_path / "nohome", bundled_dir=tmp_path / "none")


def test_catalog_shortens_descriptions_when_too_long(tmp_path: Path) -> None:
    skills = many_skills(tmp_path, 60, "x" * 400)

    prompt = skills_prompt(skills)

    assert len(prompt) <= MAX_SKILLS_PROMPT_CHARS
    assert all(name in prompt for name in skills)
    assert "x" * 400 not in prompt


def test_catalog_falls_back_to_names_only_for_hundreds_of_skills(tmp_path: Path) -> None:
    skills = many_skills(tmp_path, 300, "y" * 300)

    prompt = skills_prompt(skills)

    assert len(prompt) <= MAX_SKILLS_PROMPT_CHARS
    assert all(name in prompt for name in skills)
