from __future__ import annotations

import re
from typing import NamedTuple

from app.schemas.retrieval import (
    RetrievalStrategy,
    RouterEnrich,
    RouteResult,
    RouterIntent,
    RouterWeights,
)
from app.services.retrieval import tuned_params
from app.services.retrieval.symbol_lookup import extract_query_identifiers

# Only messages that are nothing but small talk. A topic word alone says little: a repository can
# have a weather API or a movie model.
OUT_OF_SCOPE_RE = re.compile(
    r"^(?=.)"
    r"((hi|hello|hey|greetings|howdy|good\s+(morning|afternoon|evening))"
    r"(\s+(there|all|everyone|team|repogpt))?[\s,!.]*)?"
    r"(how\s+are\s+you(\s+(doing|today))*|what'?s\s+up|thanks?(\s+you)?(\s+(so|very)\s+much)?|"
    r"(what|how)('s|\s+is)\s+the\s+weather(\s+(like|today|now|in\s+\w+))*|"
    r"(tell|give)\s+me\s+an?\s+(\w+\s+)?joke|"
    r"write\s+(me\s+)?a\s+(poem|song|joke|story)(\s+(about|on|for)\s+[\w\s]+)?|"
    r"what\s+is\s+the\s+capital\s+of\s+[\w\s]+|who\s+won\s+[\w\s]+)?"
    r"[\s?!.]*$",
    re.IGNORECASE,
)

# General programming concepts (not referencing this repo)
GENERAL_CONCEPT_RE = re.compile(
    r"\b(what\s+is\s+a\s+(closure|decorator|generator|monad|pointer|goroutine|coroutine|promise)|"
    r"how\s+does\s+(quicksort|mergesort|binary\s+search|bubble\s+sort|dijkstra|garbage\s+collection)\s+work|"
    r"explain\s+(list\s+comprehension|big\s*o\s+notation|solid\s+principles|acid\s+properties)|"
    r"difference\s+between\s+(process\s+and\s+thread|stack\s+and\s+heap|interface\s+and\s+abstract\s+class))\b",
    re.IGNORECASE,
)

# The rules below are tried in the order of INTENT_RULES. They look for how people ask ("which file
# handles", "what happens when"), not for topics. eval/question_types.yaml measures them.
# A gap is at most 100 characters: an open one takes seconds on a very long message.
_CODE_UNIT = (
    r"(files?|class(es)?|functions?|methods?|modules?|folders?|director(y|ies)|components?|places?)"
)

# Installing, running and deploying. "Which packages ..." is about dependencies instead.
SETUP_RE = re.compile(
    r"\bhow\s+(to|do\s+(i|we|you)|can\s+(i|we)|should\s+(i|we))\s+(\w+\s+)?"
    r"(run|start|install|set\s*up|build|launch|deploy|configure|host)\b|"
    r"\b(best|quickest|easiest|right)\s+way\s+to\s+(\w+\s+and\s+)?"
    r"(run|start|install|set\s*up|build|launch|deploy|configure|initiali[sz]e)\b|"
    r"\b(docker\S*|kubernetes|virtualenv|prerequisites?)\b|\brequirements\.txt|\benv\s+vars?\b|"
    r"\b(command|script|(gradle|maven|npm|make)\s+(task|target|install|run)\w*)\b(?=.{0,100}\b(run|spin|rebuild|build|deploy\w*|hosting|install\w*|start)\b)|"
    r"\b(make|npm|pip|yarn)\s+(install|run)\b|\bspin\s+up\b|"
    r"\b(before|after)\s+(\w+\s+)?(running|starting|cloning|deploying)\b|\bconfig(uration)?\s+settings?\b|"
    r"\b(read|loaded|set|comes?)\s+from\s+(the\s+)?(environment|env)\b",
    re.IGNORECASE,
)

PACKAGES_RE = re.compile(r"\b(which|what)\s+(\w+\s+){0,2}(packages|dependencies)\b", re.IGNORECASE)

# A process with several steps
FLOW_RE = re.compile(
    r"\bstep(s)?\s*[- ]?by[- ]?\s*step\b|\bwhat\s+(steps|happens)\b|\blife\s*-?cycle\b|\btrac(e|es|ing)\b|"
    r"\b(in\s+)?(which|what)\s+order\b|\border\s+of\s+(operations|steps|execution)\b|"
    r"\b(exact|init\w*|whole|full|startup|call)\s+(sequence|order|path|chain|graph)\b|"
    r"\brequest\s+(path|flow)\b|\bexecution\s+(flow|path|order)\b|"
    r"\bflows?\s+(from|through|back|down|into|between|when|if|starting|after)\b|"
    r"\bhow\s+do(es)?\s+.{1,100}\s(flow|move|propagate|travel|reach|become|end\s+up|get\s+(from|to))\b|"
    r"\bhow\s+(is|are)\s+.{1,100}\s(from|when|after|once|until)\s|\bbubbles?\s+up\b|\ball\s+the\s+way\b|"
    r"\bwalk\s+me\s+through\s+(how|.{0,100}\b(process|sequence|steps|pipeline|flow|path|from))\b|"
    r"\bfrom\s+.{1,100}\s+(to|until|into|through)\s",
    re.IGNORECASE,
)

# The project as a whole
ARCHITECTURE_RE = re.compile(
    r"\barchitecture\b|\bhigh[\s-]*level\b|\bsystem\s+design\b|\bbig\s+picture\b|\bbird'?s[\s-]*eye\b|\boverview\s+of\b|"
    r"\btech(nology)?\s+stack\b|\b(which|what)\s+(\w+\s+){0,2}(languages?|frameworks?|technologies|databases?)\b|"
    r"\b(folder|director(y|ies)|repo(sitory)?|project|package|module|code(base)?)\s+(structure|layout|organi[sz]ation)\b|"
    r"\b(organi[sz]ed|structured|laid\s+out|split|divided)\b|"
    r"\b(main|top[\s-]*level)\s+(\w+\s+)?(components|parts|modules|building\s+blocks|pieces|packages)\b|"
    r"\b(fits?|works?|tied|ties?|tying)\s+(\w+\s+)?together\b|\bties?\s+everything\b|"
    r"\b(talk|relate|connect)\s+to\s+each\s+other\b|\bhow\s+do\s+.{1,100}\s(communicate|relate|interact)\b|"
    r"\bhow\s+.{1,100}\s+and\s+.{1,100}\s+talk\s+to\b|\bwhat\s+(exactly\s+)?separates\b",
    re.IGNORECASE,
)

# What one thing does, or why it is the way it is
EXPLAIN_RE = re.compile(
    r"\b(explain|clarify|why|walk\s+me\s+through|purpose\s+of|difference\s+between|reason(ing)?\s+(behind|why|for))\b|"
    r"\bwhat\s+(does|do|is|are)\s+.{1,100}\s(do|does|return|returns|mean|change|decide)\b|\bhow\s+does\s+.{1,100}\s+work\b|"
    r"\bhow\s+does\s+(the\s+)?`?\w+[._]\w",  # a name from the code, such as "Config.from_file"
    re.IGNORECASE,
)

# Who uses what
DEPENDENCY_RE = re.compile(
    r"\bdepend(s|ed|ents?|ing|encies)?\b|\bdependency\s+(on|of|graph|tree)\b|\b(module|package)\s+dependency\b|"
    r"\b(other|external|third[\s-]*party)\s+(packages?|modules?|librar(y|ies))\b|\bimport(s|ed|ing)?\b|\bcallers?\s+of\b|\bincoming\s+calls\b|"
    r"\b(used|called|invoked|referenced|required)\s+by\b|\b(gets?|is|are|being|ever|still)\s+(called|invoked)\b|"
    r"\b(who|what|which\s+\w+(\s+\w+)?)\s+(actually\s+|else\s+|already\s+)?(calls?|uses?|invokes?|needs?|references?|relies\s+on)\b|"
    r"\b(actually|directly|ever|still)\s+(calls?|uses?|used)\b|\b(any(one|body|thing)|files?|code)\s+(\S+\s+)?(uses?|using|calls?|calling)\b|"
    r"\bare\s+calling\b|\bpull(s|ing)?\s+(\w+\s+){0,3}(in|extra)\b",
    re.IGNORECASE,
)

LOCATE_RE = re.compile(
    r"\bwhere\b|"
    rf"\bfind\s+(the\s+)?({_CODE_UNIT}|symbol|interface|endpoint)\b|"
    rf"\b(which|what)\s+(\w+\s+)?{_CODE_UNIT}\s+(\w+\s+)?(contains?|defines?|implements?|has|have|holds?|handles?|registers?|is\s+responsible)\b|"
    rf"\bpoint\s+(me\s+)?(to|toward)\s+(the\s+)?(\w+\s+)?{_CODE_UNIT}\b|"
    r"\bshow\s+me\s+(the\s+)?(definition|implementation|code)\b|"
    r"\b(located|defined|implemented|sitting|living)\s+(in|inside|there|under|at)\b|\b(is|are|does)\s+(it|they)\s+(live\s+)?(in|inside)\b|"
    r"\b(find|locate)\s+(the\s+)?.{1,100}\b(logic|code|definition|implementation|function|class|file|list|handler)\b",
    re.IGNORECASE,
)

CONFIG_RE = re.compile(
    r"\benv(ironment)?\s+variables?\b|(?<!\w)\.env\b|\bconfig(uration)?\b|\bsettings\b|\binstall(ed|ing|ation)?\b|"
    r"\bset\s*up\b",
    re.IGNORECASE,
)

INTENT_RULES: tuple[tuple[RouterIntent, re.Pattern[str]], ...] = (
    ("dependency", PACKAGES_RE),
    ("config", SETUP_RE),
    ("flow", FLOW_RE),
    ("architecture", ARCHITECTURE_RE),
    ("explain", EXPLAIN_RE),
    ("dependency", DEPENDENCY_RE),
    ("locate", LOCATE_RE),
    ("config", CONFIG_RE),
)


class IntentSettings(NamedTuple):
    """How to search for one type of question."""

    strategy: RetrievalStrategy
    bm25: float
    symbols: bool
    graph: bool
    reason: str


INTENT_SETTINGS: dict[str, IntentSettings] = {
    "config": IntentSettings(
        "hybrid",
        0.5,
        True,
        False,
        "Retrieving configuration, deployment instructions, and environment setup.",
    ),
    "flow": IntentSettings(
        "hybrid_rerank",
        0.4,
        True,
        True,
        "Tracing execution flow and request lifecycle with graph expansion.",
    ),
    "architecture": IntentSettings(
        "vector",
        0.3,
        False,
        False,
        "Analyzing high-level repository architecture and module organization.",
    ),
    "dependency": IntentSettings(
        "hybrid",
        0.5,
        True,
        True,
        "Inspecting component dependencies and import connections with graph expansion.",
    ),
    "locate": IntentSettings(
        "hybrid_rerank",
        0.6,
        True,
        False,
        "Locating symbol definition or file implementation via symbol lookup.",
    ),
    "explain": IntentSettings(
        "hybrid_rerank",
        0.5,
        True,
        False,
        "Explaining codebase component implementation and functionality.",
    ),
}


def _truncate_reason(reason: str) -> str:
    """Ensures reason is at most 25 words."""
    words = reason.split()
    if len(words) <= 25:
        return reason
    return " ".join(words[:25])


def _route_by_rules(query: str) -> RouteResult:
    """Classifies user queries into intents, strategies, weights, and enrichments using deterministic rules."""
    q_clean = query.strip()
    identifiers = extract_query_identifiers(q_clean)

    # 1. Out of scope
    # Single spaces only: runs of spaces make this pattern very slow.
    if OUT_OF_SCOPE_RE.search(" ".join(q_clean.split())):
        return RouteResult(
            intent="out_of_scope",
            strategy="hybrid",
            weights=RouterWeights(bm25=0.5, vector=0.5),
            enrich=RouterEnrich(symbol_lookup=False, graph_expand=False),
            identifiers=[],
            search_queries=[q_clean],
            reason=_truncate_reason("Query is conversational or unrelated to the repository."),
        )

    # 2. General programming question
    if GENERAL_CONCEPT_RE.search(q_clean) and not any("." in i for i in identifiers):
        return RouteResult(
            intent="general",
            strategy="hybrid",
            weights=RouterWeights(bm25=0.5, vector=0.5),
            enrich=RouterEnrich(symbol_lookup=False, graph_expand=False),
            identifiers=[],
            search_queries=[q_clean],
            reason=_truncate_reason("General programming question not specific to this codebase."),
        )

    # 3. Questions about this repository
    text = " ".join(q_clean.split())
    intent: RouterIntent = next((i for i, rule in INTENT_RULES if rule.search(text)), "explain")
    if intent == "explain" and identifiers and len(q_clean.split()) <= 4:
        if not EXPLAIN_RE.search(q_clean):
            intent = "locate"  # only a name, such as "AuthService.login"
    settings = INTENT_SETTINGS[intent]
    return RouteResult(
        intent=intent,
        strategy=settings.strategy,
        weights=RouterWeights(bm25=settings.bm25, vector=round(1 - settings.bm25, 3)),
        enrich=RouterEnrich(
            symbol_lookup=settings.symbols and (intent != "explain" or bool(identifiers)),
            graph_expand=settings.graph,
        ),
        identifiers=identifiers,
        search_queries=[q_clean],
        reason=settings.reason,
    )


def route_heuristically(query: str) -> RouteResult:
    """Rule-based routing, with the word/meaning balance shifted by tuned parameters if any."""
    result = _route_by_rules(query)
    shift = tuned_params.weight_shift()
    if shift:
        vector = min(1.0, max(0.0, result.weights.vector + shift))
        result.weights = RouterWeights(bm25=round(1.0 - vector, 3), vector=round(vector, 3))
    return result
