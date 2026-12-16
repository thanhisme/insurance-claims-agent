import { openRunStream } from "./api";
import type { RunEvent, RunResult } from "./types";

/**
 * Read one frame of a server-sent event stream.
 * @param frame - the text between two blank lines.
 * @returns the event, or null for a frame without one, such as a keep-alive comment.
 */
function parseFrame(frame: string): RunEvent | null {
  const lines = frame.split("\n");
  const type = lines.find((line) => line.startsWith("event: "))?.slice("event: ".length);
  const data = lines.find((line) => line.startsWith("data: "))?.slice("data: ".length);
  return type && data ? ({ type, data: JSON.parse(data) } as RunEvent) : null;
}

/** Yield the events of a response body as they arrive; a frame may be split over several network chunks. */
async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<RunEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    pending += decoder.decode(value, { stream: true });
    const frames = pending.split("\n\n");
    pending = frames.pop() ?? "";
    for (const frame of frames) {
      const event = parseFrame(frame);
      if (event) yield event;
    }
  }
}

/**
 * Run the agent on a claim and report each step while it happens.
 * @param accountId - the signed-in account id.
 * @param claimId - the claim the agent should handle.
 * @param onStep - called for every event before the last one.
 * @param signal - stops reading; the run itself finishes on the server.
 * @returns the whole result of the run.
 * @throws ApiError when the run is refused, Error when it fails or the connection closes early.
 */
export async function followAgentRun(
  accountId: string,
  claimId: string,
  onStep: (event: RunEvent) => void,
  signal: AbortSignal,
): Promise<RunResult> {
  const response = await openRunStream(accountId, claimId, signal);
  if (!response.body) throw new Error("The server sent no event stream.");
  for await (const event of readEvents(response.body)) {
    if (event.type === "done") return event.data;
    if (event.type === "error") throw new Error(event.data.message);
    onStep(event);
  }
  throw new Error("The connection closed before the run finished.");
}
