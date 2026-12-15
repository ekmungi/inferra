"""The Claude Code plugin's files: the catalog at the repository's root, the plugin folder holding only the plugin,
and three skills that run the helper in the one way that leaves the session's project alone."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / "plugins" / "inferra"
SKILLS = ("setup", "open", "export")
RUN_HELPER = 'uv run --no-project "${CLAUDE_PLUGIN_ROOT}/scripts/inferra_plugin.py"'
OPEN_OUTCOMES = ("opened", "needs_choice", "needs_restart", "refused", "export_not_ready", "not_found", "old_inferra",
                 "port_busy", "port_taken", "busy", "not_running", "not_installed", "failed")


def frontmatter(path: Path) -> dict[str, str]:
    """The name and description of a SKILL.md."""
    text = path.read_text(encoding="utf-8")
    head = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert head, path
    return dict(line.split(": ", 1) for line in head.group(1).splitlines())


def test_the_catalog_names_one_plugin_in_its_own_folder():
    catalog = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert catalog["name"] == "inferra" and catalog["owner"]["name"]
    (entry,) = catalog["plugins"]
    assert (entry["name"], entry["source"]) == ("inferra", "./plugins/inferra")
    card = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert card["name"] == "inferra" and card["description"] and card["author"]["name"]


def test_the_plugin_folder_holds_the_plugin_and_nothing_else_of_inferra():
    files = sorted(p.relative_to(PLUGIN).as_posix() for p in PLUGIN.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts)
    assert files == [".claude-plugin/plugin.json", "scripts/inferra_plugin.py", "skills/export/SKILL.md",
                     "skills/open/SKILL.md", "skills/setup/SKILL.md"]


def test_each_skill_is_named_after_its_folder_and_runs_the_helper_outside_the_session_s_project():
    for skill in SKILLS:
        path = PLUGIN / "skills" / skill / "SKILL.md"
        card = frontmatter(path)
        assert card["name"] == skill and len(card["description"]) > 80
        text = path.read_text(encoding="utf-8")
        assert RUN_HELPER in text
        assert "uv run " not in text.replace(RUN_HELPER, "")


def test_the_skills_use_only_the_helper_s_commands_and_the_open_skill_answers_every_outcome():
    helper = (PLUGIN / "scripts" / "inferra_plugin.py").read_text(encoding="utf-8")
    commands = set(re.findall(r'add_parser\("([a-z-]+)"\)', helper))
    assert commands == {"check", "rename-key", "set-root", "open", "update"}
    for skill in SKILLS:
        text = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        named = set(re.findall(r"`([a-z-]+)(?: [^`]*)?`", text)) & (commands | {"rename", "set", "install"})
        assert named and named <= commands, skill
    table = (PLUGIN / "skills" / "open" / "SKILL.md").read_text(encoding="utf-8")
    assert all(f"`{outcome}`" in table for outcome in OPEN_OUTCOMES)


def setup_text() -> str:
    """The setup skill's text on one line, so that a sentence is found wherever its lines break."""
    return " ".join((PLUGIN / "skills" / "setup" / "SKILL.md").read_text(encoding="utf-8").split())


def test_the_setup_skill_offers_the_rename_with_and_without_a_copy_and_says_where_the_copy_lies():
    text = setup_text()
    assert "`rename-key --no-backup`" in text
    assert "`~/.env_claude.inferra-backup`" in text
    assert "holds everything the settings file holds" in text
    assert "full path" in text


# The command that shows which branch a clone has checked out: an editable install runs that branch's code
BRANCH_CHECK = 'branch --show-current'


def test_the_readme_warns_that_an_install_from_a_clone_runs_the_clone_s_branch_and_gives_the_check():
    readme = (PLUGIN.parent.parent / "README.md").read_text(encoding="utf-8")
    after = readme.split('uv tool install --editable', 1)[1]
    warning = " ".join(after.split("Step by step", 1)[0].split())  # before the text goes on to something else
    assert "whichever branch the clone has checked out" in warning
    assert f'git -C "C:/path/to/your/inferra/clone" {BRANCH_CHECK}' in warning
    assert "`main`" in warning


def test_the_setup_skill_checks_the_clone_s_branch_before_it_installs_from_it():
    text = setup_text()
    clone = text.split("from the person's clone", 1)[1].split("without a clone", 1)[0]
    assert "whichever branch the clone has checked out" in clone
    assert f'`git -C "<clone>" {BRANCH_CHECK}`' in clone
    assert "`main`" in clone and "Never switch the clone's branch" in clone
