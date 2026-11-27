/**
 * Incremental NDJSON reader for streamed recording results: feed it text chunks as they arrive
 * (a chunk may end in the middle of a line, or hold several lines) and it returns each complete
 * JSON object once. Pure, so it is unit-tested without a browser (tests/ndjson.test.ts).
 */
export interface NdjsonReader<T> {
  /** Add text and return every object completed by it. */
  push(text: string): T[];
  /** Text still waiting for its newline (non-empty only if the stream ended mid-line). */
  rest(): string;
}

export function createNdjsonReader<T = unknown>(): NdjsonReader<T> {
  let buffered = '';
  return {
    push(text: string): T[] {
      buffered += text;
      const out: T[] = [];
      let newline: number;
      while ((newline = buffered.indexOf('\n')) >= 0) {
        const line = buffered.slice(0, newline).trim();
        buffered = buffered.slice(newline + 1);
        if (line) out.push(JSON.parse(line) as T);
      }
      return out;
    },
    rest: () => buffered,
  };
}
