import { AuthenticationError, ConnectionFailed, ServerBusy, fromMessage } from "./errors.js";
import { VERSION } from "./version.js";

export type Json = Record<string, any>;

export const DEFAULT_URL = "https://backtest-mcp.tapetide.com";
export const TOKEN_HELP = "Create a token at https://tapetide.com/settings/tokens and set it as TAPETIDE_TOKEN.";
const ATTEMPTS = 4;

export const sleep = (ms: number) => new Promise<void>((done) => setTimeout(done, ms));

/** The one place that talks to Tapetide. */
export class Transport {
  readonly #token: string;
  readonly #endpoint: string;

  constructor(token: string, baseUrl: string, private readonly timeoutMs: number, private readonly retryDelayMs = 1000) {
    const url = new URL(baseUrl);
    if (url.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(url.hostname)) {
      throw new TypeError("baseUrl must start with https://, because your token is sent to it");
    }
    this.#token = token;
    this.#endpoint = `${baseUrl.replace(/\/+$/, "")}/mcp`;
  }

  /** Make one call. Safe to repeat: a run carries its own key, so a retry never starts a second one. */
  async call(tool: string, args: Json): Promise<Json> {
    for (let attempt = 1, delay = this.retryDelayMs; ; attempt++, delay *= 3) {
      try {
        return await this.once(tool, args);
      } catch (error) {
        const passing = error instanceof ConnectionFailed || error instanceof ServerBusy;
        if (!passing || attempt === ATTEMPTS) throw error;
        await sleep(delay);
      }
    }
  }

  private async once(tool: string, args: Json): Promise<Json> {
    let status: number;
    let text: string;
    try {
      const response = await fetch(this.#endpoint, {
        method: "POST",
        redirect: "error", // the token must never follow a redirect to another host
        signal: AbortSignal.timeout(this.timeoutMs),
        headers: {
          authorization: `Bearer ${this.#token}`,
          "content-type": "application/json",
          accept: "application/json",
          "user-agent": `tapetide-backtesting-js/${VERSION}`,
        },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: `backtest.${tool}`, arguments: args } }),
      });
      status = response.status;
      text = await response.text();
    } catch {
      throw new ConnectionFailed("Could not reach Tapetide. Check your internet connection and try again.");
    }
    return unpack(status, text);
  }
}

function unpack(status: number, text: string): Json {
  if (status === 401) throw new AuthenticationError(`Tapetide did not accept this token. ${TOKEN_HELP}`);
  if (status === 429) throw new ServerBusy("Too many requests. Wait a minute, then try again.");
  let reply: Json | null = null;
  try {
    reply = JSON.parse(text);
  } catch {
    // handled below: anything that is not an object is an unexpected answer
  }
  if (reply === null || typeof reply !== "object") {
    throw new ConnectionFailed(`Tapetide returned an unexpected answer (HTTP ${status}). Try again in a moment.`);
  }
  if (reply.error) {
    const message = String(typeof reply.error === "object" ? (reply.error.message ?? "unknown error") : reply.error);
    throw status >= 500 || reply.error.code === -32000 ? new ConnectionFailed(message) : fromMessage(message);
  }
  if (reply.result?.isError) throw fromMessage(String(reply.result.content?.[0]?.text ?? "unknown error"));
  if (!reply.result?.structuredContent) {
    throw new ConnectionFailed("Tapetide returned an answer this version of the SDK cannot read. Try updating it.");
  }
  return reply.result.structuredContent;
}
