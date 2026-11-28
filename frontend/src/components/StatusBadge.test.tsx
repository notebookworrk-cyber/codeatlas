import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusBadge } from "@/components/StatusBadge";

describe("StatusBadge", () => {
  it("renders its label", () => {
    render(<StatusBadge label="resolved" />);
    expect(screen.getByText("resolved")).toBeInTheDocument();
  });

  it("applies semantic tone", () => {
    render(<StatusBadge label="error" tone="error" />);
    expect(screen.getByText("error").className).toContain("text-error");
  });
});
