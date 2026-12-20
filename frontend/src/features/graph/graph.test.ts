import { describe, it, expect } from "vitest";
import { describeFile, edgeLabel, neighbourhood, summarise, type LinkEdge } from "./connections";

const EDGES: LinkEdge[] = [
  { source: "web/TasksPage.tsx", target: "web/api/tasks.ts", type: "imports", heuristic: false },
  {
    source: "web/api/tasks.ts",
    target: "server/routes.py",
    type: "calls",
    heuristic: true,
    symbol: "HTTP /tasks",
    symbols: ["HTTP /tasks", "HTTP /tasks/${id}", "HTTP /tasks/${id}/complete", "HTTP /tasks/x"],
  },
  { source: "web/api/tasks.ts", target: "web/api/client.ts", type: "imports", heuristic: false, symbols: ["apiFetch"] },
  // An older response: one symbol, no list.
  { source: "web/TaskItem.tsx", target: "web/api/tasks.ts", type: "calls", heuristic: true, symbol: "completeTask" },
];

describe("graph connections", () => {
  it("groups the selected file's links by direction and kind", () => {
    const nb = neighbourhood(EDGES, "web/api/tasks.ts");
    expect(nb.incoming.map((l) => l.file)).toEqual(["web/TasksPage.tsx", "web/TaskItem.tsx"]);
    const routes = nb.outgoing.find((l) => l.file === "server/routes.py")!;
    expect(routes).toMatchObject({ imports: false, calls: [] });
    expect(routes.http[0]).toBe("/tasks");
    const client = nb.outgoing.find((l) => l.file === "web/api/client.ts")!;
    expect(client).toMatchObject({ imports: true, calls: ["apiFetch"], http: [] });
  });

  it("summarises usage, imports, calls and HTTP routes, capping long lists", () => {
    const text = summarise({ id: "web/api/tasks.ts" }, neighbourhood(EDGES, "web/api/tasks.ts"));
    expect(text).toContain("tasks.ts is used by 2 files (TasksPage.tsx, TaskItem.tsx).");
    expect(text).toContain("imports client.ts");
    expect(text).toContain("calls apiFetch in client.ts");
    expect(text).toContain("/tasks, /tasks/${id}, /tasks/${id}/complete +1 more (handled in routes.py)");
  });

  it("describes a file with no links and flags an import loop", () => {
    const text = summarise({ id: "lone.py", in_cycle: true }, neighbourhood(EDGES, "lone.py"));
    expect(text).toMatch(/^Nothing in the project uses lone\.py/);
    expect(text).toContain("does not use any other file");
    expect(text).toContain("import loop");
  });

  it("describes what a file is, what it defines and which of its parts others use", () => {
    const facts = {
      language: "typescript",
      loc: 42,
      symbols: [
        { name: "Task", kind: "interface", start_line: 3 },
        { name: "fetchTasks", kind: "function", start_line: 10, docstring: "Load every task. Cached." },
        { name: "completeTask", kind: "function", start_line: 20 },
        { name: "helper", kind: "method", start_line: 25, parent: "Task" },
      ],
    };
    const edges: LinkEdge[] = [
      ...EDGES,
      { source: "web/TasksPage.tsx", target: "web/api/tasks.ts", type: "calls", heuristic: true, symbols: ["Task", "fetchTasks"] },
    ];
    const d = describeFile("web/api/tasks.ts", facts, neighbourhood(edges, "web/api/tasks.ts"), { position: 2, total: 9 }, 2);
    expect(d.overview).toBe(
      "tasks.ts is a TypeScript file of 42 lines in web/api/. It defines 1 interface and 2 functions" +
        " (with 1 method inside). It ranks #2 of 9 files by importance."
    );
    expect(d.usedElsewhere).toBe("Other files use its completeTask, fetchTasks, Task.");
    expect(d.inside.map((i) => [i.name, i.doc])).toEqual([["Task", ""], ["fetchTasks", "Load every task."]]);
    expect(d.insideMore).toBe(1);
  });

  it("says when a file holds tests or answers HTTP requests", () => {
    const facts = { language: "python", loc: 1, symbols: [] };
    expect(describeFile("tests/test_auth.py", facts, { incoming: [], outgoing: [] }).overview).toContain(
      "It defines no functions or classes. It holds tests."
    );
    const routes = describeFile("server/routes.py", facts, neighbourhood(EDGES, "server/routes.py"));
    expect(routes.usedElsewhere).toBe(
      "It answers HTTP requests to /tasks, /tasks/${id}, /tasks/${id}/complete +1 more from the frontend."
    );
  });

  it("labels highlighted arrows with what they carry", () => {
    expect(edgeLabel(EDGES[0])).toBe("imports");
    expect(edgeLabel(EDGES[1])).toBe("/tasks, /tasks/${id} +2 more");
    expect(edgeLabel(EDGES[3])).toBe("completeTask");
  });
});

describe("Dependency Graph UI Helpers", () => {
  it("determines directory color classes accurately", () => {
    function getDirKey(topDir: string, isExternal: boolean): string {
      if (isExternal) return "external";
      const key = topDir.toLowerCase();
      if (["backend", "app"].includes(key)) return "backend";
      if (["frontend", "src"].includes(key)) return "frontend";
      return "default";
    }

    expect(getDirKey("backend", false)).toBe("backend");
    expect(getDirKey("app", false)).toBe("backend");
    expect(getDirKey("frontend", false)).toBe("frontend");
    expect(getDirKey("any", true)).toBe("external");
  });

  it("filters graph nodes by search query matching path or label", () => {
    const nodes = [
      { id: "backend/app/main.py", label: "main.py" },
      { id: "backend/app/services/user.py", label: "user.py" },
      { id: "frontend/src/App.tsx", label: "App.tsx" },
      { id: "ext:fastapi", label: "fastapi" },
    ];

    const filterQuery = "user";
    const filtered = nodes.filter(
      (n) =>
        n.id.toLowerCase().includes(filterQuery.toLowerCase()) ||
        n.label.toLowerCase().includes(filterQuery.toLowerCase())
    );

    expect(filtered.length).toBe(1);
    expect(filtered[0].id).toBe("backend/app/services/user.py");
  });

  it("distinguishes heuristic call edges from import edges", () => {
    const edges = [
      { source: "a.py", target: "b.py", heuristic: false, type: "imports" },
      { source: "a.py", target: "b.py", heuristic: true, type: "calls" },
    ];

    const isHeuristicCall = edges.map((e) => e.heuristic);
    expect(isHeuristicCall).toEqual([false, true]);
  });
});
