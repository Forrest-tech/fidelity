import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi, renderApp } from "./helpers";

describe("an expired sign-in", () => {
  it("goes back to the sign-in page instead of showing Unauthorized in the page", async () => {
    // signed in when the page loaded; the session then runs out, so every other request is refused
    mockApi((url) => {
      if (url.endsWith("/me")) return { body: { id: "1", email: "a@example.com", role: "admin" } };
      return { status: 401, body: { detail: "Unauthorized" } };
    });
    renderApp("/distill?room=r1");
    expect(await screen.findByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    expect(screen.queryByText("Unauthorized")).not.toBeInTheDocument();
  });
});
