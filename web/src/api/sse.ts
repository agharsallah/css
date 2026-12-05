/** Server-Sent Events over a fetch() body (EventSource cannot POST). Follows the WHATWG parsing rules that the
 * orchestrator's stream uses: `event:` and `data:` lines, multi-line data joined with "\n", a blank line ends an
 * event, `:` lines are comments, CRLF / CR / LF line ends. */

export interface SseEvent {
  event: string;
  data: string;
}

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "";
  let data: string[] = [];
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let end: number;
      while ((end = buffer.search(/\r\n|\r|\n/)) >= 0) {
        // a lone \r at the very end may be the first half of \r\n: wait for more
        if (buffer[end] === "\r" && end === buffer.length - 1) break;
        const line = buffer.slice(0, end);
        buffer = buffer.slice(end + (buffer.startsWith("\r\n", end) ? 2 : 1));
        if (line === "") {
          if (data.length) yield { event: event || "message", data: data.join("\n") };
          event = "";
          data = [];
          continue;
        }
        if (line.startsWith(":")) continue;
        const colon = line.indexOf(":");
        const field = colon < 0 ? line : line.slice(0, colon);
        let val = colon < 0 ? "" : line.slice(colon + 1);
        if (val.startsWith(" ")) val = val.slice(1);
        if (field === "event") event = val;
        else if (field === "data") data.push(val);
      }
    }
    // an event cut off by the end of the stream (no blank line after it) is dropped, as the spec says
  } finally {
    void reader.cancel().catch(() => {});  // the consumer stopped early (or it is done): free the connection
  }
}
