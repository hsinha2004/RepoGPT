"""C#, C, C++, PHP, Ruby and Rust: symbols, imports, searchable text and links between files."""

import pytest

from app.services.analysis.entry_points import EntryPointDetector
from app.services.chunking.chunker import CodeChunker
from app.services.graph.builder import GraphBuilder
from app.services.graph.resolvers import get_import_resolver
from app.services.ingestion.filter import classify_file_kind, detect_language
from app.services.parsing.registry import PARSER_GRAMMARS, ParserRegistry

registry = ParserRegistry()

CSHARP = """using System;
using Shop.Orders;
using Json = Newtonsoft.Json.JsonConvert;

namespace Shop.Api
{
    /// <summary>Takes orders.</summary>
    [ApiController]
    public class OrderController : ControllerBase
    {
        private readonly IOrders _orders;
        public string Currency { get; set; } = "EUR";
        public const int MaxItems = 50;

        public OrderController(IOrders orders) { _orders = orders; }

        // Creates one order.
        [HttpPost]
        public async Task<Order> Create(OrderDto dto)
        {
            return await _orders.Add(dto);
        }
    }

    public interface IOrders { Task<Order> Add(OrderDto dto); }
    public record OrderDto(string Sku, int Count);
    public enum State { New, Paid }
}
"""

C = """#include <stdio.h>
#include "util/list.h"

/* A point on the map. */
typedef struct {
    int x;
    int y;
} point_t;

struct node { struct node *next; };

static const char *NAMES[] = {
    "north",
    "south",
    "east",
};

/**
 * Adds two numbers.
 */
int add(int a, int b)
{
    struct node n;
    return a + b;
}

char *name_of(point_t *p) { return NAMES[p->x]; }

int main(void) { return add(1, 2); }
"""

CPP = """#include <vector>
#include "shop/order.hpp"

namespace shop {

// Holds the lines of an order.
template <typename T>
class Basket {
public:
    Basket() {}
    void add(const T& item) { items_.push_back(item); }
    int size() const;
private:
    std::vector<T> items_;
};

int Order::total() const { return 1; }

}  // namespace shop

int main() { return 0; }
"""

PHP = """<?php
// Order handling.
namespace App\\Http;

use App\\Models\\User;
use App\\Services\\{Mailer, Billing as Bill};
use function App\\helper;

require_once __DIR__ . '/bootstrap.php';

Route::get('/orders', [OrderController::class, 'index']);
Route::post('/orders', [OrderController::class, 'store']);
Route::get('/health', fn () => 'ok');

/** Shows orders. */
class OrderController extends Controller
{
    use Loggable;
    private $limit = 10;

    /**
     * Lists all orders.
     */
    public function index(Request $request): array
    {
        return User::all();
    }
}

if (!function_exists('money')) {
    function money($cents) { return $cents / 100; }
}
"""

RUBY = """require 'json'
require 'shop/order'
require_relative '../lib/money'

# Orders in the shop.
module Shop
  class OrdersController < ApplicationController
    before_action :login
    has_many :items
    validates :name, presence: true

    # Lists all orders.
    def index
      render json: Order.all
    end

    def self.build(name)
      new(name)
    end

    private def secret = 42
  end
end
"""

RUST = """//! The order service.
use std::collections::HashMap;
use crate::db::{self, Pool, models::{Order, User as U}};
use super::money;
mod routes;

/// One order.
#[derive(Debug)]
pub struct Order { pub id: u32 }

pub trait Store { fn save(&self, o: &Order); }

impl<T> Store for Memory<T> {
    fn save(&self, o: &Order) { println!("{}", o.id); }
}

impl Order {
    /// Makes an order.
    pub fn new(id: u32) -> Self { Order { id } }
}

#[tokio::main]
async fn main() { }

#[cfg(test)]
mod tests {
    #[test]
    fn works() { assert!(true); }
}
"""


def parse(path, source):
    parsed = registry.parse_file(source, path)
    return parsed, {(s.parent, s.name, s.kind) for s in parsed.symbols}


def doc(parsed, name):
    return next(s.docstring for s in parsed.symbols if s.name == name)


def signature(parsed, name):
    return next(s.signature for s in parsed.symbols if s.name == name)


def test_csharp():
    parsed, names = parse("Api/OrderController.cs", CSHARP)
    assert parsed.language == "csharp"
    assert names == {
        (None, "OrderController", "class"),
        ("OrderController", "OrderController", "method"),
        ("OrderController", "Create", "method"),
        (None, "IOrders", "interface"),
        ("IOrders", "Add", "method"),
        (None, "OrderDto", "class"),
        (None, "State", "enum"),
    }
    assert parsed.imports == ["Newtonsoft.Json.JsonConvert", "Shop.Orders", "System"]
    assert doc(parsed, "OrderController") == "Takes orders."
    assert doc(parsed, "Create") == "Creates one order."
    assert signature(parsed, "Create").endswith("public async Task<Order> Create(OrderDto dto)")


def test_c():
    parsed, names = parse("src/map.c", C)
    assert names == {
        (None, "point_t", "struct"),
        (None, "node", "struct"),
        (None, "add", "function"),
        (None, "name_of", "function"),
        (None, "main", "function"),
    }
    assert parsed.imports == ["<stdio.h>", "util/list.h"]
    assert doc(parsed, "add") == "Adds two numbers."
    assert signature(parsed, "add") == "int add(int a, int b)"
    assert [h.reason for h in parsed.entry_point_hints] == ["Main function"]


def test_a_c_header_with_a_class_is_read_too():
    parsed, names = parse(
        "include/basket.h", "class Basket { public: int size() { return 1; } };\n"
    )
    assert parsed.language == "c"
    assert names == {(None, "Basket", "class"), ("Basket", "size", "method")}


def test_cpp():
    parsed, names = parse("src/basket.cpp", CPP)
    assert names == {
        (None, "Basket", "class"),
        ("Basket", "Basket", "method"),
        ("Basket", "add", "method"),
        ("Order", "total", "method"),
        (None, "main", "function"),
    }
    assert parsed.imports == ["<vector>", "shop/order.hpp"]
    assert doc(parsed, "Basket") == "Holds the lines of an order."


def test_cpp_macros_do_not_hide_code():
    source = """
FMT_BEGIN_NAMESPACE
namespace detail {
int width(int x) { return x; }
}
class API_EXPORT Window { public: void open() { } };
FMT_END_NAMESPACE
"""
    _, names = parse("src/window.cpp", source)
    assert {n for _, n, _ in names} >= {"width", "Window", "open"}


def test_php():
    parsed, names = parse("app/Http/OrderController.php", PHP)
    assert names == {
        (None, "OrderController", "class"),
        ("OrderController", "index", "method"),
        (None, "money", "function"),
    }
    assert parsed.imports == [
        "./bootstrap.php",
        "App\\Models\\User",
        "App\\Services\\Billing",
        "App\\Services\\Mailer",
        "App\\helper",
    ]
    assert doc(parsed, "index") == "Lists all orders."
    assert parsed.module_docstring == "Order handling."


def test_ruby():
    parsed, names = parse("app/controllers/orders_controller.rb", RUBY)
    assert names == {
        (None, "Shop", "class"),
        ("Shop", "OrdersController", "class"),
        ("OrdersController", "index", "method"),
        ("OrdersController", "build", "method"),
        ("OrdersController", "secret", "method"),
    }
    assert parsed.imports == ["./../lib/money", "json", "shop/order"]
    assert doc(parsed, "index") == "Lists all orders."
    assert signature(parsed, "build") == "def self.build(name)"


def test_rust():
    parsed, names = parse("src/main.rs", RUST)
    assert names == {
        (None, "Order", "struct"),
        (None, "Store", "interface"),
        ("Store", "save", "method"),
        ("Memory", "save", "method"),
        ("Order", "new", "method"),
        (None, "main", "function"),
        (None, "works", "function"),
    }
    assert parsed.imports == [
        "crate::db",
        "crate::db::Pool",
        "crate::db::models::Order",
        "crate::db::models::User",
        "self::routes",
        "std::collections::HashMap",
        "super::money",
    ]
    assert doc(parsed, "Order") == "One order."
    assert doc(parsed, "new") == "Makes an order."
    assert signature(parsed, "Order") == "pub struct Order"
    assert signature(parsed, "new") == "pub fn new(id: u32) -> Self"
    assert signature(parsed, "main") == "async fn main()"
    assert next(s.exported for s in parsed.symbols if s.name == "Order")


@pytest.mark.parametrize(
    ("path", "source", "outside"),
    [
        ("a/OrderController.cs", CSHARP, "MaxItems"),
        ("a/map.c", C, '"south"'),
        ("a/basket.cpp", CPP, "items_;"),
        ("a/OrderController.php", PHP, "Route::post"),
        ("a/orders_controller.rb", RUBY, "validates :name"),
        ("a/main.rs", RUST, "HashMap"),
    ],
    ids=["csharp", "c", "cpp", "php", "ruby", "rust"],
)
def test_code_outside_functions_can_still_be_found(path, source, outside):
    """Routes, fields and settings were searchable before these languages were understood."""
    parsed = registry.parse_file(source, path)
    chunks = CodeChunker().chunk_file(parsed, source, "repo", "hash")
    assert any(outside in c["text"] for c in chunks if c["chunk_type"] == "code")
    assert len({c["_id"] for c in chunks}) == len(chunks)
    lines = source.split("\n")
    for chunk in chunks:
        if chunk["chunk_type"] == "code":
            assert chunk["text"] == "\n".join(lines[chunk["start_line"] - 1 : chunk["end_line"]])


@pytest.mark.parametrize("path", ["x.cs", "x.c", "x.h", "x.cpp", "x.php", "x.rb", "x.rs"])
@pytest.mark.parametrize(
    "source", ["", "\n\n", "}}}} ((( <?php class {", "é" * 50, "(" * 5000, "// ünï\nclass Ü { }"]
)
def test_broken_code_never_stops_an_import(path, source):
    parsed = registry.parse_file(source, path)
    CodeChunker().chunk_file(parsed, source, "repo", "hash")


FILES = {
    "src/Shop.Core/Orders/Order.cs",
    "src/Shop.Api/Program.cs",
    "src/map.c",
    "src/util/list.h",
    "include/shop/order.hpp",
    "app/Models/User.php",
    "src/Mail/Mailer.php",
    "bootstrap.php",
    "public/index.php",
    "lib/shop/order.rb",
    "lib/money.rb",
    "app/controllers/orders_controller.rb",
    "crates/shop-db/src/lib.rs",
    "crates/shop-db/src/pool.rs",
    "crates/api/src/main.rs",
    "crates/api/src/db/mod.rs",
    "crates/api/src/db/models.rs",
    "crates/api/src/routes.rs",
    "crates/api/src/routes/orders.rs",
}


@pytest.mark.parametrize(
    ("language", "source", "imported", "expected"),
    [
        ("csharp", "src/Shop.Api/Program.cs", "Shop.Core.Orders", "src/Shop.Core/Orders"),
        ("csharp", "src/Shop.Api/Program.cs", "System.Text.Json", "ext:System.Text"),
        ("csharp", "src/Shop.Api/Program.cs", "Serilog", "ext:Serilog"),
        ("c", "src/map.c", "util/list.h", "src/util/list.h"),
        ("cpp", "src/map.cpp", "shop/order.hpp", "include/shop/order.hpp"),
        ("cpp", "src/map.cpp", "<shop/order.hpp>", "include/shop/order.hpp"),
        ("c", "src/map.c", "<list.h>", "ext:list.h"),
        ("php", "public/index.php", "App\\Models\\User", "app/Models/User.php"),
        ("php", "public/index.php", "Acme\\Mail\\Mailer", "src/Mail/Mailer.php"),
        ("php", "public/index.php", "Symfony\\Component\\Mailer", "ext:Symfony/Component"),
        ("php", "public/index.php", "./../bootstrap.php", "bootstrap.php"),
        ("ruby", "app/controllers/orders_controller.rb", "shop/order", "lib/shop/order.rb"),
        ("ruby", "lib/shop/order.rb", "./../money", "lib/money.rb"),
        ("ruby", "lib/shop/order.rb", "json", "ext:json"),
        ("rust", "crates/api/src/main.rs", "self::routes", "crates/api/src/routes.rs"),
        ("rust", "crates/api/src/routes.rs", "self::orders", "crates/api/src/routes/orders.rs"),
        ("rust", "crates/api/src/routes/orders.rs", "crate::db::Pool", "crates/api/src/db/mod.rs"),
        (
            "rust",
            "crates/api/src/routes/orders.rs",
            "crate::db::models::Order",
            "crates/api/src/db/models.rs",
        ),
        ("rust", "crates/api/src/routes/orders.rs", "super::check", "crates/api/src/routes.rs"),
        ("rust", "crates/api/src/main.rs", "shop_db::pool::Pool", "crates/shop-db/src/pool.rs"),
        ("rust", "crates/api/src/main.rs", "shop_db::connect", "crates/shop-db/src/lib.rs"),
        ("rust", "crates/api/src/main.rs", "serde::Serialize", "ext:serde"),
    ],
)
def test_imports_lead_to_files(language, source, imported, expected):
    resolver = get_import_resolver(language)
    assert resolver.resolve(source, imported, FILES) == expected


@pytest.mark.parametrize(
    ("path", "is_test"),
    [
        ("spec/models/order_spec.rb", True),
        ("lib/order_test.rb", True),
        ("src/OrderServiceTests.cs", True),
        ("src/OrderTest.php", True),
        ("src/main/java/OrderTest.java", True),
        ("src/Latest.cs", False),
        ("src/Contest.php", False),
        ("lib/spectrum.rb", False),
        ("spec/openapi.yaml", False),
        ("docs/api_spec.md", False),
    ],
)
def test_test_files_are_recognised(path, is_test):
    kind = classify_file_kind(path, detect_language(path))
    assert (kind == "test") is is_test


@pytest.mark.parametrize(
    ("path", "source", "kind"),
    [
        ("src/map.c", C, "c_main"),
        ("src/basket.cpp", CPP, "c_main"),
        ("src/main.rs", RUST, "rust_main"),
        ("Program.cs", "class P { static async Task Main(string[] a) { } }", "csharp_main"),
        ("Program.cs", "var b = WebApplication.CreateBuilder(args);", "aspnet_app"),
        ("public/index.php", "<?php", "php_entry"),
        ("config.ru", "run App", "rack_app"),
    ],
)
def test_entry_points(path, source, kind):
    found = EntryPointDetector().detect([{"path": path, "content": source}])
    assert [e["kind"] for e in found] == [kind]


def test_a_csharp_namespace_links_only_the_files_that_are_used():
    files = {
        "Api/OrderController.cs": CSHARP,
        "Orders/OrderDto.cs": "namespace Shop.Orders; public record OrderDto(string Sku);",
        "Orders/Invoice.cs": "namespace Shop.Orders; public class Invoice { }",
    }
    docs, symbols = [], {}
    for path, source in files.items():
        parsed = registry.parse_file(source, path)
        docs.append(
            {"path": path, "language": "csharp", "content": source, "imports": parsed.imports}
        )
        symbols[path] = [{"name": s.name, "kind": s.kind} for s in parsed.symbols]
    edges = GraphBuilder().build_edges(docs, symbols)
    assert {(e["source"], e["target"]) for e in edges if not e["target"].startswith("ext:")} == {
        ("Api/OrderController.cs", "Orders/OrderDto.cs")
    }


def test_the_docker_image_contains_every_grammar():
    """Without them, a production container silently cuts all code into blocks of lines."""
    from pathlib import Path

    dockerfile = (Path(__file__).parents[2] / "Dockerfile").read_text(encoding="utf-8")
    missing = [g for g in PARSER_GRAMMARS if f"'{g}'" not in dockerfile]
    assert not missing
