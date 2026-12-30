# Carbium skills

The `carbium` plugin gives your coding agent two of Carbium's guides as skills, in Claude Code, Grok Build, Cursor and
Codex:

- `carbium-solana-api`, from https://carbium.sh/skill.md and the area files it links (carbium.sh/skill/rpc.md and
  the rest): RPC, DAS, WebSocket subscriptions, the Carbon gRPC stream and quote and router at services.carbium.sh,
  and webhooks and the account API at carbium.sh.
- `carbium-dca`, from https://carbium.io/docs/dca/skill.md: the DCA API at dex.carbium.io.

Each skill is its guide, cut at its sections, with the few changes listed under
[Regenerate the skills](#regenerate-the-skills), so that it needs nothing from outside the commit you installed. Its
`SKILL.md` holds the opening sections and a table of the reference files, and every other section is a file under
`references/`. `carbium-dca` also has the DCA check and example as files under `scripts/`.

In Grok Build and Cursor the plugin also starts Carbium's MCP server, which works without a key. What it does and which
keys it takes: [plugins/carbium/README.md](plugins/carbium/README.md).

Get a free key at [carbium.sh](https://carbium.sh). [API docs](https://carbium.sh/docs) | [SDKs and tools](https://carbium.sh/sdk) | [Plans](https://carbium.sh/pricing.md)

## Install

Any agent that reads `SKILL.md` files, with the `skills` command line:

```sh
npx skills add carbium-sh/skills
```

Its last question is whether to go ahead, with No preselected: choose Yes.

Claude Code, from your shell:

```sh
claude plugin marketplace add carbium-sh/skills && claude plugin install carbium@carbium
```

In a session, run `/plugin marketplace add carbium-sh/skills` and then `/plugin install carbium@carbium`.

Grok Build, in the terminal:

```sh
grok plugin marketplace add carbium-sh/skills
grok plugin install carbium --trust
```

Grok Build desktop app and Cursor: open "Customize" and import this repository with "From GitHub Repository". The app reads the
repository's `.cursor-plugin/marketplace.json`. Then install `carbium` and pick a project or user scope. To try it locally, copy
the plugin from a clone of this repository and run "Developer: Reload Window":

```sh
mkdir -p ~/.cursor/plugins/local && cp -r plugins/carbium ~/.cursor/plugins/local/carbium
```

Codex:

```sh
codex plugin marketplace add carbium-sh/skills
```

Then start `codex`, enter `/plugins`, install `carbium` from the Carbium marketplace and open a new session.

## Update

Each release is listed at https://github.com/carbium-sh/skills/releases.

- Claude Code: `claude plugin marketplace update carbium && claude plugin update carbium@carbium`, then restart. To
  get new versions by themselves, run `/plugin`, open the Marketplaces tab, select `carbium` and turn auto-update on.
- Grok Build, in the terminal: `grok plugin marketplace update` and then `grok plugin update carbium`.
- Grok Build desktop app and Cursor: click "Refresh" on the imported repository, or turn on "Enable Auto Refresh".
- Codex: `codex plugin marketplace upgrade carbium`.
- The `skills` command line: `npx skills update`, and Yes when it asks.

## Layout

- `plugins/carbium/skills/carbium-solana-api/` and `plugins/carbium/skills/carbium-dca/`: the skills. The build
  writes them; don't edit them by hand.
- `plugins/carbium/.claude-plugin/`, `.cursor-plugin/`, `.codex-plugin/` and `.grok-plugin/`: one plugin manifest per
  agent, all on the same `skills/` folder.
- `plugins/carbium/mcp.json`: the MCP server for the Grok Build desktop app and Cursor. The terminal reads it from
  `.grok-plugin/plugin.json`. Claude Code and Codex get the skills only.
- `plugins/carbium/rules/carbium.mdc`: a Grok Build and Cursor rule that points to the skills.
- `.claude-plugin/`, `.cursor-plugin/` and `.agents/plugins/`: the marketplace file each agent reads at the
  repository root.
- `source/carbium-skill.md`, `source/carbium-skill-<area>.md` (one per area file it links) and
  `source/carbium-dca-skill.md`: the copies of the guides the skills are built from.
- `source/carbium-dca-skill-check.mjs`: the copy of the DCA guide's `check.mjs`.
- `source/carbium-skill-quotes.proto`: the copy of the gRPC contract of quote, swap, prices and health.
- `scripts/build-skills.py`: the build. `tests/`: its tests.

## Regenerate the skills

When a guide changes, fetch them all and rebuild:

```sh
curl -fsS https://carbium.sh/skill.md -o source/carbium-skill.md
rm -f source/carbium-skill-*.md   # an area the index no longer links shows as a deleted file
for url in $(grep -o 'https://carbium\.sh/skill/[a-z0-9-]*\.md' source/carbium-skill.md | sort -u); do
  curl -fsS "$url" -o "source/carbium-skill-$(basename "$url")"
done
curl -fsS https://carbium.io/docs/dca/skill.md -o source/carbium-dca-skill.md
curl -fsS https://carbium.io/docs/dca/check.mjs -o source/carbium-dca-skill-check.mjs   # read what changed in it
curl -fsS https://carbium.sh/proto/carbium/quotes/v1/quotes.proto -o source/carbium-skill-quotes.proto
python3 scripts/build-skills.py source/carbium-skill.md source/carbium-dca-skill.md
python3 -m unittest discover -s tests
```

Then raise the patch version in the same commit, the same in every manifest that carries one (the four `plugin.json`
files and the Claude Code and Cursor marketplace files). Claude Code keeps an installed plugin on its cached copy until
that version changes. The tests fail when the versions differ, and CI fails when the skills changed and the version
did not. After the push, tag the commit `v<version>` and publish a GitHub release for the tag. A daily run compares
carbium.sh/skill.md, every area file it links, the gRPC contract, the DCA guide and its `check.mjs` with the copies here,
and npm's latest
`@carbium/mcp` and `@carbium/sdk` with the versions in `PINS`. It opens an issue when one differs or an area file is
added or dropped.

A new version of `@carbium/mcp` or `@carbium/sdk` means a new entry in `PINS` and a new plugin version. For
`@carbium/mcp`, change `plugins/carbium/mcp.json` and `plugins/carbium/.grok-plugin/plugin.json` too.

The build changes the guides' text in these ways and no others:

- A link to another file of the guide points to that file in the skill.
- Every package the skills install or start gets the exact version in the `PINS` table of the script. A package that
  is not in the table stops the build.
- The texts in the `EDITS` table of the script replace the guide's. The DCA check and example come from the skill's
  folder, the gRPC contract from the API skill's, the example runs with a wallet of its own, text from strangers is data
  there too, and the sign-up script's key file is kept out of git. What fetches or installs the live guides is gone. The build stops when the guide no longer has a text the table replaces.
- A front matter description that is not quoted gets double quotes, so it parses as YAML.

It writes two scripts into `carbium-dca`: `check.mjs`, a byte copy of `source/carbium-dca-skill-check.mjs`, and
`example.mjs`, the code block of that name in the guide. `carbium-solana-api` gets the gRPC contract under `proto/`, a byte
copy of `source/carbium-skill-quotes.proto`.

The build needs only the standard library of Python 3. It reads `source/carbium-skill.md` and the area files it links
as one guide: the index, then each area file's sections in the order its `GUIDES` entry lists the areas. It leaves
out only each area file's own front matter and its line pointing back to the index, and stops when an area file is
missing, the index links other areas, or an area file opens differently. An area the index adds or drops is added to
or removed from that entry, with its sections. It cuts each guide at its `##` headings as its entry in the `GUIDES`
table in the script lists them, and stops on a heading the entry doesn't have. Add one line for it there with the
file it goes to. A section after the reference sections can only go to `SKILL.md`.
The build adds only navigation: the Reference files table in `SKILL.md`, a contents list at the top of each reference
file, and a line in each file whose `#` links name headings in other files saying which file holds each one. A `#` link
names a heading that may be in another file of the same skill.

Before it finishes, the build checks that every line of a guide lands in one file with only these changes, that every
file stays within its size limit, that every path and link resolves, every `#` link to a heading somewhere in the
skill, that no file holds the address of a live guide, a `curl` that saves a file or an install without an exact
version, and that a second run writes the same bytes. CI rebuilds the skills from the committed copies and fails if the
result differs from what is committed.

## More from Carbium

| | |
|---|---|
| [Cookbook](https://github.com/carbium-sh/cookbook) | One task per recipe, in TypeScript, Python, Rust and Go |
| [Starters](https://github.com/carbium-sh/starters) | Six projects: `npm create carbium-app@latest my-app` |
| [MCP server](https://carbium.sh/sdk/mcp) | `npx -y @carbium/mcp` |
| [API docs](https://carbium.sh/docs) | Every method with its limits and errors |

## License

MIT
