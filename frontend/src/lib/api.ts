import "server-only";

import { notFound } from "next/navigation";

export class FeatureOff extends Error {}

/** Server-side GET against the FastAPI container (API_URL is read at request time, not baked in at build). */
export async function apiGet<T>(path: string): Promise<T> {
  const base = process.env.API_URL ?? "http://localhost:8000";
  const r = await fetch(`${base}${path}`, { cache: "no-store" });
  if (r.status === 409) throw new FeatureOff((await r.json()).detail ?? "feature off");
  if (r.status === 404) notFound();
  if (!r.ok) throw new Error(`API ${path}: HTTP ${r.status}`);
  return (await r.json()) as T;
}
