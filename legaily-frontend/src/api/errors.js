// Turns an axios error from a {"detail": ...} route (/process_pdf/, /ask)
// into something worth showing the user.
//
// 4xx details are written for people ("Only PDF files are supported.",
// "This PDF couldn't be read...") so they're shown as-is, and so are 503s
// ("The AI service is busy..."). Other 5xx details are not ("Internal Server
// Error"), so those fall back to the caller's message.
export const describeError = (err, fallback) => {
  const status = err?.response?.status;
  const detail = err?.response?.data?.detail;
  if (status === 401) return "Your session has ended. Please sign in again.";
  if (status === 429) {
    // The chatbot's daily limit explains itself; /api/* routes send no detail.
    return typeof detail === "string"
      ? detail
      : "Too many requests in a short time. Please wait a minute and try again.";
  }
  if (status && (status < 500 || status === 503) && typeof detail === "string") return detail;
  return fallback;
};
