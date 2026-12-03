"""Tests that the skills and the docs keep to the contract the Orchi panel reads.

The skills are prose, so these check only what another program depends on: a skill
is linked the way the others are, and the fixed line formats appear exactly as the
panel in mods/orchi parses them.
"""
import importlib.machinery
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SKILLS = ROOT / "skills"
SETUP = ROOT / "docs" / "setup.md"


def skill(name):
    return (SKILLS / name / "SKILL.md").read_text()


def test_the_link_loop_names_every_skill_once():
    # herdr-browser is the one left out: the Browser pane step of orchi copies it into each profile.
    text = SETUP.read_text()
    loop = re.search(r"^for s in (.+); do .*\$O/skills/\$s", text, re.M).group(1).split()
    names = {p.name for p in SKILLS.iterdir() if p.is_dir()}
    assert len(loop) == len(set(loop))
    assert set(loop) == names - {"herdr-browser"}


def test_every_skill_has_a_name_and_a_description():
    for path in SKILLS.iterdir():
        head = (path / "SKILL.md").read_text().split("---")[1]
        assert f"name: {path.name}\n" in head
        assert "description: " in head


def test_fanout_writes_the_progress_line_the_panel_reads():
    # parseProgress in mods/orchi/parse.js
    assert re.search(r"^ *Progress: <done>/<total>$", skill("fanout"), re.M)


def test_fanout_table_has_the_columns_the_panel_reads():
    # parseItems in mods/orchi/parse.js
    row = re.search(r"^ *\| slug \|.*\|$", skill("fanout"), re.M).group(0)
    assert [c.strip() for c in row.strip().strip("|").split("|")] == [
        "slug", "route", "model", "state", "PR"]


def test_fanout_takes_workers():
    assert "[--workers <model>:<effort>]" in skill("fanout")
    assert "--workers" in (ROOT / "commands" / "fanout.md").read_text()


def test_protocol_action_has_the_fields_the_panel_reads():
    body = skill("switchboard-protocol")
    fields = re.search(r"^## <id> ACTION <time>\n((?:\w+: .*\n)+)", body, re.M).group(1)
    assert [l.split(":")[0] for l in fields.splitlines()] == [
        "Why", "Do", "Where", "Run", "Blocks", "Meanwhile"]


def test_ticket_session_board_formats_match_the_contract():
    body = skill("ticket-session")
    assert ("## <session>-p1 PLAN 2026-10-30 22:40\nProject: <legwork file>\n"
            "Repo: <absolute path>\nTickets: linear:ENG-1, linear:ENG-2\n"
            'Start: /fanout <project> --only "<items>" [--merge] [--workers <model>:<effort>]\n'
            "## <session>-ready READY 2026-10-30 22:41\n") in body
    assert "printf 'start %s\\n'" in body


def test_switchboard_names_all_four_request_verbs():
    body = skill("switchboard")
    for line in ("start <session>", "run <project>", "pause <project>", "resume <project>"):
        assert f"| `{line}` |" in body


def test_skills_tell_the_same_pause_words():
    for words in ("SWITCHBOARD PAUSE", "SWITCHBOARD RESUME", "`Paused.`"):
        assert words in skill("switchboard")
        assert words in skill("switchboard-protocol")


def test_run_rules_folder_matches_the_panel():
    # runRulesFile in mods/orchi/switchboard.js
    for name in ("switchboard", "switchboard-protocol"):
        assert "<claude_dir>/switchboard/run-rules/" in skill(name)


ADAPTER = ROOT / "bin" / "herdr-adapter"


def orchi_texts():
    for path in sorted(SKILLS.iterdir()):
        if path.is_dir():
            yield f"skills/{path.name}", (path / "SKILL.md").read_text()
    for path in sorted((ROOT / "commands").glob("*.md")):
        yield f"commands/{path.name}", path.read_text()


def _adapter():
    loader = importlib.machinery.SourceFileLoader("herdr_adapter", str(ADAPTER))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


_ADAPTER = _adapter()
MAPPED = set(_ADAPTER.HANDLERS)
ABOUT = set(_ADAPTER.ABOUT)  # the adapter answers these itself


CALL = re.compile(r"(?<![\w.<>-])orchi-hc(?![\w-])((?:\s+[^\s`;|&)#]+){1,2})")
# A call by the real Herdr's name, which on PATH is the terminal Herdr, not the app.
BARE = re.compile(r"(?<![\w.<>-])herdr(?![\w-])\s+[\w-]")


def code(text):
    """text's code blocks and code spans."""
    blocks = re.findall(r"```.*?```", text, re.S)
    return blocks + re.findall(r"`([^`]+)`", re.sub(r"```.*?```", "", text, flags=re.S))


def unmapped(text):
    """The orchi-hc calls in text's code spans and code blocks that bin/herdr-adapter has no mapping for."""
    found = []
    for snippet in code(text):
        for args in CALL.findall(snippet):
            words = tuple(args.split())
            if words[0] not in ABOUT and words[:2] not in MAPPED:
                found.append(words)
    return found


def bare_calls(text):
    """The calls in text's code that go to herdr by name rather than to orchi-hc."""
    return [m.group(0) for c in code(text) for m in BARE.finditer(c)]


def test_no_skill_calls_herdr_by_name():
    # docs/adr/0011: herdr on PATH is the real Herdr, so Orchi's calls go through orchi-hc.
    assert [(name, call) for name, text in orchi_texts() for call in bare_calls(text)] == []


def test_a_call_by_herdrs_name_is_caught():
    for text in ("`herdr agent list`", "```\nherdr pane read t7 --lines 5\n```", "`<orchi_dir>/bin/herdr agent read t7`",
                 "`herdr --help`"):
        assert bare_calls(text), text
    for text in ("`orchi-hc agent list`", "the `herdr` skill", "`herdr-browser open x`", "the herdr.space label `herdr.space`",
                 "the Herdr app needs a herdr call"):
        assert bare_calls(text) == [], text


def test_every_orchi_hc_call_in_a_skill_is_one_the_app_maps():
    # The app is the only Herdr (docs/adr/0002), and bin/herdr-adapter fails any call it has no mapping for.
    assert ("agent", "prompt") in MAPPED
    assert any(CALL.search(c) for _, text in orchi_texts() for c in code(text))
    found = [(name, call) for name, text in orchi_texts() for call in unmapped(text)]
    assert found == []
    # agent start maps only Claude Code.
    assert [(name, kind) for name, text in orchi_texts() for kind in other_kinds(text)] == []


def other_kinds(text):
    """The kinds other than claude that text starts an agent with."""
    return [k for k in re.findall(r"orchi-hc agent start [^`]*?--kind[= ]\"?(\w+)", text) if k != "claude"]


TERMINAL_HERDR = re.compile(r"terminal Herdr|\bw[0-9A-Za-z]+:p\d|<app\|terminal>|herdr --machine")


def test_any_call_the_adapter_refuses_is_caught():
    for text in ("Run `orchi-hc status` first.", "`orchi-hc foo bar`", "`orchi-hc agent`",
                 "```\norchi-hc --machine x agent list\n```", "`orchi-hc -v agent list`",
                 "`orchi-hc pane split --current`", "`<orchi_dir>/bin/orchi-hc pane split --current`"):
        assert unmapped(text), text
    for text in ("`orchi-hc agent list`", "`orchi-hc --help`", "the Herdr app needs an orchi-hc call", "the `herdr` skill",
                 "`herdr-browser open x`", "`<orchi_dir>/bin/orchi-hc agent read t7`",
                 "```\norchi-hc pane read t7 --lines 5\n```"):
        assert unmapped(text) == [], text


def test_no_skill_sends_anyone_to_terminal_herdr():
    for name, text in orchi_texts():
        assert not TERMINAL_HERDR.search(text), name


def test_terminal_ids_and_other_kinds_are_caught():
    for text in ("pane `wGZ:p1`", "a pane like `w1:p1`", "`w12:p3`"):
        assert TERMINAL_HERDR.search(text), text
    assert TERMINAL_HERDR.search("pane t7 in the app") is None
    assert other_kinds("```\norchi-hc agent start x --pane t3 \\\n  --kind codex\n```") == ["codex"]
    assert other_kinds("`orchi-hc agent start x --kind claude --pane t3`") == []
    assert other_kinds("`orchi-hc agent start x --kind=codex --pane t3`") == ["codex"]
    assert other_kinds("`orchi-hc agent start x --pane t3\n  --kind codex`") == ["codex"]
    assert unmapped("`orchi-hc pane split --cwd x\n  --no-focus`") == [("pane", "split")]
    assert unmapped("`orchi-hc\n  pane split`") == [("pane", "split")]


def test_the_switchboard_takes_the_lock_with_its_terminal_alone():
    # switchboard-lock take TERMINAL; `terminal` after it exits 2.
    body = skill("switchboard")
    assert "`<orchi_dir>/bin/switchboard-lock take <your pane_id>`" in body


def test_the_protocol_reads_and_writes_tickets_with_orchi_tickets():
    linear = skill("switchboard-protocol").split("\n## Tickets\n")[1].split("\n## ")[0]
    assert "`orchi tickets`" in linear
    assert "`sources`" in linear
    assert not re.search(r"Linear MCP|mcp__|linear\.app/", linear)


def test_planning_names_grilling_and_domain_modeling_by_their_plugin():
    # Decision 5: they come from the mattpocock-skills plugin, never copied.
    for name in ("roadmap-planning", "switchboard-protocol"):
        assert "mattpocock-skills:grilling" in skill(name), name
    assert "mattpocock-skills:domain-modeling" in skill("roadmap-planning")
    for name, text in orchi_texts():
        assert "/grill-with-docs" not in text, name


# Decision 8 and ADR 0005: skills read and write tickets with orchi tickets alone.
SOURCE_TOOLS = re.compile(
    r"mcp__\w*(?:linear|github|notion|jira)|\bgh issue\b|\bgh api [^`\n]*/issues|api\.linear\.app|linear\.app/|"
    r"\b(?:save_issue|list_issues|get_issue|save_comment|list_projects)\b|Linear MCP|Linear's (?:own )?tools?|"
    r"Linear (?:tool|connector)", re.I)


def test_no_skill_or_command_names_a_source_tool():
    found = [(name, m.group(0)) for name, text in orchi_texts() for m in SOURCE_TOOLS.finditer(text)]
    assert found == []


def test_the_source_tool_check_catches_each_kind():
    for text in ("use mcp__claude_ai_Linear__save_issue", "`gh issue close 7`", "list_projects in the team",
                 "the Linear MCP", "Linear's tools", "`gh api repos/x/issues`"):
        assert SOURCE_TOOLS.search(text), text


def test_skills_that_write_tickets_say_how_a_yes_is_given():
    for name in ("switchboard-protocol", "switchboard", "fanout", "roadmap-planning"):
        body = skill(name)
        assert "orchi tickets" in body, name
        assert "--yes" in body, name


def test_a_planning_sweep_opens_with_the_sessions_sources():
    # Decision 9: the chosen sources ticked, the user unticks or adds one for this session, passed with --source.
    body = skill("roadmap-planning")
    assert "`sources`" in body
    assert "--source" in body
    assert "this session only" in body
    assert "ticked" in body
    # --source is for the list; show and the writes refuse it.
    assert "on every `orchi tickets` call" not in body
