import { ApiError } from "./api";

/** Turn any thrown value into a short line for the screen. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    return error.code ? `${error.code}: ${error.message}` : error.message;
  }
  return error instanceof Error ? error.message : String(error);
}
