"""Tests for scripts/build-skills.py and the plugin it fills. Run: python3 -m unittest discover -s tests"""

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build-skills.py"
SOURCE = ROOT / "source" / "carbium-skill.md"
DCA_SOURCE = ROOT / "source" / "carbium-dca-skill.md"
DCA_CHECK = ROOT / "source" / "carbium-dca-skill-check.mjs"
CONTRACT = ROOT / "source" / "carbium-skill-quotes.proto"
PLUGIN = ROOT / "plugins" / "carbium"
SKILLS = PLUGIN / "skills"
MAIN = "carbium-solana-api"

spec = importlib.util.spec_from_file_location("build_skills", SCRIPT)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
GUIDE = SOURCE.read_text(encoding="utf-8")
AREAS = build.GUIDES[MAIN]["areas"]
# The guide without its closing Testing and Support sections, for the tests that add them: cut at the first of
# them, found the way the build finds sections (outside code fences).
_ROWS = GUIDE.split("\n")
_AT = min((i for i in build.headings(_ROWS, "## ") if _ROWS[i][3:] in ("Testing", "Support")), default=len(_ROWS))
BASE = "\n".join(_ROWS[:_AT]).rstrip("\n") + "\n"


def area_text(area):
    return SOURCE.with_name(f"{SOURCE.stem}-{area}.md").read_text(encoding="utf-8")


def joined_guide():
    """The main guide as the plugin must carry it, read here from the sources, not by the build: the index,
    then each area file from its first ## heading on, a blank line between files where one ends without it."""
    rows = GUIDE[:-1].split("\n")
    for area in AREAS:
        text = area_text(area)[:-1].split("\n")
        rows += [""] * (rows[-1] != "") + text[next(i for i, row in enumerate(text) if row.startswith("## ")):]
    return "\n".join(rows) + "\n"


def unquoted(text):
    """The guide with its description written unquoted, as a guide may serve it."""
    rows = text.split("\n")
    value = rows[2][len("description: "):]
    if value.startswith('"'):
        rows[2] = "description: " + json.loads(value)
    return "\n".join(rows)


def run(out, *sources):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, sources), "--out", str(out)],
                          capture_output=True, text=True)


def tree(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def build_with(guide=None, before=None, source=SOURCE, areas=None, **settings):
    """Runs build.build, the function the command line calls, with the guide, its area files ({area: text},
    None to leave one out) or module settings changed. Returns the BuildError text ("" when the build passes)
    and the files it wrote."""
    saved = {name: getattr(build, name) for name in settings}
    for name, value in settings.items():
        setattr(build, name, value)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            if guide is not None or areas:
                source = Path(tmp) / "skill.md"
                (Path(tmp) / "skill-check.mjs").write_bytes(DCA_CHECK.read_bytes())
                (Path(tmp) / "skill-quotes.proto").write_bytes(CONTRACT.read_bytes())
                source.write_text(GUIDE if guide is None else guide, encoding="utf-8")
                for area in AREAS:
                    text = (areas or {}).get(area, area_text(area))
                    if text is not None:
                        (Path(tmp) / f"skill-{area}.md").write_text(text, encoding="utf-8")
            if before:
                before(Path(tmp) / "out" / MAIN)
            try:
                return "", build.build(source, Path(tmp) / "out", rerun=False)[1]
            except build.BuildError as error:
                return str(error), {}
    finally:
        for name, value in saved.items():
            setattr(build, name, value)


def with_main(**change):
    """GUIDES with the main guide's entry changed."""
    return {**build.GUIDES, MAIN: {**build.GUIDES[MAIN], **change}}


def insert(guide, after, lines):
    rows = guide.split("\n")
    at = rows.index(after) + 2
    return "\n".join(rows[:at] + lines + rows[at:])


def changing(path, edit):
    """An assemble() that edits one generated file's lines before they are written."""
    assemble = build.assemble

    def edited(text, runs):
        files = assemble(text, runs)
        edit(files[path])
        return files

    return edited


class Split(unittest.TestCase):
    def test_both_guides_build(self):
        with tempfile.TemporaryDirectory() as out:
            result = run(out, SOURCE, DCA_SOURCE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("build-skills: carbium-solana-api ok", result.stdout)
        self.assertIn("build-skills: carbium-dca ok", result.stdout)

    def test_two_runs_write_the_same_bytes(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            self.assertEqual(run(one, SOURCE, DCA_SOURCE).returncode, 0)
            self.assertEqual(run(two, SOURCE, DCA_SOURCE).returncode, 0)
            self.assertEqual(tree(one), tree(two))

    def test_a_second_run_that_differs_is_caught(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            (Path(one) / "SKILL.md").write_text("a\n")
            (Path(two) / "SKILL.md").write_text("b\n")
            self.assertEqual(build.compare(Path(one), Path(two), ["SKILL.md"]),
                             ["SKILL.md: a second run wrote different bytes"])

    def test_a_dropped_line_fails_the_build(self):
        error, _ = build_with(assemble=changing("references/websocket.md", lambda rows: rows.pop(40)))
        self.assertIn("is missing or changed at references/websocket.md", error)

    def test_a_planted_reword_fails_the_build(self):
        def reword(rows):
            n = next(i for i, row in enumerate(rows) if "validator" in row)
            rows[n] = rows[n].replace("validator", "upstream", 1)

        error, _ = build_with(assemble=changing("references/rpc.md", reword))
        self.assertIn("is missing or changed at references/rpc.md", error)

    def test_the_index_stays_under_500_lines(self):
        lines = build_with()[1]["SKILL.md"].count(b"\n")
        error, _ = build_with(insert(GUIDE, "## Read this first", ["-"] * (499 - lines)))
        self.assertEqual(error, "")
        error, _ = build_with(insert(GUIDE, "## Read this first", ["-"] * (500 - lines)))
        self.assertTrue(error.startswith("carbium-solana-api/SKILL.md: 500 lines"), error)

    def test_an_oversized_reference_fails_the_build(self):
        pad = (build.REFERENCE_LIMIT[1] - len(build_with()[1]["references/rpc.md"])) // 100 + 20
        error, _ = build_with(areas={"rpc": insert(area_text("rpc"), "## RPC (JSON-RPC 2.0 over HTTPS)", ["x" * 99] * pad)})
        self.assertRegex(error, r"references/rpc\.md: \d+ lines and 5[5-9]\d{3} bytes, limit 2000 lines and 55000 bytes")

    def test_each_area_file_lands_in_the_skill(self):
        files = build_with()[1]
        for area, heading in (("rpc", b"## RPC (JSON-RPC 2.0"), ("stream", b"## Carbon Stream"),
                              ("account", b"## Account, keys and billing")):
            with self.subTest(area=area):
                self.assertIn(heading, b"".join(files.values()))
        self.assertNotIn(build.POINTER.encode(), b"".join(files.values()))

    def test_an_area_file_the_index_links_must_be_there(self):
        error, _ = build_with(areas={"das": None})
        self.assertIn("skill-das.md: missing; it is the copy of https://carbium.sh/skill/das.md", error)

    def test_the_index_must_link_exactly_the_areas_guides_lists(self):
        error, _ = build_with(insert(GUIDE, "## Products", ["- New: [new.md](https://carbium.sh/skill/new.md)."]))
        self.assertIn("it links the areas ['account', 'das', 'new', 'quote', 'rpc', 'stream', 'webhooks', 'websocket']",
                      error)

    def test_an_area_file_with_another_head_fails_the_build(self):
        for change in (lambda t: t.replace(build.POINTER, build.POINTER + " Read it first.", 1),
                       lambda t: t.replace("name: carbium-solana-api-rpc", "name: carbium-rpc", 1),
                       lambda t: t.replace("\n\n" + build.POINTER, "\n\nA new line.\n\n" + build.POINTER, 1)):
            with self.subTest(change=change):
                error, _ = build_with(areas={"rpc": change(area_text("rpc"))})
                self.assertIn("skill-rpc.md: expected its front matter (name carbium-solana-api-rpc), a blank line,", error)

    def test_the_das_section_has_its_own_file_and_row(self):
        files = build_with()[1]
        self.assertTrue(files["references/das.md"].startswith(b"## DAS: getAsset,"))
        self.assertIn(b"| [references/das.md](references/das.md) | Quick start; A client with retries; Rules; Limits;",
                      files["SKILL.md"])

    def test_a_split_part_has_its_own_file_and_its_section_says_where_it_went(self):
        files = build_with(GUIDES=with_main(splits={**build.GUIDES[MAIN]["splits"], "Batching": "references/batching.md"}))[1]
        self.assertTrue(files["references/batching.md"].startswith(b"### Batching\n"))
        self.assertIn(b"The Batching part of this section is in `references/batching.md`.", files["references/rpc.md"])
        self.assertNotIn(b"\n### Batching\n", files["references/rpc.md"])

    def test_a_split_heading_the_guide_lost_fails_the_build(self):
        error, _ = build_with(GUIDES=with_main(splits={"DAS: renamed": "references/das.md"}))
        self.assertIn("splits: 'DAS: renamed' is not one ### heading of the guide", error)

    def test_testing_and_support_go_to_the_index_when_present(self):
        for tail in ("\n## Testing\n\nHow to test.\n", "\n## Testing\n\nHow to test.\n\n## Support\n\nWho to ask.\n"):
            with self.subTest(tail=tail):
                error, files = build_with(BASE + tail)
                self.assertEqual(error, "")
                self.assertIn(tail[1:].encode() + b"\n## Reference files\n", files["SKILL.md"])

    def test_an_index_that_ends_with_the_table_ends_with_its_last_row(self):
        index = build_with()[1]["SKILL.md"].decode()
        self.assertRegex(index, r"\| \[references/cross-plane\.md\]\(references/cross-plane\.md\) \|[^\n]*\|\n\Z")

    def test_a_section_the_table_does_not_name_fails_the_build(self):
        tail = "\n## Testing\n\nHow to test.\n\n## Support\n\nWho to ask.\n\n## Benchmarks\n\nNumbers.\n"
        error, _ = build_with(BASE + tail)
        self.assertIn("the guide's ## sections differ from its sections in GUIDES", error)

    def test_a_guide_with_no_entry_in_guides_fails_the_build(self):
        error, _ = build_with(GUIDE.replace("name: carbium-solana-api", "name: carbium-other", 1))
        self.assertIn("no entry in GUIDES for the skill 'carbium-other'", error)

    def test_a_stale_file_fails_the_build(self):
        def stale(folder):
            (folder / "references").mkdir(parents=True)
            (folder / "references" / "old.md").write_text("old\n")

        error, _ = build_with(before=stale)
        self.assertIn("references/old.md: not written by this build; remove it", error)

    def test_only_an_unquoted_description_is_quoted(self):
        guide = unquoted(GUIDE).split("\n")
        main = build_with("\n".join(guide))[1]["SKILL.md"].decode().split("\n")
        self.assertEqual(main[2], "description: " + json.dumps(guide[2][len("description: "):], ensure_ascii=False))
        self.assertEqual(main[:2] + main[3:4], guide[:2] + guide[3:4])
        # the quoted description built above, given to the build again, stays as it is
        again = build_with("\n".join(main[:3] + guide[3:]))[1]["SKILL.md"].decode().split("\n")
        self.assertEqual(again[:4], main[:4])
        dca = build_with(source=DCA_SOURCE)[1]["SKILL.md"].decode().split("\n")
        self.assertEqual(dca[:4], DCA_SOURCE.read_text(encoding="utf-8").split("\n")[:4])

    def test_a_single_quoted_or_malformed_description_fails_the_build(self):
        for value, why in (("'Use carbium'", "is single-quoted"), ('"Use carbium" # v2', "is not one JSON string")):
            with self.subTest(value=value):
                rows = GUIDE.split("\n")
                rows[2] = "description: " + value
                error, _ = build_with("\n".join(rows))
                self.assertIn(why, error)

    def test_an_overlong_description_fails_the_build(self):
        rows = GUIDE.split("\n")
        rows[2] = "description: " + "x" * 1025
        error, _ = build_with("\n".join(rows))
        self.assertIn("SKILL.md: description is 1025 characters, limit 1024", error)

    def test_a_contents_entry_off_by_one_fails_the_build(self):
        def shift(rows):
            rows[4] = re.sub(r"line (\d+)$", lambda m: f"line {int(m.group(1)) + 1}", rows[4])

        error, _ = build_with(assemble=changing("references/rpc.md", shift))
        self.assertRegex(error, r"references/rpc\.md: contents entry '- Wire rules \(follow all of them\): line \d+'"
                                r" does not point at its heading")

    def test_a_link_inside_a_reference_fails_the_build(self):
        error, _ = build_with(assemble=changing("references/rpc.md", lambda rows: rows.append("[x](references/das.md)")))
        self.assertIn("a link in a reference resolves from references/; write `references/das.md` as text", error)

    def test_an_index_link_to_a_missing_file_fails_the_build(self):
        def retarget(rows):
            n = next(i for i, row in enumerate(rows) if "[references/rpc.md](references/rpc.md)" in row)
            rows[n] = rows[n].replace("(references/rpc.md)", "(references/rpcs.md)")

        error, _ = build_with(assemble=changing("SKILL.md", retarget))
        self.assertIn("link to references/rpcs.md resolves to no file in the skill", error)

    def test_an_index_link_named_for_a_heading_another_file_holds_fails_the_build(self):
        error, _ = build_with(assemble=changing("SKILL.md", lambda rows: rows.append("[Key states](references/rpc.md)")))
        self.assertIn("'Key states' is not a heading in references/rpc.md", error)

    def test_a_path_to_a_file_the_skill_lacks_fails_the_build(self):
        def misname(rows):
            n = rows.index("The Batching part of this section is in `references/batching.md`.")
            rows[n] = "The Batching part of this section is in `references/dass.md`."

        error, _ = build_with(GUIDES=with_main(splits={**build.GUIDES[MAIN]["splits"], "Batching": "references/batching.md"}),
                              assemble=changing("references/rpc.md", misname))
        self.assertNotIn("bytes, limit", error)
        self.assertIn("names references/dass.md, which is not a file of the skill", error)

    def test_an_anchor_that_names_no_heading_fails_the_build(self):
        error, _ = build_with(source=DCA_SOURCE,
                              assemble=changing("references/quote.md", lambda rows: rows.append("[x](#no-such-heading)")))
        self.assertIn("carbium-dca/references/quote.md:", error)
        self.assertIn(": #no-such-heading names no heading in the skill", error)

    def test_a_renamed_heading_its_anchors_lose_fails_the_build(self):
        guide = DCA_SOURCE.read_text(encoding="utf-8").replace("\n#### Timing\n", "\n#### Timings\n")
        error, _ = build_with(guide)
        self.assertIn("#timing names no heading in the skill", error)


class Declared(unittest.TestCase):
    """The changes the build makes to a guide: EDITS, PINS, local links and the DCA scripts."""

    def test_an_edit_the_guide_lost_or_has_twice_fails_the_build(self):
        old = build.EDITS[MAIN][0][0]
        for text, times in ((GUIDE.replace(old, "; and plugins."), 0), (GUIDE.replace(old, f"{old} {old}"), 2)):
            with self.subTest(times=times):
                error, _ = build_with(text)
                self.assertIn(f"EDITS: the guide has this text {times} times, not 1", error)
                self.assertIn(repr(old), error)

    def test_an_unknown_package_or_another_major_fails_the_build(self):
        for line, why in (("Run `npm i ws left-pad`.", "PINS: no version for 'left-pad'"),
                          ("Run `npx -y other-mcp --flag`.", "PINS: no version for 'other-mcp'"),
                          ("Run `npm i ws@9`.", "PINS: ws is 8.23.4, the guide installs 9")):
            with self.subTest(line=line):
                self.assertIn(why, build_with(insert(GUIDE, "## Products", [line]))[0])

    def test_an_install_line_gets_exact_versions_and_keeps_one_it_has(self):
        error, files = build_with(insert(GUIDE, "## Products", ["`npm i left-pad@1.3.0 ws` and `npx -y @carbium/mcp serve`"]))
        self.assertEqual(error, "")
        self.assertIn("`npm i left-pad@1.3.0 ws@8.23.4` and `npx -y @carbium/mcp@0.1.16 serve`".encode(), files["SKILL.md"])

    def test_a_new_version_in_pins_needs_no_other_edit_of_the_script(self):
        error, files = build_with(PINS={**build.PINS, "@carbium/sdk": "9.9.9"})
        self.assertEqual(error, "")
        self.assertIn(b"@carbium/sdk@9.9.9`)\n", files["references/quote-and-swap-recipe.md"].split(b"\n\n")[0] + b"\n")

    def test_an_account_link_with_another_text_fails_the_build(self):
        error, _ = build_with(insert(GUIDE, "## Products", ["See [billing](https://carbium.sh/skill/account.md)."]))
        self.assertIn("areas has no file for the link '[billing](https://carbium.sh/skill/account.md)' in SKILL.md", error)

    def test_an_account_link_names_the_file_that_holds_the_part(self):
        files = build_with()[1]
        self.assertIn(b"Key states (`references/cross-plane.md`)", files["references/rpc.md"])
        self.assertIn(b'["Cross-plane"](references/cross-plane.md)', files["SKILL.md"])
        self.assertIn(b"### Key states", files["references/cross-plane.md"])
        self.assertIn(b'with only a Solana keypair" in [Account](references/account-and-billing.md)', files["SKILL.md"])
        self.assertIn(b"### Agents: onboard yourself with only a Solana keypair", files["references/account-and-billing.md"])

    def test_a_built_file_that_reaches_past_the_commit_fails_the_build(self):
        for line, what in (("Read https://carbium.sh/skill/rpc.md first.", "the address of a live guide"),
                           ("Read https://carbium.io/docs/dca/skill.md first.", "the address of a live guide"),
                           ("Read https://carbium.sh/sdk/mcp.md first.", "the address of a live guide"),
                           ("curl -fsSLO https://example.com/a.mjs", "a curl that saves a file"),
                           ("curl https://example.com/a.mjs > a.mjs", "a curl that saves a file"),
                           ("npm i -D ws", "an install without an exact version"),
                           ("pnpm add ws", "an install without an exact version"),
                           ("npx skills add x", "an install without an exact version"),
                           ("yarn add ws@8.23.4 left-pad", "an install without an exact version"),
                           ("pip install grpcio", "a pip or go install without an exact version"),
                           ("go install example.com/x@latest", "a pip or go install without an exact version")):
            with self.subTest(line=line):
                self.assertIn(f"holds {what}: ", build_with(insert(GUIDE, "## Products", [line]))[0])
        self.assertEqual(build_with(insert(GUIDE, "## Products", ["curl -s https://example.com -H \"a: <b>\" -d '{\"a\":<b>}'"]))[0], "")

    def test_a_built_script_that_reaches_past_the_commit_fails_the_build(self):
        guide = DCA_SOURCE.read_text(encoding="utf-8").replace("\nimport { readFileSync }", "\n// https://carbium.io/docs/dca/x\nimport { readFileSync }", 1)
        self.assertIn("carbium-dca/scripts/example.mjs:6: holds the address of a live guide", build_with(guide)[0])

    def test_the_check_script_is_its_source_byte_for_byte(self):
        self.assertEqual((SKILLS / "carbium-dca" / "scripts" / "check.mjs").read_bytes(), DCA_CHECK.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "skill.md"
            source.write_bytes(DCA_SOURCE.read_bytes())
            self.assertIn("skill-check.mjs: missing; it is the copy of https://carbium.io/docs/dca/check.mjs", build_with(source=source)[0])

    def test_the_grpc_contract_is_its_source_byte_for_byte(self):
        self.assertEqual((SKILLS / MAIN / "proto" / "carbium" / "quotes" / "v1" / "quotes.proto").read_bytes(), CONTRACT.read_bytes())

    def test_the_example_script_is_the_block_in_the_full_example(self):
        text = (SKILLS / "carbium-dca" / "references" / "full-example.md").read_text(encoding="utf-8")
        block = text.split("\n#### example.mjs\n", 1)[1].split("\n```js\n", 1)[1].split("\n```\n", 1)[0] + "\n"
        self.assertEqual((SKILLS / "carbium-dca" / "scripts" / "example.mjs").read_text(encoding="utf-8"), block)


def headings_of(rows):
    """{slug: line number} of a file's headings outside code fences, by the build's own slug rule:
    lower case, each run of characters that are not letters or digits one hyphen, ends trimmed."""
    found, fenced = {}, False
    for n, row in enumerate(rows, 1):
        if row.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,6} ", row):
            found.setdefault(re.sub(r"[\W_]+", "-", row.split(" ", 1)[1].lower()).strip("-"), n)
    return found


class Navigation(unittest.TestCase):
    def files(self, skill, **settings):
        error, files = build_with(source=DCA_SOURCE if skill == "carbium-dca" else SOURCE, **settings)
        self.assertEqual(error, "")
        return {rel: data.decode().split("\n")[:-1] for rel, data in files.items()}

    def expected_links(self, files):
        """{file: {anchor: the file holding its heading}} for each # link to a heading in another file."""
        homes = {}
        for rel in ["SKILL.md"] + sorted(r for r in files if r != "SKILL.md"):
            for name in headings_of(files[rel]):
                homes.setdefault(name, rel)
        out = {}
        for rel, rows in files.items():
            own = headings_of(rows)
            for name in re.findall(r"\]\(#([^)\s]+)\)", "\n".join(rows)):
                if name not in own:
                    out.setdefault(rel, {})[name] = homes[name]
        return out

    def stated_links(self, files):
        out = {}
        for rel, rows in files.items():
            for row in rows:
                if row.startswith("Links from this file to other files: "):
                    for part in row[len("Links from this file to other files: "):-1].split("; "):
                        names, home = re.match(r"(.+) (?:is|are) in (\S+)$", part).groups()
                        for name in re.findall(r"#([a-z0-9-]+)", names):
                            out.setdefault(rel, {})[name] = home
        return out

    def test_each_link_line_names_exactly_its_cross_file_anchors(self):
        for skill in (MAIN, "carbium-dca"):
            with self.subTest(skill=skill):
                files = self.files(skill)
                self.assertEqual(self.stated_links(files), self.expected_links(files))
        self.assertGreater(sum(map(len, self.expected_links(self.files("carbium-dca")).values())), 20)  # the comparison above was not empty

    def test_a_moved_heading_moves_its_link_line(self):
        sections = [(t, "references/reading.md" if t == "Read DCAs" else f, r)
                    for t, f, r in build.GUIDES["carbium-dca"]["sections"]]
        files = self.files("carbium-dca", GUIDES={**build.GUIDES, "carbium-dca": {"sections": sections, "splits": {}}})
        self.assertIn("references/reading.md", files)
        self.assertEqual(self.stated_links(files), self.expected_links(files))
        self.assertEqual(self.stated_links(files)["references/check-sign-and-send.md"]["timing"], "references/reading.md")

    def test_every_part_of_a_reference_is_in_its_row(self):
        for skill in (MAIN, "carbium-dca"):
            files = self.files(skill)
            for rel, rows in files.items():
                if not rel.startswith("references/"):
                    continue
                with self.subTest(file=f"{skill}/{rel}"):
                    top = len(rows[0]) - len(rows[0].lstrip("#"))
                    parts = [re.sub(r" \(.*", "", row.split(" ", 1)[1]) for n, row in enumerate(rows)
                             if n and re.match(r"#{%d,6} " % (top + 1), row) and (n + 1) in self.contents(rows).values()]
                    row = next(r for r in files["SKILL.md"] if f"| [{rel}]({rel}) |" in r)
                    self.assertEqual(row.rsplit(" | ", 1)[1][:-2].split("; ") if parts else [], parts)

    def contents(self, rows):
        found = {}
        for row in rows[4:]:
            m = re.match(r"^(?:  )*- (.+): line (\d+)$", row)
            if not m:
                break
            found[m.group(1)] = int(m.group(2))
        return found

    def contents_problems(self, files):
        return [f"{rel}: {title} at line {n}" for rel, rows in files.items() if rel != "SKILL.md"
                for title, n in self.contents(rows).items() if not rows[n - 1].endswith(" " + title)]

    def test_contents_numbers_land_on_their_headings(self):
        for skill in (MAIN, "carbium-dca"):
            with self.subTest(skill=skill):
                self.assertEqual(self.contents_problems(self.files(skill)), [])
        files = self.files("carbium-dca")
        rows = files["references/check-sign-and-send.md"]
        n = rows.index(next(r for r in rows if r.startswith("Links from this file")))
        rows.insert(n, "an added line the numbers do not count")
        self.assertNotEqual(self.contents_problems(files), [])


CONTENTS_ITEM = re.compile(r"^(?:  )*- .+: line \d+$")
MARKER = re.compile(r"^The .+ part of this section is in `references/[a-z0-9-]+\.md`\.$")
NAVIGATION = re.compile(r"^Links from this file to other files: .+\.$")


def guide_lines(skill):
    """{file: its lines that come from the guide}: the files as committed, with the front matter and the
    lines the build generates (contents lists, the reference table, a split's pointer line) left out."""
    out = {}
    for path in sorted((SKILLS / skill).rglob("*.md")):
        rel, rows = str(path.relative_to(SKILLS / skill)), path.read_text(encoding="utf-8")[:-1].split("\n")
        if rel == "SKILL.md":
            rows = rows[rows.index("---", 1) + 1:]
            t = rows.index("## Reference files")
            end = rows.index("", t + 4) if "" in rows[t + 4:] else len(rows)
            while end + 1 < len(rows) and NAVIGATION.match(rows[end + 1]) and rows[end + 2:end + 3] in ([""], []):
                end += 2
            rows = rows[:t] + rows[end + 1:]
        else:
            k = 4
            while k < len(rows) and CONTENTS_ITEM.match(rows[k]):
                k += 1
            if rows[k] == "" and NAVIGATION.match(rows[k + 1]):
                k += 2
            kept = [rows[0]]
            while k < len(rows):
                if MARKER.match(rows[k]):
                    k += 2 if k + 1 < len(rows) and rows[k + 1] == "" else 1
                    continue
                kept.append(rows[k])
                k += 1
            rows = kept
        out[rel] = rows
    return out


def lands_once(guide, files):
    """Problems unless every body line of the guide is in exactly one file, unchanged, in order, each
    file a run of consecutive guide lines that may jump forward only at a heading."""
    body = guide[:-1].split("\n")
    body = body[body.index("---", 1) + 1:]
    problems = []
    got = Counter(row for rows in files.values() for row in rows)
    want = Counter(body)
    for row in sorted(set(got) | set(want)):
        if got[row] != want[row]:
            problems.append(f"{got[row]} in the files, {want[row]} in the guide: {row[:60]!r}")
    for rel, rows in files.items():
        at = 0 if rel == "SKILL.md" else None  # SKILL.md starts where the body starts; a reference at a heading
        for n, row in enumerate(rows):
            if at is not None and at < len(body) and body[at] == row:
                at += 1
            elif re.match(r"#{1,6} ", row) and row in body[at or 0:]:
                at = body.index(row, at or 0) + 1
            else:
                problems.append(f"{rel}: row {n + 1} {row[:40]!r} does not follow the guide line before it")
                break
    return problems


FILE_AREA = {
    "references/rpc.md": "rpc", "references/das.md": "das", "references/quote-and-swap.md": "quote",
    "references/carbon-stream.md": "stream", "references/websocket.md": "websocket", "references/webhooks.md": "webhooks",
    "references/account-and-billing.md": "account", "references/cross-plane.md": "account", "SKILL.md": "",
}
LOCAL = r"(references/[a-z-]+\.md|SKILL\.md)"


def neutral(row):
    """A line with what the build may change by itself written one way for guide and plugin: a link to a file of the
    guide as "text <area>", a package without its version."""
    row = re.sub(r'(Key states|"Cross-plane") in \[Account\]\(https://carbium\.sh/skill/account\.md\)', r"\1 <account>", row)
    row = re.sub(r"\[([^\]]*)\]\(https://carbium\.sh/skill/?([a-z]*)\.md\)", r"\1 <\2>", row)
    row = re.sub(rf"\[([^\]]*)\]\({LOCAL}\)", lambda m: f"{m[1]} <{FILE_AREA[m[2]]}>", row)
    row = re.sub(rf" \(`{LOCAL}`\)", lambda m: f" <{FILE_AREA[m[1]]}>", row)
    return re.sub(r"(?<=\w)@\d+(\.\d+\.\d+)?\b", "", row)


def edited(guide, edits):
    """The guide with the edits made, and the lines they touch: those of the guide, those of the result."""
    spots = sorted((m.start(), old, new) for old, new, *_ in edits for m in re.finditer(re.escape(old), guide))
    out, at, before, after = "", 0, set(), set()
    for start, old, new in spots:
        out += guide[at:start]
        first, tail = len(out), guide[start + len(old):].split("\n", 1)[0]
        before |= set((guide[guide.rfind("\n", 0, start) + 1:start] + old + tail).split("\n"))
        out, at = out + new, start + len(old)
        after |= set((out[out.rfind("\n", 0, first) + 1:] + tail).split("\n"))
    return out + guide[at:], before, after


def unversioned(row):
    """True when the line installs or starts a package without an exact version."""
    words = " ".join(re.findall(r"(?:npm i|npx -y)((?: @?[a-z][\w./@-]*)+)", row)).split()
    return any(not re.search(r"@\d+\.\d+\.\d+$", word) for word in words)


def undeclared(guide, files, edits):
    """The lines gone from the guide, and the lines new in the plugin, that no declared change accounts for."""
    body = guide[:-1].split("\n")
    want, got = Counter(body[body.index("---", 1) + 1:]), Counter(row for rows in files.values() for row in rows)
    _, before, after = edited(guide, edits)
    gone = [f"gone: {row[:60]!r}" for row in want - got
            if not (unversioned(row) or "](https://carbium.sh/skill" in row or row in before)]
    return gone + [f"new: {row[:60]!r}" for row in got - want
                   if not (re.search(r"@\d+\.\d+\.\d+", row) or re.search(LOCAL, row) or row in after)]


def changes(skill, files):
    """Every problem of a skill's files against its guide: a line no declared change accounts for, and, with the
    edits made and versions and link targets written one way, any line that is not in one file, in order."""
    guide = joined_guide() if skill == MAIN else DCA_SOURCE.read_text(encoding="utf-8")
    text = "\n".join(map(neutral, edited(guide, build.EDITS[skill])[0].split("\n")))
    return undeclared(guide, files, build.EDITS[skill]) + \
        lands_once(text, {rel: [neutral(row) for row in rows] for rel, rows in files.items()})


class WordForWord(unittest.TestCase):
    def test_every_body_line_is_in_one_file_with_only_the_declared_changes(self):
        for skill in (MAIN, "carbium-dca"):
            with self.subTest(skill=skill):
                self.assertEqual(changes(skill, guide_lines(skill)), [])

    def test_a_planted_reword_is_caught(self):
        # one line the build leaves as it is, one with a local link, one with a version, one inside an edit
        for rel, old, new in (("references/rpc.md", "validator", "upstream"), ("SKILL.md", "and six more on the RPC endpoint", "and others"),
                              ("references/websocket.md", "// Node 18+, `npm i", "// Node 20+, `npm i"),
                              ("references/carbon-stream.md", "In a project of its own", "Anywhere")):
            with self.subTest(old=old):
                files = guide_lines(MAIN)
                n = next(i for i, row in enumerate(files[rel]) if old in row)
                files[rel][n] = files[rel][n].replace(old, new, 1)
                problems = changes(MAIN, files)
                self.assertTrue(any(p.startswith("0 in the files, 1 in the guide") for p in problems), problems)
                self.assertTrue(any(p.startswith("1 in the files, 0 in the guide") for p in problems), problems)
        files = guide_lines(MAIN)
        files["SKILL.md"][files["SKILL.md"].index("## Products")] = "## Goods"
        self.assertEqual(undeclared(joined_guide(), files, build.EDITS[MAIN]), ["gone: '## Products'", "new: '## Goods'"])

    def test_a_fence_moved_between_files_is_caught(self):
        files = guide_lines("carbium-dca")
        quote = files["references/quote.md"]
        n = next(i for i, row in enumerate(quote) if row.strip() == "```" and i > 0 and quote[i - 1].strip() != "")
        files["references/read-dcas.md"].append(quote.pop(n))
        self.assertEqual(Counter(r for rows in files.values() for r in rows),
                         Counter(r for rows in guide_lines("carbium-dca").values() for r in rows))
        self.assertNotEqual(changes("carbium-dca", files), [])

    def test_our_own_text_never_says_validator(self):
        own = [ROOT / "README.md", PLUGIN / "README.md", PLUGIN / "rules" / "carbium.mdc", *ROOT.glob(".*-plugin/marketplace.json"),
               ROOT / ".agents" / "plugins" / "marketplace.json", *PLUGIN.glob(".*-plugin/plugin.json")]
        self.assertEqual(len(own), 10)
        self.assertEqual([p.name for p in own if "validator" in p.read_text(encoding="utf-8").lower()], [])
        self.assertEqual([new for edits in build.EDITS.values() for _, new, *_ in edits if "validator" in new.lower()], [])


# Agent Skills format, from https://agentskills.io/specification, plus the two rules Anthropic adds for
# uploaded skills (no XML tags; "anthropic" and "claude" are reserved words in a name).
FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def scalar(value):
    if value.startswith('"'):
        return json.loads(value)
    if not value or value[0] in "[]{}>|*&!%@`'#,?:-" or ": " in value or " #" in value:
        raise ValueError(f"not a plain YAML scalar: {value[:40]!r}")
    return value


def skill_problems(path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n") or "\n---\n" not in text[3:]:
        return ["no front matter"]
    head, body = text[4:].split("\n---\n", 1)
    fields, problems, key = {}, [], None
    for line in head.split("\n"):
        try:
            if line.startswith("  ") and key == "metadata":
                k, v = line[2:].split(": ", 1)
                fields["metadata"][k] = scalar(v)
            elif line.endswith(":") and line[:-1] == "metadata":
                key, fields["metadata"] = "metadata", {}
            else:
                key, value = line.split(": ", 1)
                fields[key] = scalar(value)
        except ValueError as error:
            problems.append(f"front matter line {line[:40]!r}: {error}")
    problems += [f"field {k!r} is not in the spec" for k in sorted(set(fields) - FIELDS)]
    name, description = fields.get("name", ""), fields.get("description", "")
    if not 1 <= len(name) <= 64 or not re.fullmatch(r"[a-z0-9-]+", name) or name[0] == "-" or name[-1] == "-" \
            or "--" in name:
        problems.append(f"name {name!r}: 1-64 of a-z, 0-9 and hyphens, no hyphen at an end, no '--'")
    if name != path.parent.name:
        problems.append(f"name {name!r} is not the folder name {path.parent.name!r}")
    if re.search(r"anthropic|claude", name):
        problems.append(f"name {name!r} holds a reserved word")
    if not 1 <= len(description.strip()) <= 1024 or len(description) > 1024:
        problems.append(f"description: {len(description)} characters, must be 1-1024")
    if re.search(r"<[^>]*>", name + description):
        problems.append("XML tag in name or description")
    if "compatibility" in fields and not 1 <= len(fields["compatibility"]) <= 500:
        problems.append("compatibility: must be 1-500 characters")
    if "metadata" in fields and not all(isinstance(v, str) for v in fields["metadata"].values()):
        problems.append("metadata: values must be strings")
    if text.count("\n") >= 500:
        problems.append(f"SKILL.md has {text.count(chr(10))} lines; keep it under 500")
    for target in re.findall(r"\]\(([^)\s:#]+)\)", body):
        if not (path.parent / target).is_file():
            problems.append(f"link {target} resolves to no file in the skill")
    return problems


class AgentSkillsFormat(unittest.TestCase):
    def test_every_skill_follows_the_spec(self):
        skills = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertEqual([p.parent.name for p in skills], ["carbium-dca", "carbium-solana-api"])
        for path in skills:
            self.assertEqual(skill_problems(path), [], path)

    def test_planted_faults_are_caught(self):
        good = 'name: demo-skill\ndescription: "Does a thing. Use when asked."'
        plants = {
            "uppercase name": good.replace("demo-skill", "Demo-skill"),
            "hyphen at the start": good.replace("demo-skill", "-demo-skill"),
            "double hyphen": good.replace("demo-skill", "demo--skill"),
            "65-character name": good.replace("demo-skill", "d" * 65),
            "reserved word": good.replace("demo-skill", "claude-demo"),
            "empty description": 'name: demo-skill\ndescription: ""',
            "1,025-character description": f'name: demo-skill\ndescription: "{"x" * 1025}"',
            "field not in the spec": good + "\nwhen_to_use: always",
            "unquoted colon": "name: demo-skill\ndescription: Does a thing: well.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            ok = Path(tmp) / "demo-skill" / "SKILL.md"
            ok.parent.mkdir()
            ok.write_text(f"---\n{good}\n---\nBody.\n", encoding="utf-8")
            self.assertEqual(skill_problems(ok), [])
            for fault, head in plants.items():
                with self.subTest(fault=fault):
                    ok.write_text(f"---\n{head}\n---\nBody.\n", encoding="utf-8")
                    self.assertNotEqual(skill_problems(ok), [])


class Manifests(unittest.TestCase):
    def load(self, name):
        return json.loads((ROOT / name).read_text(encoding="utf-8"))

    def test_each_agent_gets_the_same_plugin_and_skills_folder(self):
        for agent in ("claude", "cursor", "codex"):
            with self.subTest(agent=agent):
                manifest = self.load(f"plugins/carbium/.{agent}-plugin/plugin.json")
                self.assertEqual(manifest["name"], "carbium")
                self.assertNotIn("mcpServers", manifest)
        claude_manifest, grok = (self.load(f"plugins/carbium/.{agent}-plugin/plugin.json") for agent in ("claude", "grok"))
        self.assertEqual({k: v for k, v in grok.items() if k not in ("logo", "mcpServers")}, claude_manifest)
        self.assertEqual(self.load("plugins/carbium/.codex-plugin/plugin.json")["skills"], "./skills/")
        claude, cursor = self.load(".claude-plugin/marketplace.json"), self.load(".cursor-plugin/marketplace.json")
        codex = self.load(".agents/plugins/marketplace.json")
        # One version everywhere: Claude Code keeps an install on its cached copy until this string changes.
        versions = {self.load(f"plugins/carbium/.{agent}-plugin/plugin.json").get("version") for agent in ("claude", "cursor", "codex", "grok")}
        versions |= {claude["version"], cursor["metadata"]["version"]}
        self.assertEqual(len(versions), 1, versions)
        self.assertRegex(versions.pop(), r"^\d+\.\d+\.\d+$")
        for entry, source in ((claude["plugins"][0], claude["plugins"][0]["source"]),
                              (cursor["plugins"][0], cursor["plugins"][0]["source"]),
                              (codex["plugins"][0], codex["plugins"][0]["source"]["path"])):
            self.assertEqual((entry["name"], source), ("carbium", "./plugins/carbium"))
        self.assertTrue({"installation", "authentication"} <= set(codex["plugins"][0]["policy"]))
        self.assertIn("category", codex["plugins"][0])
        self.assertTrue((PLUGIN / "skills" / "carbium-solana-api" / "SKILL.md").is_file())

    def test_the_mcp_server_reaches_grok_build_and_cursor_only(self):
        server = {"command": "npx", "args": ["-y", f"@carbium/mcp@{build.PINS['@carbium/mcp']}", "--carbium-sh-only"]}
        # The server exits on a CARBIUM_KEY that is not a key, and the desktop app may pass ${CARBIUM_KEY} on as it is
        # written: mcp.json sets no env. The terminal expands ${CARBIUM_KEY:-} to nothing when it is unset.
        self.assertEqual(self.load("plugins/carbium/mcp.json"), {"mcpServers": {"carbium": server}})
        self.assertEqual(self.load("plugins/carbium/.grok-plugin/plugin.json")["mcpServers"],
                         {"carbium": server | {"env": {"CARBIUM_KEY": "${CARBIUM_KEY:-}"}}})
        # Claude Code and Codex would start a server from .mcp.json.
        self.assertEqual([str(p.relative_to(PLUGIN)) for p in PLUGIN.rglob("*mcp*.json")], ["mcp.json"])
        for agent in ("cursor", "grok"):
            self.assertTrue((PLUGIN / self.load(f"plugins/carbium/.{agent}-plugin/plugin.json")["logo"]).is_file())

    def test_the_plugin_folder_stands_alone_for_a_catalog_that_copies_it(self):
        interface = self.load("plugins/carbium/.codex-plugin/plugin.json")["interface"]
        for field in ("composerIcon", "logo"):
            self.assertTrue((PLUGIN / interface[field]).is_file())
        for name in ("LICENSE", "SECURITY.md"):
            self.assertEqual((PLUGIN / name).read_text(encoding="utf-8"), (ROOT / name).read_text(encoding="utf-8"))

    def test_one_description_says_where_each_api_lives(self):
        texts = {f"plugins/carbium/.{agent}-plugin/plugin.json": self.load(f"plugins/carbium/.{agent}-plugin/plugin.json")
                 ["description"] for agent in ("claude", "cursor", "codex")}
        for name in (".claude-plugin/marketplace.json", ".cursor-plugin/marketplace.json"):
            texts[name] = self.load(name)["plugins"][0]["description"]
        self.assertEqual(len(set(texts.values())), 1, texts)
        self.assertIn("webhooks and the account API at carbium.sh, and the DCA API at dex.carbium.io.",
                      texts[".claude-plugin/marketplace.json"])


if __name__ == "__main__":
    unittest.main()
