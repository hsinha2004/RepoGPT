/// <reference types="vite/client" />
import ELK, { type ElkNode } from "elkjs/lib/elk-api.js";
import elkWorkerUrl from "elkjs/lib/elk-worker.min.js?url";

let elk: InstanceType<typeof ELK> | null = null;

/**
 * Lay out a graph with ELK in a Web Worker (ELK's own prebuilt worker script) so large
 * repositories do not freeze the page (§13.4 Graph). Falls back to the main thread where
 * workers are unavailable (tests, very old browsers).
 */
export async function layoutGraph(graph: ElkNode): Promise<ElkNode> {
  if (typeof Worker === "undefined") {
    const { default: BundledELK } = await import("elkjs/lib/elk.bundled.js");
    return new BundledELK().layout(graph);
  }
  if (!elk) elk = new ELK({ workerUrl: elkWorkerUrl });
  try {
    return await elk.layout(graph);
  } catch (err) {
    // A crashed worker is replaced on the next request.
    elk.terminateWorker();
    elk = null;
    throw err;
  }
}
