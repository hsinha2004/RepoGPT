import { expect, it } from "vitest";
import { stepState } from "./IngestionStepper";

const steps = (stage: string, status: string) => [0, 1, 2, 3].map((i) => stepState(i, stage, status));

it("knows every stage that the server reports", () => {
  // The names used in backend/app/services/ingestion/pipeline.py, in order.
  const active = ["queued", "fetching", "extracting", "filtering", "parsing", "redacting", "chunking", "embedding", "indexing", "graph", "overview"].map(
    (stage) => steps(stage, "running").indexOf("active")
  );
  expect(active).toEqual([0, 0, 1, 2, 2, 2, 2, 3, 3, 3, 3]);
});

it("shows where a failed or cancelled import stopped", () => {
  expect(steps("chunking", "failed")).toEqual(["completed", "completed", "stopped", "pending"]);
  expect(steps("queued", "cancelled")).toEqual(["stopped", "pending", "pending", "pending"]);
  expect(steps("done", "succeeded")).toEqual(["completed", "completed", "completed", "completed"]);
});
