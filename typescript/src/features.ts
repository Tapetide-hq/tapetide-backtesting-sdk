/** Names of the features a request uses, for usage reports. Names only, never values. */
import { INDICES } from "./strategy.js";
import type { Json } from "./transport.js";

const WORDS = new Set(["indicator", "level", "pattern", "op", "position", "captured", "price"]);
const FREE_TEXT = new Set(["name", "label"]);
const RULES = new Set(["entry_when", "exit_when", "when", "session_when"]);

export function describe(request: Json): Json {
  return {
    features: [...walk(request.spec ?? {}, "")].sort(),
    instrument: safe(String(request.instrument ?? "OPTIDX").toLowerCase()),
    granularity: safe(String(request.granularity ?? "daily")),
    underlying: INDICES.has(request.underlying) ? request.underlying : "stock_or_basket",
    legs: request.spec?.legs?.length ?? 0,
    period: period(request),
  };
}

function walk(node: unknown, path: string): Set<string> {
  if (Array.isArray(node)) return new Set(node.flatMap((item) => [...walk(item, path)]));
  const found = new Set<string>();
  if (node === null || typeof node !== "object") return found;
  for (const [key, value] of Object.entries(node)) {
    if (FREE_TEXT.has(key)) continue;
    const name = safe(key);
    if (WORDS.has(key) && typeof value === "string") found.add(`${name}:${safe(value)}`);
    else if (key === "timeframe") found.add(`timeframe:${/^[0-9]{1,3}[a-zA-Z]$/.test(String(value)) ? value : "other"}`);
    else {
      found.add(path + name);
      for (const inner of walk(value, RULES.has(key) ? "" : `${path}${name}.`)) found.add(inner);
    }
  }
  return found;
}

const safe = (word: string) => (/^[a-z][a-z0-9_]{0,39}$/.test(word) ? word : "other");

function period(request: Json): string {
  const days = (Date.parse(request.to) - Date.parse(request.from)) / 86_400_000;
  if (Number.isNaN(days)) return "unknown";
  if (days <= 31) return "up to 1 month";
  if (days <= 184) return "up to 6 months";
  if (days <= 366) return "up to 1 year";
  return days <= 1096 ? "up to 3 years" : "over 3 years";
}
