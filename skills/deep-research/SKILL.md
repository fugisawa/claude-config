---
name: deep-research
description: Advanced multi-phase research methodology powered by Exa (semantic/neural search) and Tavily (agentic search, extract, crawl) as primary instruments, with native web_search as fallback. Use whenever the user asks for deep research, thorough investigation, comprehensive analysis, literature review, market research, competitive analysis, due diligence, fact-finding, "pesquisa profunda", "investigue a fundo", "levante tudo sobre", or any task requiring systematic multi-source information gathering with verification and synthesis — even if they don't say "research" but want authoritative, well-sourced answers on complex topics. Also use when the user explicitly asks to search with Exa or Tavily. Do NOT use for single-fact lookups answerable in one search, nor for media coverage analysis (use repercussao-midiatica) or Big Tech intelligence reports (use bigtech-analyst), though this skill can power their retrieval layer. Do NOT use to obtain, open or verify ONE specific article (a pasted DOI, a PDF behind a paywall, "me consegue esse paper", "os números batem com o artigo?"): that is the `artigos-cientificos` skill; this one does the review, that one opens and checks the paper.
---

# Deep Research Skill

Systematic methodology for comprehensive research, built around a dual-engine retrieval core: **Exa** (neural/semantic search over a curated index) and **Tavily** (agentic search with built-in context engineering, extraction, and crawling). The two engines have complementary failure modes — running both in parallel and triangulating is the default posture, not an optimization.

## Core Philosophy

1. **Breadth** — cast a wide net across source types and *across engines*
2. **Depth** — drill into primary sources via extraction/crawling
3. **Verification** — cross-reference claims across independent sources *and* independent retrieval systems
4. **Synthesis** — distill findings into reflections as you go; connect them at the end
5. **Transparency** — clear provenance (URL + date + engine) for every claim
6. **Token discipline** — prefer highlights/chunks over raw dumps; distill, don't hoard

## Tool Stack & Routing

Always check whether the Exa and Tavily MCP tools are available (load via `tool_search` if deferred). They are the primary instruments; native `web_search`/`web_fetch` are the fallback when MCPs are unavailable or for quick sanity checks.

**Connected instruments (exact tool IDs):** Exa — `mcp__exa__web_search_exa`, `mcp__exa__web_fetch_exa`, `mcp__exa__agent_run`. Tavily — `mcp__tavily__tavily_search`, `mcp__tavily__tavily_extract`, `mcp__tavily__tavily_crawl`, `mcp__tavily__tavily_map`, `mcp__tavily__tavily_research`. Tertiary/fallback: Brave (`mcp__brave-search__brave_web_search`, if keyed) and native `WebSearch`/`WebFetch`.

**The tool schema loaded in the session is the authority on parameters, not this file.** Both vendors change parameters several times a year, and the MCP tool exposes fewer of them than the API does. If a parameter named here is missing from the schema, the schema wins — drop the parameter instead of retrying. This rule exists because the skill prescribed `topic: news` for months after the connected `tavily_search` stopped accepting it (measured 02/12/2026: its `topic` enum is `general` only, while the Tavily API still accepts `news` and `finance`).

| Need | First choice | Why |
|------|-------------|-----|
| Exploratory/conceptual discovery, "find me the best X about Y" | `Exa:web_search_exa` | Neural search excels when precise terms are unknown; finds semantically dense, niche content |
| Hard facts, news, current events, recency-sensitive | `Tavily:tavily_search` (`time_range`, or `start_date`/`end_date` for an exact window) | Date/domain filters, freshness control |
| Country-specific content (e.g. Brazilian regulatory/news) | `Tavily:tavily_search` with `country` + `search_depth: advanced` | Country boost only exists on Tavily |
| Academic papers | `Exa:web_search_exa` (describe the paper) + Tavily with `include_domains` (arxiv.org, scholar, journals) | Exa indexes 350M publications (API category `publication`, which replaced `research paper` in Jul 2026); Tavily pins domains |
| Companies / people / personal blogs | `Exa:web_search_exa` with `category:company` / `category:people` / personal-site phrasing | Exa's in-house specialized indexes |
| Full content of known URLs | `Exa:web_fetch_exa` (batch) or `Tavily:tavily_extract` (`query` reranks chunks; `extract_depth: advanced` for tables/LinkedIn/protected) | Both work; Tavily extract with `query` is more token-efficient for targeted needs |
| Whole docs site / multi-page source | `Tavily:tavily_crawl` with natural-language `instructions` | Only Tavily crawls |
| Managed end-to-end research (escalation) | `Tavily:tavily_research` (`mini` for narrow, `pro` for broad, `auto` when unsure) | Multi-angle search + synthesized cited report in one call |
| Multi-step research that must end in a list or a table (list-building, enrichment) | `Exa:agent_run` | Runs to completion and can return schema-validated output; never start a duplicate run for the same task |
| MCPs unavailable | native `web_search` + `web_fetch` | Fallback |

**Query style differs radically per engine — this matters more than any parameter:**
- **Exa**: write a semantically rich *description of the ideal page*, as if sharing a link. Declarative, often ending in a colon. ❌ `"LDL apheresis Brazil cost"` → ✅ `"Detailed clinical overview of LDL apheresis availability and cost in Brazil:"`
- **Tavily**: focused question or keyword query **under 400 characters**; break complex questions into multiple sub-queries fired in parallel.

Read `references/exa-playbook.md` and `references/tavily-playbook.md` before the first searches of a session — they contain the full parameter guidance, query patterns, and anti-patterns per engine.

## Research Workflow

```
Phase 1: Scope → Phase 2: Parallel Discovery → Phase 3: Deep Investigation
Phase 4: Verification → Phase 5: Synthesis → Phase 6: Deliverable
```

### Phase 1: Scope Definition

Decompose the query into atomic sub-questions; identify dimensions (historical, current, projections, expert, empirical, contrarian); define success criteria. Each sub-question becomes a Tavily sub-query AND an Exa page-description — write both phrasings up front.

### Phase 2: Parallel Discovery (dual-engine, 4–12 calls)

Fire Exa and Tavily **in parallel on each sub-question** (batch multiple tool calls in a single turn whenever possible):

- Exa: exploratory phrasing, `numResults` 5–10, rely on highlights
- Tavily: `search_depth: advanced` for high-precision questions, `basic` for landscape; add `time_range` or `start_date`/`end_date` for recency; `country` for geo-specific
- Contrarian pass: at least one query per engine targeting criticism/counterarguments
- Note where the engines *disagree or don't overlap* — that's signal, not noise

After each batch: **distill into 2–4 bullet reflections** (claim + source + confidence). Carry only reflections forward, not raw content. Deduplicate URLs across engines globally.

### Phase 3: Deep Investigation (5–20 calls)

Based on reflections: follow citation chains (extract the cited primary sources), expert deep-dives (Exa `category:people` / personal sites), data hunting (Tavily `include_domains` on official sources), gap filling, contradiction investigation. Use `tavily_extract` with a targeted `query` or `Exa:web_fetch_exa` to pull full content only from the 3–8 highest-value URLs. For documentation-heavy topics, one `tavily_crawl` of the canonical site often beats ten searches.

**Escalation rule**: if after Phase 2 the topic reveals itself as very broad (5+ substantial subtopics), consider delegating a slice to `Tavily:tavily_research` (model `pro`) and integrating its cited output as one more source — then verify its key claims independently with Exa. When the slice is a list to build or a table to fill rather than a report, delegate it to `Exa:agent_run` instead and verify its key rows with Tavily. Either way the delegated output is one more source, never the conclusion.

### Stop rule: when to quit searching a sub-question

Apply it to each sub-question after every discovery round (one round = one Exa + Tavily batch on that sub-question). The first row that matches decides.

| State of the sub-question | Do |
|---|---|
| Answered by a primary source, or by ≥2 independent sources | Stop searching. Extract the anchors. |
| Sources contradict each other on the answer | Do not close it and do not repeat discovery: investigate the contradiction (Phase 3). |
| 3 rounds done, or two consecutive rounds added no new domain or claim | Stop. Record the gap, with what was tried. |
| Anything else: "probably answered", answered in part, a single secondary source | Measure it (below) and follow the `action`. |

**Measuring.** `scripts/stop_check.py` runs one paid Exa search (about US$ 0.007) and asks Exa Decisions whether its results answer the sub-question. At most one measurement per sub-question per round, with no retry when it comes back `unmeasured`. A measurement is not a round.

```bash
python3 ~/.claude/skills/deep-research/scripts/stop_check.py \
  --question "<the sub-question, as a question>" --query "<Exa page description>" \
  --round <rounds already run> [--country BR]
```

| `action` | Do |
|---|---|
| `stop` | Stop searching. Extract the `source:` URLs it lists and confirm the claim there. |
| `search_again` | One more round, changed in substance: the other engine's strength, a domain filter, or the element the results lacked. Never the same query reworded. |
| `gap` | Stop. Record the gap. |
| `unmeasured` (no key, Exa failed, question refused) | Decide without the measurement: one more round if fewer than 3 were run, otherwise gap. |

A `warning:` line outranks `stop`. With the conflict warning, the sub-question goes to contradiction work. With the no-primary-source warning, the next round is the one aimed at the official source (Tavily `include_domains`); it counts toward the cap like any other round.

Three limits govern how far to trust the action:
- It judges the top Exa results for that one query, not the notes gathered so far, so a `gap` after good Tavily findings is overruled by those findings.
- The probabilities are the vendor's claim and the 0.70 threshold was chosen, not calibrated. Six probes with predictable answers behaved as expected on 04/12/2026; that is a sanity check, not a calibration.
- `stop` ends the search, never the verification: Phase 4 still applies. It is never a source for whether a norm is in force, for case law or for an exam answer key.

"Be thorough" or "don't stop early" from the user deepens verification and widens the sub-questions; it does not lift the 3-round cap. What the cap leaves open goes into the deliverable as a named gap.

### Phase 4: Source Verification

For each key claim: traceable to primary source? Confirmed by ≥2 independent sources (ideally surfaced by *different engines*)? Credible contradictions? Current? Bias/conflicts? Tavily relevance `score` < 0.5 is a weak-evidence flag. See `references/source-evaluation.md`.

### Phase 5: Synthesis

Cluster reflections by theme/timeline/perspective; build the narrative; tag confidence (High/Medium/Low/Uncertain); state limitations explicitly. Only now return to raw sources for exact figures and quotes for the deliverable. See `references/synthesis-patterns.md`.

### Phase 6: Deliverable

Use `scripts/research_tracker.py` to organize findings if the corpus is large. Formats in `references/report-templates.md`. For polished PDF briefings, hand off to the **briefing-designer** skill. Every claim cited with URL; methodology note listing engines and query count.

## Adaptive Patterns

| Topic Type | Engine emphasis |
|------------|----------------|
| Controversial | Both engines, contrarian queries mandatory, note affiliations |
| Technical/docs | Exa exploratory + `tavily_crawl` on official docs; version-aware queries |
| Current events | Tavily `time_range` or `start_date`/`end_date`; corroborate before asserting |
| Historical/academic | Exa scholarly-publication phrasing + Tavily `include_domains` academic |
| Market/competitive | Exa `category:company` + `category:financial report`; Tavily on sec.gov, IR pages |
| Brazil-specific | Tavily `country: Brazil` + `search_depth: advanced`; Exa for PT-BR think pieces |

## Quality Checkpoints

Before finalizing: all claims sourced? Both engines used (or fallback justified)? Conflicts addressed? Gaps acknowledged? Confidence stated? Primary sources traced? Reflections (not raw dumps) drove the synthesis? Methodology transparent?
