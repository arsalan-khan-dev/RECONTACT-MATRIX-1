import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { Header } from "../app/Header";
import { Sidebar } from "../app/Sidebar";

vi.mock("../features/auth/AuthContext", () => ({
  useAuth: () => ({ user: null, logout: vi.fn() }),
}));

describe("Navigation integration", () => {
  it("shows and activates only Assessment Comparison on its route", () => {
    render(
      <MemoryRouter initialEntries={["/assessments/compare"]}>
        <Header onOpenMobileMenu={() => {}} />
        <Sidebar
          collapsed={false}
          mobileOpen={false}
          onToggleCollapse={() => {}}
          onCloseMobile={() => {}}
        />
      </MemoryRouter>,
    );

    expect(within(screen.getByRole("banner")).getByText("Assessment Comparison")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Assessment Comparison" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Assessments" })).not.toHaveAttribute("aria-current");
  });
});
