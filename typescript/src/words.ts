import { Condition, Operand } from "./expressions.js";

/** stopLossPct -> stop_loss_pct: Tapetide's own name for a setting. */
export const snake = (word: string) => word.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`);

/** Settings as Tapetide reads them. Settings nobody gave are left out, so its defaults apply. */
export function plain(value: unknown, timeframe?: string): any {
  if (value instanceof Condition || value instanceof Operand) return value.build(timeframe);
  if (Array.isArray(value)) return value.map((item) => plain(item, timeframe));
  if (value === null || typeof value !== "object") return value;
  const kept = Object.entries(value)
    .filter(([, item]) => item !== undefined && item !== null)
    .map(([key, item]) => [snake(key), plain(item, timeframe)] as const)
    .filter(([, item]) => !(typeof item === "object" && !Array.isArray(item) && Object.keys(item).length === 0));
  return Object.fromEntries(kept);
}
