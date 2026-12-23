import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { beforeAll, expect, it, vi } from "vitest";
import { CodeViewer } from "./CodeViewer";

type Range = { start: number; end: number } | null;
const scrolledTo: string[] = [];

beforeAll(() => {
  // jsdom has no layout.
  Element.prototype.scrollIntoView = function (this: Element) {
    scrolledTo.push(this.getAttribute("data-line")!);
  };
});

function Viewer({ content, start }: { content: string; start: Range }) {
  const [range, setRange] = useState<Range>(start);
  return (
    <QueryClientProvider client={new QueryClient()}>
      <CodeViewer
        path="a.py"
        language="python"
        content={content}
        highlightRange={range}
        onSelectRange={setRange}
        onAskAboutSelection={vi.fn()}
      />
    </QueryClientProvider>
  );
}

it("shows every line, scrolls to the linked one and selects a range with shift", () => {
  const content = Array.from({ length: 250 }, (_, i) => `x${i + 1} = ${i + 1}`).join("\r\n");
  const { container } = render(<Viewer content={content} start={{ start: 120, end: 120 }} />);
  expect(container.querySelectorAll("[data-line]")).toHaveLength(250);
  expect(container.querySelector('[data-line="250"]')!.textContent).toBe("250x250 = 250");
  expect(scrolledTo).toEqual(["120"]);

  fireEvent.click(screen.getByText("205"), { shiftKey: true });
  expect(screen.getByText(/Lines 120/).textContent).toBe("Lines 120–205 selected");
  fireEvent.click(screen.getByText("7"));
  expect(screen.getByText(/Lines 7/).textContent).toBe("Lines 7 selected");
  fireEvent.click(screen.getByText("7"));
  expect(screen.queryByText(/selected/)).toBeNull();
});

it("colours the code without changing it", async () => {
  const { container } = render(<Viewer content={"def a():\n    return 'x'"} start={null} />);
  await waitFor(() => expect(container.querySelector('[style*="--code-token-keyword"]')).not.toBeNull(), { timeout: 10_000 });
  expect(container.querySelector('[data-line="2"]')!.textContent).toBe("2    return 'x'");
}, 15_000);
