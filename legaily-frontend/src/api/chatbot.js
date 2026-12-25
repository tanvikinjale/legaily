import { authFetch } from "./client";

// Same shape as an axios error, which is what describeError reads.
const failure = (status, data) =>
  Object.assign(new Error(`Chatbot error ${status}`), { response: { status, data } });

/**
 * Ask the bot. `onProgress` gets {type: "draft"} with the reply so far, again
 * and again while it is being written, and {type: "searching", query} when the
 * bot looks up judgments. Resolves to the finished reply, the only version whose cited
 * sections and facts have been checked.
 */
export const askChatbot = async (body, onProgress) => {
  const response = await authFetch("/chatbot", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, stream: true }),
  });
  if (!response.ok) {
    throw failure(response.status, await response.json().catch(() => null));
  }
  // A message that was already answered comes back whole.
  if (!response.headers.get("content-type")?.includes("ndjson")) return response.json();

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) throw new Error("The answer stopped before it was finished.");
    // A chunk can end in the middle of a line, or of a letter.
    pending += decoder.decode(value, { stream: true });
    const lines = pending.split("\n");
    pending = lines.pop();
    let latest = null;
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.type === "reply") return event;
      if (event.type === "error") throw failure(event.status, { detail: event.detail });
      latest = event;
    }
    if (latest) onProgress(latest);
  }
};
