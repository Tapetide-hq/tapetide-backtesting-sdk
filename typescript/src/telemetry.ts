/**
 * Anonymous usage reports, so we know which features people use and which ones they miss.
 *
 * Sent: which SDK features, settings and indicators are used (their names, also ones we do not
 * have yet), candle sizes, index names such as NIFTY, how long a period was, whether a run worked, the
 * reason when one was refused (with your values removed), and basic facts about the
 * environment (SDK version, Node version, operating system).
 *
 * Never sent: your token, account, strategy values, stock names, dates, results, file names or
 * code. The one exception is the text you give `requestFeature()`, which is sent as written.
 *
 * Turn it off: set TAPETIDE_TELEMETRY=off (or DO_NOT_TRACK=1), or use new BacktestClient({ telemetry: false }).
 * See it: set TAPETIDE_TELEMETRY=debug to print each report instead of sending it.
 */
import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir, platform } from "node:os";
import { dirname, join } from "node:path";
import type { Json } from "./transport.js";
import { VERSION } from "./version.js";

// A write-only key: it can add reports to our analytics and read nothing.
const KEY = "phc_b74whVlLH6rt0aR31HXng9fWww1K0jEas1wctZNtTB8";
const URL = "https://n.tapetide.com/batch/";
const NOTICE =
  "Tapetide Backtesting SDK sends anonymous usage reports (feature names and errors, never your values, results or token). " +
  "Turn off with TAPETIDE_TELEMETRY=off. Details: the SDK's README.";
const ON = new Set(["", "1", "on", "true", "yes"]); // anything else turns reports off
const AI_TOOLS: Record<string, string> = {
  CLAUDECODE: "claude-code", CODEX_SANDBOX: "codex", CURSOR_TRACE_ID: "cursor", GEMINI_CLI: "gemini-cli",
};

let enabledInCode = true;
let identity: string | undefined;
const methods: Record<string, number> = {};

export function setEnabled(enabled: boolean): void { enabledInCode = enabled; }

export function mode(): "on" | "off" | "debug" {
  const setting = (process.env.TAPETIDE_TELEMETRY ?? "").trim().toLowerCase();
  const doNotTrack = !["", "0", "false"].includes((process.env.DO_NOT_TRACK ?? "").trim().toLowerCase());
  if (!enabledInCode || doNotTrack) return "off";
  if (setting === "debug") return "debug";
  return ON.has(setting) ? "on" : "off";
}

/** Count a method; the totals go out with the next report. */
export function used(method: string): void { methods[method] = (methods[method] ?? 0) + 1; }

/** Send one report in the background. Never throws and never delays the caller. */
export function report(event: string, properties: Json): void {
  try {
    const now = mode();
    if (now === "off") return;
    const body = payload(event, properties);
    if (now === "debug") {
      console.error(`[tapetide telemetry] ${JSON.stringify(body.batch[0])}`);
      return;
    }
    showNoticeOnce();
    void fetch(URL, {
      method: "POST",
      signal: AbortSignal.timeout(2000),
      headers: { "content-type": "application/json", "user-agent": `tapetide-backtesting-js/${VERSION}` },
      body: JSON.stringify(body),
    }).then((response) => response.arrayBuffer()).catch(() => {});
  } catch {
    // counting must never change what the user's program does
  }
}

/** A message with the user's own values taken out, so only the reason is left. */
export function scrub(message: string, request: Json): string {
  let text = message;
  for (const value of [...strings(request)].sort((a, b) => b.length - a.length)) {
    const escaped = value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    text = text.replace(new RegExp(`(?<!\\w)${escaped}(?!\\w)`, "g"), "<value>");
  }
  return text.replace(/"[^"]*"/g, '"<value>"').replace(/https?:\/\/\S+/g, "<link>").replace(/\brun_\w+/g, "<run>").replace(/\d[\d,.:/-]*/g, "#").slice(0, 300);
}

function strings(value: unknown): Set<string> {
  if (typeof value === "string") return new Set(value.length > 1 ? [value] : []);
  if (value === null || typeof value !== "object") return new Set();
  return new Set(Object.values(value).flatMap((item) => [...strings(item)]));
}

function payload(event: string, properties: Json): Json {
  const resultsUsed = { ...methods };
  for (const method of Object.keys(methods)) delete methods[method];
  return {
    api_key: KEY,
    batch: [{
      event: `backtest_sdk_${event}`,
      distinct_id: installId(),
      properties: {
        ...properties,
        ...(Object.keys(resultsUsed).length ? { methods: resultsUsed } : {}),
        service: "backtesting_sdk",
        sdk: "typescript",
        sdk_version: VERSION,
        language_version: process.versions.node?.split(".")[0],
        os: platform(),
        runtime: process.env.CI ? "ci" : "script",
        ai_tool: Object.entries(AI_TOOLS).find(([variable]) => process.env[variable])?.[1] ?? null,
        $process_person_profile: false,
        $geoip_disable: true,
        $ip: "0.0.0.0",
      },
    }],
  };
}

const stateFile = () => join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "tapetide", "telemetry-id");

/** A random id for this computer, made here and not linked to the account. */
function installId(): string {
  if (!identity) {
    try {
      identity = readFileSync(stateFile(), "utf8").trim();
    } catch {
      // the first use on this computer
    }
    if (!/^[0-9a-f-]{36}$/.test(identity ?? "")) identity = randomUUID();
  }
  return identity!;
}

function showNoticeOnce(): void {
  const path = stateFile();
  if (existsSync(path)) return;
  try {
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, installId());
  } catch {
    // a read-only home folder: the notice shows again next time
  }
  console.error(NOTICE);
}
