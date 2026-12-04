#!/usr/bin/env python3
"""Measured stop check for one research sub-question, using Exa Decisions.

One paid Exa search (about US$ 0.007) with three closed questions about its own results:
do they answer the sub-question (score 0-4), is one of them a primary source, do they
conflict. The script turns the probabilities into one action for the discovery loop:

    stop          the results answer it: stop searching, extract the listed sources
    search_again  not there yet and rounds remain: reformulate or switch engine
    gap           not there in the last round: record the gap instead of searching more
    unmeasured    no key, Exa failed or refused the question: use the unmeasured rules

What it measures is whether the top Exa results for THIS query answer the question. It does
not read the notes gathered so far, and its probabilities are the vendor's claim: the
thresholds below were chosen, not calibrated. It never replaces opening the source.

    stop_check.py --question "..." [--query "..."] [--round N] [--json]

The key comes from EXA_API_KEY or from mcpServers.exa.env.EXA_API_KEY in ~/.claude.json.
Exit codes: 0 a reading was produced, 1 a defect in this script, 2 bad arguments, 3 no key,
4 Exa failed. Every exit but 2 prints an `action:` line on stdout; with bad arguments the
script prints only the usage error, on stderr.
"""

from __future__ import annotations

import argparse
import http.client
import io
import json
import math
import os
import sys
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

EXA_URL = "https://api.exa.ai/search"
# Each socket operation may take this long; the whole body has the deadline below.
TIMEOUT_S = 60
DEADLINE_S = 90.0
MAX_BODY_BYTES = 5 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
ERROR_EXCERPT = 300
TITLE_SHOWN = 160
PROBABILITY_SUM_TOLERANCE = 0.05
COUNTRY_LETTERS = 2
HIDDEN_KEY = "<key>"

ANSWERS = "answers"
PRIMARY = "primary_source"
CONFLICT = "conflict"

# From the lowest level to the highest. The level number is the position in this list.
LEVELS = (
    "The results are not about the question",
    "The results are about the topic but do not answer the question",
    "The results answer only part of the question; a central element is missing",
    "The results answer the question, with a secondary detail missing",
    "The results answer the question directly and completely",
)
FIRST_ANSWERING_LEVEL = 3
LAST_OFF_LEVEL = 1

# Chosen, not calibrated: the cumulative probability a verdict needs on its side.
VERDICT_THRESHOLD = 0.70
FLAG_THRESHOLD = 0.50
MAX_ROUNDS = 3
SOURCES_SHOWN = 8

EXIT_OK = 0
EXIT_DEFECT = 1
EXIT_NO_KEY = 3
EXIT_EXA_FAILED = 4

STOP = "stop"
SEARCH_AGAIN = "search_again"
GAP = "gap"
UNMEASURED = "unmeasured"


class NoKey(RuntimeError):
    """There is no Exa key in the environment or in the configuration file."""


class ExaFailed(RuntimeError):
    """The Exa call gave no usable answer."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses every redirect: urllib would repeat the key header at the new address."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


@dataclass(frozen=True)
class Reading:
    """What Decisions said. None is a question it refused or answered out of shape."""

    p_answered: float | None
    p_not_answered: float | None
    primary_source: float | None
    conflict: float | None
    sources: tuple[tuple[str, str], ...]
    cost_usd: float | None


@dataclass(frozen=True)
class Outcome:
    action: str
    verdict: str
    reason: str
    warnings: tuple[str, ...]


def read_key(key_file: Path) -> str:
    from_env = os.environ.get("EXA_API_KEY", "").strip()
    if from_env:
        return _header_safe(from_env, "the environment")
    try:
        config = json.loads(key_file.read_text(encoding="utf-8"))
        key = config["mcpServers"]["exa"]["env"]["EXA_API_KEY"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise NoKey(f"no EXA_API_KEY in the environment or in {key_file}") from error
    if not isinstance(key, str) or not key.strip():
        raise NoKey(f"the EXA_API_KEY in {key_file} is empty")
    return _header_safe(key.strip(), str(key_file))


def _header_safe(key: str, origin: str) -> str:
    """A key with a line break or a non-ASCII character cannot travel in a header."""
    if not key.isascii() or not key.isprintable():
        raise NoKey(f"the EXA_API_KEY in {origin} has characters a header cannot carry")
    return key


def build_request(question: str, query: str, results: int, country: str | None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "query": query,
        "type": "auto",
        "numResults": results,
        "contents": {"highlights": True},
        "decisions": {
            "decisionPrompt": (
                "Judge only what the search results themselves state, not what is generally "
                f"known. The research question is: {question}"
            ),
            "questions": {
                ANSWERS: {
                    "type": "score",
                    "instructions": "How completely do the results answer the research question?",
                    "criteria": list(LEVELS),
                },
                PRIMARY: {
                    "type": "noul",
                    "instructions": (
                        "Is at least one result that answers the question a primary source?"
                    ),
                    "criteria": {
                        "true": "An official, original or first-hand source answers it",
                        "false": "Only secondary coverage, or nothing, answers it",
                    },
                },
                CONFLICT: {
                    "type": "noul",
                    "instructions": (
                        "Do the results give conflicting answers to the research question?"
                    ),
                    "criteria": {
                        "true": "Two or more results contradict each other on the answer",
                        "false": "The results agree, or do not answer at all",
                    },
                },
            },
        },
    }
    if country:
        body["userLocation"] = country
    return body


def call_exa(url: str, key: str, body: dict[str, Any], deadline_s: float) -> object:
    if not url.startswith(("http://", "https://")):
        raise ExaFailed("the Exa address is not http or https")
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-api-key": key,
            "User-Agent": "deep-research-stop-check/1",
        },
    )
    try:
        with _OPENER.open(request, timeout=TIMEOUT_S) as response:
            raw = _read_body(response, time.monotonic() + deadline_s)
    except urllib.error.HTTPError as error:
        raise ExaFailed(f"Exa answered {error.code}: {_excerpt(error, key)}") from error
    except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
        detail = _one_line(repr(error).replace(key, HIDDEN_KEY), ERROR_EXCERPT)
        raise ExaFailed(f"could not reach Exa: {detail}") from error
    try:
        return json.loads(raw)
    except (ValueError, RecursionError) as error:
        # Invalid JSON and bytes that are not text are ValueError; absurd nesting is the other.
        raise ExaFailed("Exa returned a body that is not JSON") from error


def _read_body(response: http.client.HTTPResponse, deadline: float) -> bytes:
    """The body, within a size limit and a total deadline. The socket timeout alone would
    let a server that sends one byte at a time hold the script forever."""
    chunks = []
    size = 0
    while True:
        chunk = response.read1(CHUNK_BYTES)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise ExaFailed("the Exa answer is too large to be a search result")
        if time.monotonic() > deadline:
            raise ExaFailed("the Exa answer did not finish before the deadline")
        chunks.append(chunk)


def _excerpt(error: urllib.error.HTTPError, key: str) -> str:
    """The start of the error body. If Exa echoes the key, it comes out masked."""
    try:
        body = error.read(MAX_BODY_BYTES).decode(errors="replace")
    except (http.client.HTTPException, OSError):
        return "(no readable body)"
    return _one_line(body.replace(key, HIDDEN_KEY), ERROR_EXCERPT)


def _one_line(text: str, limit: int) -> str:
    """Text from outside on one line: a line break in it could forge an `action:` line."""
    flat = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(flat.split())[:limit]


def _probability(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        return None
    return float(value)


def _score_sides(block: object) -> tuple[float | None, float | None]:
    """P(level >= answering) and P(level <= off).

    A level out of shape voids the question, and so do levels that do not add up to one:
    five ones would otherwise read as a certain answer.
    """
    if not isinstance(block, dict) or block.get("type") != "score":
        return None, None
    probabilities = block.get("probabilities")
    if not isinstance(probabilities, dict):
        return None, None
    levels = [_probability(probabilities.get(str(level))) for level in range(len(LEVELS))]
    if any(p is None for p in levels):
        return None, None
    numbers = [p for p in levels if p is not None]
    if abs(sum(numbers) - 1) > PROBABILITY_SUM_TOLERANCE:
        return None, None
    return sum(numbers[FIRST_ANSWERING_LEVEL:]), sum(numbers[: LAST_OFF_LEVEL + 1])


def _noul(block: object) -> float | None:
    if not isinstance(block, dict) or block.get("type") != "noul":
        return None
    return _probability(block.get("noul"))


def _sources(results: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(results, list):
        return ()
    found = []
    for item in results:
        if isinstance(item, dict) and isinstance(item.get("url"), str):
            title = item.get("title")
            shown = _one_line(title, TITLE_SHOWN) if isinstance(title, str) else ""
            found.append((_one_line(item["url"], ERROR_EXCERPT), shown))
    return tuple(found[:SOURCES_SHOWN])


def read_response(raw: object) -> Reading:
    """Checks the Exa answer field by field; it is data from outside."""
    decisions = raw.get("decisions") if isinstance(raw, dict) else None
    answers = decisions.get("answers") if isinstance(decisions, dict) else None
    if not isinstance(raw, dict) or not isinstance(answers, dict):
        raise ExaFailed("the Exa answer came without the decisions block")
    p_answered, p_not_answered = _score_sides(answers.get(ANSWERS))
    cost = raw.get("costDollars")
    return Reading(
        p_answered=p_answered,
        p_not_answered=p_not_answered,
        primary_source=_noul(answers.get(PRIMARY)),
        conflict=_noul(answers.get(CONFLICT)),
        sources=_sources(raw.get("results")),
        cost_usd=_plain_number(cost.get("total") if isinstance(cost, dict) else None),
    )


def _plain_number(value: object) -> float | None:
    """A finite number that is not negative; anything else is no cost, never a crash."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and number >= 0 else None


def decide(reading: Reading, round_number: int, max_rounds: int) -> Outcome:
    if reading.p_answered is None or reading.p_not_answered is None:
        return Outcome(UNMEASURED, "refused", "Decisions did not score the question", ())
    warnings = _warnings(reading)
    if reading.p_answered >= VERDICT_THRESHOLD:
        return Outcome(STOP, "answered", "the results answer the question", warnings)
    verdict = "not_answered" if reading.p_not_answered >= VERDICT_THRESHOLD else "partial"
    if round_number >= max_rounds:
        reason = f"still {verdict} in round {round_number} of {max_rounds}"
        return Outcome(GAP, verdict, reason, warnings)
    reason = f"{verdict} in round {round_number} of {max_rounds}"
    return Outcome(SEARCH_AGAIN, verdict, reason, warnings)


def _warnings(reading: Reading) -> tuple[str, ...]:
    warnings = []
    if reading.conflict is not None and reading.conflict >= FLAG_THRESHOLD:
        warnings.append("the results seem to conflict: investigate the contradiction first")
    if reading.primary_source is not None and reading.primary_source < FLAG_THRESHOLD:
        warnings.append("no primary source in sight: aim the next search at the official one")
    return tuple(warnings)


def _number(value: float | None) -> str:
    return "refused" if value is None else f"{value:.2f}"


def render_text(outcome: Outcome, reading: Reading | None) -> str:
    lines = [
        f"action: {outcome.action}",
        f"verdict: {outcome.verdict}",
        f"reason: {outcome.reason}",
    ]
    if reading is not None:
        lines += [
            f"p_answered: {_number(reading.p_answered)}",
            f"p_not_answered: {_number(reading.p_not_answered)}",
            f"p_primary_source: {_number(reading.primary_source)}",
            f"p_conflict: {_number(reading.conflict)}",
        ]
        if reading.cost_usd is not None:
            lines.append(f"cost_usd: {reading.cost_usd:.3f}")
        lines += [f"warning: {warning}" for warning in outcome.warnings]
        lines += [f"source: {url} | {title}" for url, title in reading.sources]
    return "\n".join(lines) + "\n"


def render_json(outcome: Outcome, reading: Reading | None) -> str:
    payload: dict[str, Any] = asdict(outcome)
    if reading is not None:
        payload.update(asdict(reading))
        payload["sources"] = [{"url": url, "title": title} for url, title in reading.sources]
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Measured stop check for one research sub-question (one paid Exa search).",
        epilog="Actions: stop, search_again, gap, unmeasured. Exit: 0 reading, 2 usage, "
        "3 no key, 4 Exa failed.",
    )
    parser.add_argument("--question", required=True, help="the sub-question, as a question")
    parser.add_argument("--query", help="Exa-style page description; default: the question")
    parser.add_argument("--round", type=int, default=1, help="discovery round already run")
    parser.add_argument("--max-rounds", type=int, default=MAX_ROUNDS)
    parser.add_argument("--results", type=int, default=10, help="results to judge, 1 to 20")
    parser.add_argument("--country", help="two-letter country for the search, such as BR")
    parser.add_argument("--json", action="store_true", help="print JSON instead of lines")
    arguments = parser.parse_args(argv)
    if not arguments.question.strip():
        parser.error("--question is empty")
    if arguments.round < 1 or arguments.max_rounds < 1:
        parser.error("--round and --max-rounds start at 1")
    if not 1 <= arguments.results <= 20:
        parser.error("--results goes from 1 to 20")
    if arguments.query is not None and not arguments.query.strip():
        parser.error("--query is empty")
    country = arguments.country
    if country is not None and not (len(country) == COUNTRY_LETTERS and country.isalpha()):
        parser.error("--country takes two letters, such as BR")
    return arguments


def measure(arguments: argparse.Namespace) -> tuple[Outcome, Reading | None, int]:
    url = os.environ.get("STOP_CHECK_EXA_URL", EXA_URL)
    key_file = os.environ.get("STOP_CHECK_KEY_FILE") or str(Path.home() / ".claude.json")
    deadline_s = float(os.environ.get("STOP_CHECK_DEADLINE_S") or DEADLINE_S)
    question = arguments.question.strip()
    body = build_request(
        question, (arguments.query or question).strip(), arguments.results, arguments.country
    )
    try:
        reading = read_response(call_exa(url, read_key(Path(key_file)), body, deadline_s))
    except (NoKey, ExaFailed) as error:
        print(f"stop_check: {error}", file=sys.stderr)
        code = EXIT_NO_KEY if isinstance(error, NoKey) else EXIT_EXA_FAILED
        return Outcome(UNMEASURED, "none", str(error), ()), None, code
    return decide(reading, arguments.round, arguments.max_rounds), reading, EXIT_OK


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        # A title the terminal cannot encode must not cost a reading that was paid for.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    arguments = parse_arguments(argv)
    render = render_json if arguments.json else render_text
    try:
        outcome, reading, code = measure(arguments)
    except Exception:  # noqa: BLE001 - the last line of defence keeps the exit contract
        traceback.print_exc()
        defect = Outcome(UNMEASURED, "none", "a defect in stop_check.py; see stderr", ())
        sys.stdout.write(render(defect, None))
        return EXIT_DEFECT
    sys.stdout.write(render(outcome, reading))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
