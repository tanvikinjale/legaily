import React, { useState } from "react";
import axios from "axios";
import { Loader2 } from "lucide-react";
import { API_BASE_URL } from "../api/config";

// Shown on the empty transcript. Most people arriving here have a situation,
// not a legal question, so these are phrased the way they'd say it.
const STARTERS = [
  "The police have detained my brother. What are his rights?",
  "My landlord wants me out in 10 days. Can he do that?",
  "My employer hasn't paid me for two months.",
  "What does an anticipatory bail application involve?",
];

const QueryPage = () => {
  const [query, setQuery] = useState("");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleInputChange = (e) => {
    setQuery(e.target.value);
  };

  // Accepts an optional message so a starter chip can send without waiting
  // for the input's state to land. The typeof guard matters: wired straight
  // to onClick, this would otherwise receive a click event as its argument.
  const handleSendMessage = async (override) => {
    const text = typeof override === "string" ? override : query;

    if (!text.trim()) {
      setError("Please enter a valid query.");
      return;
    }
    if (loading) return;

    setLoading(true);
    setError("");
    const userMessage = { type: "user", content: text };
    setMessages((prevMessages) => [...prevMessages, userMessage]);
    setQuery("");

    // Prior turns go with the request so follow-ups like "what if they
    // refuse?" make sense — the backend holds no session state. Only the
    // bot's main paragraph is sent back, not its lists: they are a rendering
    // of the same answer and would triple the prompt for no added context.
    const history = messages.map((m) => ({
      role: m.type === "user" ? "user" : "bot",
      content:
        m.type === "user" ? m.content : m.content.lawyer_response || "",
    }));

    try {
      const response = await axios.post(`${API_BASE_URL}/chatbot`, {
        user_message: text,
        history,
      });
      const botMessage = {
        type: "bot",
        content: {
          lawyer_response: response.data.lawyer_response,
          potential_charges: response.data.potential_charges,
          rights: response.data.rights,
          next_steps: response.data.next_steps,
        },
      };
      setMessages((prevMessages) => [...prevMessages, botMessage]);
    } catch (err) {
      setError(
        err.response?.status === 429
          ? "Too many messages in a short time. Please wait a moment."
          : "Failed to fetch results. Please try again."
      );
    }
    setLoading(false);
  };

  // Visual layer uses the Figma "Query Page" language (node 16:68) — centred
  // title, pill input + gradient Submit, corner glows — adapted to this
  // component's chat transcript, which the design does not depict.
  const renderList = (title, items) =>
    items?.length > 0 && (
      <div>
        <h4 className="font-semibold text-ink">{title}</h4>
        <ul className="list-disc pl-5">
          {items.map((entry, i) => (
            <li key={i}>{entry}</li>
          ))}
        </ul>
      </div>
    );

  return (
    <div className="relative flex h-[92vh] w-full flex-col overflow-hidden bg-white font-poppins">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 top-10 h-[472px] w-[547px] opacity-50"
        style={{
          background:
            "radial-gradient(closest-side, rgba(255,143,39,0.45), rgba(255,255,255,0) 100%)",
        }}
      />

      <div className="relative p-6">
        <h1 className="text-center text-[30px] font-bold text-black">
          Leg<span className="text-brand">ai</span>ly bot
        </h1>
      </div>

      <div className="relative flex-grow overflow-y-auto px-6">
        <div className="mx-auto max-w-3xl space-y-4">
          {messages.length === 0 && !loading && (
            <div className="pt-6 text-center">
              <p className="text-[15px] text-ink-muted">
                Ask about Indian law in your own words — your rights, what a
                notice means, what to do next.
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {STARTERS.map((starter) => (
                  <button
                    key={starter}
                    onClick={() => handleSendMessage(starter)}
                    className="rounded-pill bg-brand/5 px-4 py-2 text-[13px] text-ink transition-colors hover:bg-brand/10"
                  >
                    {starter}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message, index) => (
            <div
              key={index}
              className={`flex ${
                message.type === "user" ? "justify-end" : "justify-start"
              }`}
            >
              <div
                className={`rounded-[20px] p-4 ${
                  message.type === "user"
                    ? // Short and conversational — a narrow bubble reads as
                      // a chat message.
                      "max-w-xs bg-gradient-to-r from-brand-from/80 to-brand-to text-white md:max-w-md"
                    : // The reply is a paragraph plus up to three lists. At
                      // the user bubble's 448px that became a 1000px-tall
                      // ribbon; it gets the full column instead.
                      "w-full border border-ink-faint/25 bg-white text-ink shadow-brand-card"
                }`}
              >
                {message.type === "user" ? (
                  <p className="text-[14px]">{message.content}</p>
                ) : (
                  <div className="space-y-2 text-[14px]">
                    <p>{message.content.lawyer_response}</p>
                    {renderList(
                      "Potential Charges:",
                      message.content.potential_charges
                    )}
                    {renderList("Your Rights:", message.content.rights)}
                    {renderList("Next Steps:", message.content.next_steps)}
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="flex items-center gap-2 rounded-[20px] border border-ink-faint/25 bg-white p-4 text-[14px] text-ink-muted shadow-brand-card">
                <Loader2 className="animate-spin text-brand" size={16} />
                Thinking…
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="relative border-t border-ink-faint/20 bg-white p-5">
        <div className="mx-auto flex max-w-3xl flex-col items-center gap-3 sm:flex-row sm:justify-center">
          <input
            type="text"
            className="h-[48px] w-full rounded-[20px] border-2 border-brand px-5 text-[15px] text-ink placeholder:text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand"
            placeholder="Enter your Query"
            value={query}
            onChange={handleInputChange}
            onKeyDown={(e) => e.key === "Enter" && handleSendMessage()}
          />
          <button
            className="flex h-[39px] shrink-0 items-center gap-2 rounded-pill bg-gradient-to-r from-brand-from/80 to-brand-to px-8 text-[16px] font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-wait disabled:opacity-60"
            onClick={() => handleSendMessage()}
            disabled={loading}
          >
            {loading && <Loader2 className="animate-spin" size={15} />}
            {loading ? "Sending..." : "Submit"}
          </button>
        </div>
        {error && (
          <p className="mt-3 text-center text-[14px] text-red-500">{error}</p>
        )}
        {/* Same reasoning as the judgment explainer: this app is used by
            people who may have no lawyer, so the limits of the answer have
            to be on screen, not in a footer somewhere. */}
        <p className="mx-auto mt-3 max-w-3xl text-center text-[12px] text-ink-muted">
          Legaily bot gives general information about Indian law, not legal
          advice, and can be wrong. For your own case, consult an advocate or
          your District Legal Services Authority (free legal aid, helpline
          15100). In an emergency, call 112.
        </p>
      </div>
    </div>
  );
};

export default QueryPage;
