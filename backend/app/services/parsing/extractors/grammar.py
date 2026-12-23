"""
One extractor for C#, C, C++, PHP, Ruby and Rust.

Their syntax trees differ mostly in the names of the nodes, so each language is a small table.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

import tree_sitter
import tree_sitter_language_pack as tslp

from app.services.parsing.extractors.base import BaseExtractor
from app.services.parsing.models import EntryPointHint, ParsedFile, SymbolInfo


@dataclass(frozen=True)
class Grammar:
    types: dict[str, str]  # node -> symbol kind
    callables: frozenset[str]
    # Nodes that are no symbol themselves but can hold some.
    containers: frozenset[str]
    imports: frozenset[str]
    # Types with these nodes count only with a body: in C, "struct node x;" just uses the type.
    needs_body: frozenset[str] = field(default_factory=frozenset)


_C_TYPES = {"struct_specifier": "struct", "union_specifier": "struct", "enum_specifier": "enum"}
_C_CONTAINERS = frozenset(
    {
        "preproc_if",
        "preproc_ifdef",
        "preproc_else",
        "type_definition",
        "declaration",
        "namespace_definition",
        "declaration_list",
        "field_declaration_list",
        "linkage_specification",
        "template_declaration",
    }
)
_CPP_TYPES = {**_C_TYPES, "class_specifier": "class"}

GRAMMARS: dict[str, Grammar] = {
    "c": Grammar(
        types=_C_TYPES,
        callables=frozenset({"function_definition"}),
        containers=_C_CONTAINERS,
        imports=frozenset({"preproc_include"}),
        needs_body=frozenset(_C_TYPES),
    ),
    "cpp": Grammar(
        types=_CPP_TYPES,
        callables=frozenset({"function_definition"}),
        containers=_C_CONTAINERS,
        imports=frozenset({"preproc_include"}),
        needs_body=frozenset(_CPP_TYPES),
    ),
    "csharp": Grammar(
        types={
            "class_declaration": "class",
            "record_declaration": "class",
            "interface_declaration": "interface",
            "struct_declaration": "struct",
            "enum_declaration": "enum",
        },
        callables=frozenset({"method_declaration", "constructor_declaration"}),
        containers=frozenset({"namespace_declaration", "declaration_list", "preproc_if"}),
        imports=frozenset({"using_directive"}),
    ),
    "php": Grammar(
        types={
            "class_declaration": "class",
            "trait_declaration": "class",
            "interface_declaration": "interface",
            "enum_declaration": "enum",
        },
        callables=frozenset({"function_definition", "method_declaration"}),
        containers=frozenset(
            {
                "namespace_definition",
                "compound_statement",
                "if_statement",  # if (!function_exists('helper')) { function helper() ... }
                "declaration_list",
                "enum_declaration_list",
            }
        ),
        imports=frozenset({"namespace_use_declaration", "expression_statement"}),
    ),
    # shortcut: Rails loads classes by name, without "require", so a Rails app gets few import
    # links; resolve constants to files (User -> app/models/user.rb) if users ask for it.
    "ruby": Grammar(
        types={"class": "class", "module": "class"},
        callables=frozenset({"method", "singleton_method"}),
        containers=frozenset({"body_statement", "call", "argument_list", "do_block", "block"}),
        imports=frozenset({"call"}),
    ),
    "rust": Grammar(
        types={
            "struct_item": "struct",
            "union_item": "struct",
            "enum_item": "enum",
            "trait_item": "interface",
        },
        callables=frozenset({"function_item", "function_signature_item", "macro_definition"}),
        containers=frozenset({"impl_item", "mod_item", "declaration_list"}),
        imports=frozenset({"use_declaration", "mod_item"}),
    ),
}

_COMMENTS = {"comment", "line_comment", "block_comment"}
_COMMENT_MARKS = re.compile(
    r"^\s*(?:/\*+!?|\*+/|//[/!]?|\*|#+)[ \t]?|\s*\*+/\s*$|</?\w+>", re.MULTILINE
)
# The C++ parser does not know a project's macros, and one of these can hide a whole file from it:
# "BEGIN_NAMESPACE" on its own line, or the middle word of "class API_EXPORT Order {".
_CPP_MACROS = re.compile(
    r"^[ \t]*[A-Z_][A-Z0-9_]{3,}(?:\([^()\n]*\))?[ \t]*$"
    r"|(?<=class )[A-Z][A-Z0-9_]+(?:\([^()\n]*\))?(?=\s+\w+\s*(?:final\s*)?[:{])"
    r"|(?<=struct )[A-Z][A-Z0-9_]+(?:\([^()\n]*\))?(?=\s+\w+\s*(?:final\s*)?[:{])",
    re.MULTILINE,
)
_PHP_INCLUDE = re.compile(r"^(?:require|include)(?:_once)?\b[^;'\"]*['\"]/?([^'\"]+)['\"]")
_RUST_GROUP = re.compile(r"^(.*?)(?:::)?\{(.*)\}$", re.DOTALL)


def _rust_paths(text: str) -> list[str]:
    """``a::{b, c::{self, D}}`` as the single paths ``a::b``, ``a::c`` and ``a::c::D``."""
    text = re.sub(r"\s+as\s+\w+$", "", text.strip())
    group = _RUST_GROUP.match(text)
    if not group:
        return [text.removesuffix("::self").removesuffix("::*")] if text else []
    prefix, inner = group[1].strip(), group[2]
    parts, depth, start = [], 0, 0
    for i, char in enumerate(inner + ","):
        depth += (char == "{") - (char == "}")
        if char == "," and depth == 0:
            parts.append(inner[start:i].strip())
            start = i + 1
    return [
        path
        for part in parts
        if part
        for path in (
            [prefix] if part == "self" else _rust_paths(f"{prefix}::{part}" if prefix else part)
        )
    ]


class GrammarExtractor(BaseExtractor):
    def __init__(self, grammar: str, language: str | None = None) -> None:
        self.grammar = GRAMMARS[grammar]
        self.grammar_name = grammar
        self.language = language or grammar
        self.parser = tslp.get_parser(grammar)

    def extract(self, source: str, path: str = "") -> ParsedFile:
        raw = source.encode("utf-8")
        code = raw
        if self.grammar_name in ("c", "cpp"):
            # Spaces of the same length, so every position still fits the original text.
            code = _CPP_MACROS.sub(lambda m: " " * len(m[0]), source).encode("utf-8")
        root = self.parser.parse(code).root_node

        def text(node: tree_sitter.Node | None) -> str:
            return raw[node.start_byte : node.end_byte].decode("utf-8", "replace") if node else ""

        symbols: list[SymbolInfo] = []
        imports: list[str] = []
        hints: list[EntryPointHint] = []

        def visit(node: tree_sitter.Node, parent: str | None, depth: int) -> None:
            if depth > 60:  # generated code can be nested deeper than Python can recurse
                return
            for child in node.named_children:
                if child.type in self.grammar.imports:
                    imports.extend(self._imports(child, text))
                kind = self.grammar.types.get(child.type)
                is_callable = child.type in self.grammar.callables
                body = child.child_by_field_name("body")
                if kind and (body or child.type not in self.grammar.needs_body):
                    name = text(child.child_by_field_name("name")) or self._typedef_name(
                        child, text
                    )
                    if name:
                        symbols.append(self._symbol(child, name, kind, parent, text))
                    if body:
                        visit(body, name or parent, depth + 1)
                elif is_callable:
                    name, owner = self._callable_name(child, text)
                    owner = owner or parent
                    if name:
                        kind = "method" if owner else "function"
                        symbols.append(self._symbol(child, name, kind, owner, text))
                        if name.lower() == "main" and self.grammar_name in (
                            "c",
                            "cpp",
                            "csharp",
                            "rust",
                        ):
                            hints.append(
                                EntryPointHint("Main function", child.start_point[0] + 1, name)
                            )
                elif child.type in self.grammar.containers:
                    owner = parent
                    if child.type == "impl_item":  # Rust: the methods of a type
                        owner = re.sub(r"<.*", "", text(child.child_by_field_name("type")))
                    visit(child, owner, depth + 1)

        visit(root, None, 0)
        imports = sorted(set(imports))
        total = source.removesuffix("\n").count("\n") + 1 if source.strip() else 0
        first = next(iter(root.named_children), None)
        if first and first.type == "php_tag":
            first = first.next_named_sibling
        about = self._clean(text(first)) if first and first.type in _COMMENTS else None
        return ParsedFile(
            path=path,
            language=self.language,
            symbols=symbols,
            imports=imports,
            module_docstring=about,
            entry_point_hints=hints,
            leftover_ranges=self._leftovers(symbols, source.split("\n"), total),
            card=self.build_file_card(path, self.language, about, imports, symbols),
        )

    @staticmethod
    def _clean(comment: str) -> str:
        return _COMMENT_MARKS.sub("", comment).strip()

    def _symbol(self, node, name, kind, parent, text) -> SymbolInfo:  # type: ignore[no-untyped-def]
        body = node.child_by_field_name("body")
        whole = node.parent if node.parent and node.parent.type == "template_declaration" else node
        head = text(node)[: body.start_byte - node.start_byte] if body else text(node)
        docstring = self._comment_above(whole, text)
        above = next(iter(node.named_children), None)
        if above and above.type == "attributes":  # Rust: "///" and "#[...]" are part of the item
            head = head[len(text(above)) :]
            comments = [self._clean(text(c)) for c in above.named_children if "comment" in c.type]
            docstring = "\n".join(c for c in comments if c) or docstring
        if not body and self.grammar_name == "ruby":
            head = head.split("\n")[0].split(";")[0]
        # Bytes and characters differ in non-English code, so the cut can be a little late.
        signature = " ".join(head.split())[:300].rstrip(" {;=>")
        return SymbolInfo(
            name=name,
            qualified_name=f"{parent}.{name}" if parent else name,
            kind=kind,
            signature=signature or name,
            start_line=whole.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            language=self.language,
            docstring=docstring,
            parent=parent,
            exported=not re.search(r"\b(?:private|static)\b", signature)
            if self.grammar_name != "rust"
            else signature.startswith("pub"),
        )

    def _comment_above(self, node, text) -> str | None:  # type: ignore[no-untyped-def]
        lines: list[str] = []
        below, above = node, node.prev_named_sibling
        while above and above.end_point[0] + 1 >= below.start_point[0]:
            if above.type in _COMMENTS:
                lines.insert(0, self._clean(text(above)))
            elif above.type != "attribute_item":  # Rust: #[derive(...)] sits in between
                break
            below, above = above, above.prev_named_sibling
        return "\n".join(line for line in lines if line) or None

    @staticmethod
    def _typedef_name(node, text) -> str:  # type: ignore[no-untyped-def]
        """``typedef struct { ... } point_t;`` has its name after the body."""
        if node.parent and node.parent.type == "type_definition":
            return str(text(node.parent.child_by_field_name("declarator")))
        return ""

    def _callable_name(self, node, text) -> tuple[str, str | None]:  # type: ignore[no-untyped-def]
        named = node.child_by_field_name("name")
        if named or self.grammar_name not in ("c", "cpp"):
            return text(named), None
        # C hides the name inside the declarator: "char *shop::Order::name(void)".
        inner = node.child_by_field_name("declarator")
        while inner and inner.type != "function_declarator":
            inner = inner.child_by_field_name("declarator") or next(
                iter(inner.named_children), None
            )
        full = text(inner.child_by_field_name("declarator")) if inner else ""
        *scope, name = re.sub(r"<[^<>]*>", "", full).split("::")
        return name.strip(), scope[-1] if scope else None

    def _imports(self, node, text) -> Iterator[str]:  # type: ignore[no-untyped-def]
        code = text(node)
        if node.type == "preproc_include":
            # <vector> keeps its brackets: it is not looked up next to the file.
            yield text(node.child_by_field_name("path")).strip('"')
        elif node.type == "using_directive":
            yield re.sub(r"^.*=|\b(?:global|using|static|unsafe)\b|[\s;]", "", code)
        elif node.type == "namespace_use_declaration":
            used = re.sub(r"^use\s+|\b(?:function|const)\s+|\s+as\s+\w+|[\s;]", "", code)
            prefix, _, group = used.partition("{")
            for name in (group.rstrip("}") if group else prefix).split(","):
                if name:
                    yield (prefix + name if group else name).lstrip("\\")
        elif node.type == "expression_statement":
            included = _PHP_INCLUDE.match(code)
            if included:
                yield f"./{included[1]}"
        elif node.type == "call":
            called = re.match(r"(require|require_relative)\b[\s(]*['\"]([^'\"#]+)['\"]", code)
            if called:
                yield f"./{called[2]}" if called[1] == "require_relative" else called[2]
        elif node.type == "use_declaration":
            yield from _rust_paths(text(node.child_by_field_name("argument")))
        elif node.type == "mod_item" and not node.child_by_field_name("body"):
            yield f"self::{text(node.child_by_field_name('name'))}"

    @staticmethod
    def _leftovers(
        symbols: list[SymbolInfo], lines: list[str], total: int
    ) -> list[tuple[int, int]]:
        """Line ranges outside every function: routes, settings, fields, templates. The search
        must find that code too."""
        covered = [False] * (total + 1)
        for s in symbols:
            if s.kind in ("function", "method"):
                covered[s.start_line : s.end_line + 1] = [True] * (s.end_line + 1 - s.start_line)
        ranges: list[tuple[int, int]] = []
        start = None
        for line in range(1, total + 2):
            free = line <= total and not covered[line]
            if free and start is None:
                start = line
            elif not free and start is not None:
                # Closing brackets and single lines are not worth a search result.
                if sum(len(t.strip()) > 3 for t in lines[start - 1 : line - 1]) >= 3:
                    ranges.append((start, line - 1))
                start = None
        return ranges
