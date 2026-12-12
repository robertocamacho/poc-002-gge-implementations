import type { ErrorResponse } from "./contract";
import { en } from "./en";

export async function request<T>(
  path: string,
  body?: object,
  method?: "PUT" | "PATCH",
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: method ?? (body === undefined ? "GET" : "POST"),
      headers:
        body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error(en.networkError);
  }
  const value: unknown = await response.json();
  if (!response.ok) throw new Error((value as ErrorResponse).error.message);
  return value as T;
}

export function formValues(form: HTMLFormElement): Record<string, string> {
  return Object.fromEntries(
    Array.from(new FormData(form).entries(), ([key, value]) => [
      key,
      typeof value === "string" ? value : value.name,
    ]),
  );
}
