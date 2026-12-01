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

describe("a draft room thrown away in the leave dialog", () => {
  it("is gone for good: it does not come back the next time the page opens", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const { within, waitFor } = await import("@testing-library/react");
    sessionStorage.clear();
    mockApi((url) => {
      if (url.endsWith("/me")) return { body: { id: "1", email: "a@example.com", role: "admin" } };
      if (url.endsWith("/cloud/ready")) return { body: { dropbox: true, google: false } };
      if (url.includes("/queue")) return { body: { capacity: 2, used: 0, running: [], queued: [] } };
      if (/\/rooms\?archived/.test(url)) return { body: { rooms: [] } };
      return { body: {} };
    });
    renderApp("/distill");
    const u = userEvent.setup({ pointerEventsCheck: 0 });
    await u.click(await screen.findByRole("button", { name: /New room/ }));
    const draft = await screen.findByRole("region", { name: "New room (not saved)" });
    await u.type(within(draft).getByLabelText("Room name"), "Code");
    await waitFor(() => expect(sessionStorage.length).toBeGreaterThan(0));          // kept for a reload
    await u.click(screen.getAllByRole("link", { name: "Overview" })[0]);           // leaving asks first
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Discard" }));
    await waitFor(() => expect(sessionStorage.length).toBe(0));                       // thrown away, not left behind
    await u.click((await screen.findAllByRole("link", { name: "Distill" }))[0]);
    expect(await screen.findByText("No rooms yet.")).toBeInTheDocument();
    expect(screen.queryByText(/unsaved new room is back/i)).toBeNull();
  });
});
