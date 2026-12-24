import { beforeEach, describe, expect, it, vi } from "vitest";

import { openRunStream } from "./api";
import { followAgentRun } from "./runStream";
import type { RunEvent, RunResult } from "./types";

vi.mock("./api", () => ({ openRunStream: vi.fn() }));

const RESULT: RunResult = { answer: "Done.", tool_calls: [], proposal: null, trace: null, answer_tokens: null };

/** One frame of a server-sent event stream, ended by the blank line. */
function frame(type: string, data: unknown): string {
  return `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`;
}

/** A response whose body delivers the given pieces one by one, as the network may. */
function responseOf(pieces: (string | Uint8Array)[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const piece of pieces) controller.enqueue(typeof piece === "string" ? encoder.encode(piece) : piece);
      controller.close();
    },
  });
  return new Response(body);
}

/** Make the next run read this response, then follow it; returns what the steps were and what the run gave back. */
async function follow(pieces: (string | Uint8Array)[]) {
  vi.mocked(openRunStream).mockResolvedValue(responseOf(pieces));
  const steps: RunEvent[] = [];
  const result = await followAgentRun("A01", "CL-1002", (event) => steps.push(event), new AbortController().signal);
  return { steps, result };
}

/** The error a run ends with, or fails the test when it ends well. */
async function failure(pieces: (string | Uint8Array)[]): Promise<Error> {
  try {
    await follow(pieces);
  } catch (caught) {
    return caught as Error;
  }
  throw new Error("The run was expected to fail.");
}

/** The error a promise ends with, or fails the test when it ends well. */
async function failureOf(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (caught) {
    return caught;
  }
  throw new Error("The call was expected to fail.");
}

beforeEach(() => {
  // Braces matter: a function returned from beforeEach would run as a cleanup after the test.
  vi.mocked(openRunStream).mockReset();
});

describe("followAgentRun", () => {
  it("reports every step in order and returns the result of the done event", async () => {
    const { steps, result } = await follow([
      frame("thinking", { text: "Starting" }),
      frame("tool_call", { name: "calculate_payout", arguments: { claim_id: "CL-1002" } }),
      frame("tool_result", { name: "calculate_payout", output: "16000000" }),
      frame("done", RESULT),
    ]);
    expect(steps.map((step) => step.type)).toEqual(["thinking", "tool_call", "tool_result"]);
    expect(result).toEqual(RESULT);
  });

  it("does not pass the done event to the step callback", async () => {
    const { steps } = await follow([frame("done", RESULT)]);
    expect(steps).toEqual([]);
  });

  it("reads several frames that arrive in one network chunk", async () => {
    const { steps } = await follow([frame("thinking", { text: "a" }) + frame("token", { text: "b" }) + frame("done", RESULT)]);
    expect(steps.map((step) => step.type)).toEqual(["thinking", "token"]);
  });

  it("puts together a frame that is split over several chunks, even inside the blank line", async () => {
    const whole = frame("token", { text: "split" }) + frame("done", RESULT);
    const cut = whole.indexOf("\n\n") + 1; // between the two newlines that end the first frame
    const { steps } = await follow([whole.slice(0, 10), whole.slice(10, cut), whole.slice(cut)]);
    expect(steps).toEqual([{ type: "token", data: { text: "split" } }]);
  });

  it("keeps a character that is split between two chunks", async () => {
    const bytes = new TextEncoder().encode(frame("token", { text: "đồng ý ✓" }) + frame("done", RESULT));
    const middleOfCharacter = bytes.indexOf(0xc4) + 1; // đ takes two bytes: cut after the first
    const { steps } = await follow([bytes.slice(0, middleOfCharacter), bytes.slice(middleOfCharacter)]);
    expect(steps).toEqual([{ type: "token", data: { text: "đồng ý ✓" } }]);
  });

  it("ignores a keep-alive comment and a frame without an event", async () => {
    const { steps, result } = await follow([": keep-alive\n\n", "data: {}\n\n", "event: token\n\n", frame("token", { text: "x" }), frame("done", RESULT)]);
    expect(steps).toEqual([{ type: "token", data: { text: "x" } }]);
    expect(result).toEqual(RESULT);
  });

  it("stops at the done event and ignores what follows it", async () => {
    const { steps } = await follow([frame("done", RESULT), frame("token", { text: "late" })]);
    expect(steps).toEqual([]);
  });

  it("throws the message of an error event, after reporting the steps before it", async () => {
    vi.mocked(openRunStream).mockResolvedValue(responseOf([frame("thinking", { text: "Starting" }), frame("error", { message: "The model is down" })]));
    const steps: RunEvent[] = [];
    await expect(followAgentRun("A01", "CL-1002", (event) => steps.push(event), new AbortController().signal)).rejects.toThrow("The model is down");
    expect(steps).toHaveLength(1);
  });

  it("throws when the connection closes before the done event", async () => {
    const error = await failure([frame("thinking", { text: "Starting" })]);
    expect(error.message).toBe("The connection closed before the run finished.");
  });

  it("throws when the connection closes at once with nothing sent", async () => {
    expect((await failure([])).message).toBe("The connection closed before the run finished.");
  });

  it("throws when the last frame is cut off before its blank line", async () => {
    const error = await failure([frame("thinking", { text: "a" }) + 'event: done\ndata: {"answer":']);
    expect(error.message).toBe("The connection closed before the run finished.");
  });

  it("throws when the answer has no body", async () => {
    vi.mocked(openRunStream).mockResolvedValue(new Response(null));
    await expect(followAgentRun("A01", "CL-1002", () => undefined, new AbortController().signal)).rejects.toThrow("The server sent no event stream.");
  });

  it("passes on the refusal of the server unchanged", async () => {
    const refusal = Object.assign(new Error("This claim is assigned to someone else"), { status: 403 });
    vi.mocked(openRunStream).mockRejectedValue(refusal);
    const error = await failureOf(followAgentRun("A04", "CL-1002", () => undefined, new AbortController().signal));
    expect(error).toBe(refusal);
  });

  it("ends with an error, not a hang, when a frame holds data that is not JSON", async () => {
    const error = await failure(["event: token\ndata: {broken\n\n", frame("done", RESULT)]);
    expect(error).toBeInstanceOf(SyntaxError);
  });

  it("asks for the stream of the right person and claim", async () => {
    await follow([frame("done", RESULT)]);
    expect(openRunStream).toHaveBeenCalledWith("A01", "CL-1002", expect.any(AbortSignal));
  });
});
