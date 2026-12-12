import { afterEach, describe, expect, it, vi } from "vitest";
import { api, searchQuery } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("API client", () => {
  it("sends JSON writes and preserves server error messages", async () => {
    const fetcher = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { message: "This room is already booked." },
        }),
        { status: 409 },
      ),
    );
    vi.stubGlobal("fetch", fetcher);
    await expect(api("/reservations", { title: "Planning" })).rejects.toThrow(
      "This room is already booked.",
    );
    expect(fetcher).toHaveBeenCalledWith("/api/reservations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: '{"title":"Planning"}',
    });
  });
  it("encodes office-local times without timezone conversion", () => {
    expect(
      searchQuery({
        date: "2027-03-15",
        start: "09:00",
        end: "10:00",
        attendees: 4,
      }),
    ).toBe("date=2027-03-15&start=09%3A00&end=10%3A00&attendees=4");
  });
});
