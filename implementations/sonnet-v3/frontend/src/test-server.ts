import { vi } from "vitest";

export interface Call {
  method: string;
  path: string;
  body: unknown;
}

type Reply = { status: number; body: unknown } | "network-failure" | "pending";

export interface Api {
  calls: Call[];
  release: (key: string, status: number, body: unknown) => void;
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/**
 * Replaces `fetch` with a scripted API. `routes` maps "METHOD /path?query" to the replies for
 * successive calls (the last reply repeats). Unscripted requests fail the test loudly.
 */
export function stubApi(routes: Record<string, Reply[]>): Api {
  const calls: Call[] = [];
  const waiting: Record<string, (response: Response) => void> = {};
  const used: Record<string, number> = {};
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const key = `${method} ${input}`;
      const body =
        typeof init?.body === "string"
          ? (JSON.parse(init.body) as unknown)
          : undefined;
      calls.push({ method, path: input, body });
      const replies = routes[key] as Reply[] | undefined;
      if (replies === undefined) {
        return Promise.reject(new Error(`Unscripted request: ${key}`));
      }
      const index = Math.min(used[key] ?? 0, replies.length - 1);
      used[key] = (used[key] ?? 0) + 1;
      const reply = replies[index];
      if (reply === "network-failure") {
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      if (reply === "pending") {
        return new Promise<Response>((resolve) => {
          waiting[key] = resolve;
        });
      }
      return Promise.resolve(jsonResponse(reply.status, reply.body));
    }),
  );
  return {
    calls,
    /** Completes a request scripted as "pending". */
    release(key: string, status: number, body: unknown) {
      const resolve = waiting[key];
      if (resolve === undefined) {
        throw new Error(`No pending request: ${key}`);
      }
      resolve(jsonResponse(status, body));
    },
  };
}

export const seedRooms = {
  rooms: [
    { id: "andes", name: "Andes", capacity: 8 },
    { id: "titicaca", name: "Titicaca", capacity: 12 },
  ],
};

export function apiError(
  status: number,
  code: string,
  message: string,
  field: string | null,
) {
  return { status, body: { error: { code, message, field } } };
}
