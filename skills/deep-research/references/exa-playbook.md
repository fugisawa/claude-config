# Exa Playbook

Exa is a **neural search engine** built on embeddings and "next-link prediction": it predicts which links are most relevant to the *semantic meaning* of your query, not keyword matches. It maintains its own curated, high-quality index with specialized coverage of companies, people, scholarly publications, and personal sites. An internal router (`auto`) decides between neural and keyword retrieval per query.

> Checked against the Exa changelog on 02/12/2026 (https://exa.ai/docs/changelog). Parameters here age; the tool schema loaded in the session and that changelog are the authority.

## The single most important rule: query phrasing

Frame queries as if you're **describing a link to someone** — a natural-language description of the ideal page. Declarative statements outperform questions; many effective prompts end with a colon, mimicking how humans share links.

| Bad (keyword reflex) | Good (Exa-native) |
|---|---|
| `best restaurants SF` | `Here is the best restaurant in San Francisco:` |
| `LangGraph vs PydanticAI` | `In-depth engineering blog post comparing LangGraph and PydanticAI for production agent systems:` |
| `Lp(a) treatment 2026` | `Recent clinical review of emerging therapies targeting elevated lipoprotein(a):` |
| `what is RAG` | `This is the clearest technical explanation of retrieval-augmented generation:` |

Additional phrasing levers:
- Add qualifiers that describe the *kind* of page: "academic paper", "engineering blog post", "official documentation", "long-form investigative article", "contrarian take"
- Add tone/context modifiers: "skeptical", "practitioner-written", "peer-reviewed"
- Longer, semantically rich queries are fine — Exa thrives on them (unlike Tavily)

## MCP tools available

### `Exa:web_search_exa`
- `query` (required): natural-language description per above
- `numResults`: default 10; use 5 for targeted checks, 10+ for landscape mapping
- Category targeting via inline syntax: `category:company` for company research, `category:people` for non-public figures (LinkedIn-backed index). Use sparingly — most queries should omit category. (The underlying API also supports `publication`, `news`, `personal site`, `financial report` categories. `publication` replaced `research paper` in Jul 2026, and `pdf`, `github` and `tweet` are being deprecated. Only company/people work inline, so emulate the others through phrasing: "peer-reviewed research paper about…", "SEC filing or earnings report from…", "personal blog post by…")
- Returns highlights (token-efficient excerpts, ~10× fewer tokens than full text). If highlights are insufficient, follow up with `web_fetch_exa` on the best URLs.

### `Exa:web_fetch_exa`
- `urls`: **batch multiple URLs in one call** — never fetch one at a time
- `maxCharacters`: default 3000; raise to 6000–15000 only for the few sources that anchor the analysis

### `Exa:agent_run`
- Exa Agent (in the MCP since Jul 2026): runs a multi-step task to completion and returns its output. Route here for list-building, enrichment and research that must end in structured data — not for a single lookup, which `web_search_exa` answers faster and cheaper.
- One run per task. If a run was already started for the same task, wait for it or check it by its run ID; do not start a duplicate.
- Treat the output as one more source: verify its key rows with Tavily before they enter the synthesis.

### `web_search_advanced_exa` (opt-in, not connected by default)
- Adds explicit date ranges, domain filters, freshness control and subpage crawling to Exa search. It only appears when the server URL asks for it: `https://mcp.exa.ai/mcp?tools=web_search_exa,web_fetch_exa,web_search_advanced_exa,agent_run` (an explicit `tools` list replaces the defaults, so name every tool).
- If it is in the session, the first three items of "Where Exa is weaker" below stop applying.

## API-only features (not reachable through the MCP tools)

These need an API key and a script (`exa-py` or `curl`); `web_search_exa` accepts only `query` and `numResults`.

- **Search types**: the recommended ones are `lite`, `auto` and `deep` (Oct 2026). `fast`, `instant` and `deep-reasoning` are legacy.
- **Decisions** (02/12/2026): `decisions` on `/search` takes up to 100 closed questions (`noul` for yes/no, `choice`, `score`) and returns a probability for each, answered from the highlights of the top results, at no extra charge. A question can come back as a refusal. The probabilities are the vendor's claim until checked against a sample of known outcomes. Never a source for whether a norm is in force, for case law or for an exam answer key. The skill uses it in one place, the stop rule in `SKILL.md`, through `scripts/stop_check.py`.
- **Snapshot** (research preview): `contents.snapshotAsOf` returns the web as it was at a datetime, for backtests without leakage. Pay-as-you-go allows 100 requests and a rolling 5-month window.
- **Monitors**: scheduled searches deduplicated against earlier runs; a webhook is required.

## Where Exa shines (route here)

- Exploratory research where precise terminology is unknown
- Niche, semantically dense content: think pieces, engineering blogs, personal sites
- Entity research: companies (funding, competitors), people (background, expertise)
- Academic discovery by *describing* the paper you wish existed
- Finding "more like this" — pivot off a great source by describing it

## Where Exa is weaker (route to Tavily instead)

The first three items describe the default `web_search_exa`, which has no filter fields.

- Hard recency filters by exact date ranges (Tavily `start_date`/`end_date`)
- Country-boosted results (Tavily `country`)
- Strict domain inclusion/exclusion lists
- Crawling entire sites
- Proper-noun keyword lookups sometimes do better on Tavily/classic search — if Exa's neural results miss, rephrase or switch engines rather than repeating

## Anti-patterns

1. **Sending keyword queries.** The #1 failure mode for LLMs using Exa. Rephrase as a page description.
2. Repeating a near-identical query after poor results — rephrase substantively or switch engines.
3. Fetching full text of every result — use highlights first, fetch only the anchors.
4. Using category filters on general queries — categories narrow the index; omit unless the query is genuinely entity-centric.
