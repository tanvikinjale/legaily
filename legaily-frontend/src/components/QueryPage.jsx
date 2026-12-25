import React, { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ClipboardList, Loader2, PanelLeft } from "lucide-react";
import { askChatbot } from "../api/chatbot";
import { api } from "../api/client";
import { describeError } from "../api/errors";
import CaseFile from "./CaseFile";
import ChatSidebar from "./ChatSidebar";
import CitedSections from "./CitedSections";
import Judgments from "./Judgments";

// Shown on the empty transcript. Most people arriving here have a situation,
// not a legal question, so these are phrased the way they'd say it.
const STARTERS = [
  "The police have detained my brother. What are his rights?",
  "My landlord wants me out in 10 days. Can he do that?",
  "My employer hasn't paid me for two months.",
  "What does an anticipatory bail application involve?",
];

// Same limit as MAX_MESSAGE_CHARS in app/genai/chatbot.py.
const MAX_MESSAGE = 8000;
// The most turns /chatbot accepts from an unsaved chat.
const MAX_HISTORY = 200;

const ReplyList = ({ title, items, ordered }) => {
  if (!items?.length) return null;
  const List = ordered ? "ol" : "ul";
  return (
    <div>
      <h4 className="font-semibold text-ink">{title}</h4>
      <List className={`pl-5 ${ordered ? "list-decimal" : "list-disc"}`}>
        {items.map((entry, i) => (
          <li key={i}>{entry}</li>
        ))}
      </List>
    </div>
  );
};

const QueryPage = () => {
  // The open chat is in the URL, so a refresh or the back button keeps it.
  // It is an opaque id that only its owner can load.
  const [params, setParams] = useSearchParams();
  const chatId = params.get("chat");

  const [query, setQuery] = useState("");
  // Turns in the shape /chatbot and /api/chats use:
  // {id, role, content, potential_charges, rights, next_steps,
  // follow_up_question, judgments, searched_for, sections}.
  const [messages, setMessages] = useState([]);
  // What the user has told the bot: {id, kind, text, message_id, order}.
  const [facts, setFacts] = useState([]);
  const [save, setSave] = useState(true);
  const [loading, setLoading] = useState(false);
  // The words being searched for, while the bot looks up judgments.
  const [searching, setSearching] = useState("");
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Today's remaining messages, known after the first answer. null: no limit.
  const [messagesLeft, setMessagesLeft] = useState(null);
  const [chats, setChats] = useState([]);
  const [chatsError, setChatsError] = useState("");
  const [showChats, setShowChats] = useState(false);
  const [showFacts, setShowFacts] = useState(false);

  // The chat currently on screen, and a counter that changes with it, so an
  // answer that arrives after the user moved on isn't added to another chat.
  const shown = useRef(null);
  const view = useRef(0);
  // The last message that failed. Sending it again reuses its id, so the
  // server can tell a retry from a repeated question.
  const failed = useRef(null);
  const transcript = useRef(null);
  const lastMessage = useRef(null);
  // Where the effect below last left the transcript, and for how many messages.
  const scrolled = useRef({ count: 0, top: 0 });

  const loadChats = useCallback(async () => {
    try {
      const { data } = await api.get("/api/chats");
      setChats(data);
      setChatsError("");
    } catch {
      setChatsError("Could not load your chats.");
    }
  }, []);

  useEffect(() => {
    loadChats();
  }, [loadChats]);

  const show = useCallback(async (id) => {
    shown.current = id;
    failed.current = null;
    const current = ++view.current;
    setMessages([]);
    setFacts([]);
    setShowFacts(false);
    setQuery("");
    setSave(true);
    setLoading(false);
    setError("");
    setNotice("");
    setOpening(Boolean(id));
    if (!id) return;
    try {
      const { data } = await api.get(`/api/chats/${encodeURIComponent(id)}`);
      if (current === view.current) {
        setMessages(data.messages);
        setFacts(data.facts);
      }
    } catch (err) {
      if (current === view.current) {
        setError(
          err.response?.status === 404
            ? "This chat no longer exists. Start a new one."
            : "Could not open this chat. Please try again."
        );
      }
    }
    if (current === view.current) setOpening(false);
  }, []);

  useEffect(() => {
    if (chatId !== shown.current) show(chatId);
  }, [chatId, show]);

  const startNew = () => {
    show(null);
    setParams({});
    setShowChats(false);
  };

  // Replies can be longer than the screen, so show the start of a new one
  // rather than its end. While it is being written that only becomes possible
  // as it grows, so this runs again each time, unless the reader has scrolled.
  useEffect(() => {
    const box = transcript.current;
    const { count, top } = scrolled.current;
    const moved = messages.length === count && Math.abs(box.scrollTop - top) > 2;
    if (messages.length && !moved) {
      const isReply = messages[messages.length - 1].role === "bot";
      box.scrollTop = isReply ? lastMessage.current.offsetTop - 16 : box.scrollHeight;
      scrolled.current.top = box.scrollTop;
    }
    scrolled.current.count = messages.length;
  }, [messages]);

  const writing = Boolean(messages[messages.length - 1]?.draft);

  const tooLong = query.trim().length > MAX_MESSAGE;

  const send = async (raw) => {
    const text = raw.trim();
    if (!text) {
      setError("Please type a message first.");
      return;
    }
    if (loading || opening || text.length > MAX_MESSAGE) return;

    const messageId =
      failed.current?.text === text ? failed.current.id : crypto.randomUUID();
    const current = view.current;
    const before = messages;

    setLoading(true);
    setSearching("");
    setError("");
    setNotice("");
    setQuery("");
    const asked = [...before, { id: messageId, role: "user", content: text }];
    setMessages(asked);

    const asMessage = (reply) => ({
      role: "bot",
      content: reply.lawyer_response,
      potential_charges: reply.potential_charges,
      rights: reply.rights,
      next_steps: reply.next_steps,
      follow_up_question: reply.follow_up_question,
      judgments: reply.judgments,
      searched_for: reply.searched_for,
      sections: reply.sections,
    });

    try {
      const data = await askChatbot(
        {
          user_message: text,
          message_id: messageId,
          save,
          // A saved chat's history is read on the server; an unsaved one
          // exists only here.
          ...(save
            ? { conversation_id: shown.current }
            : { history: before.slice(-MAX_HISTORY), facts }),
        },
        (event) => {
          if (current !== view.current) return;
          if (event.type === "searching") setSearching(event.query);
          else setMessages([...asked, { ...asMessage(event), draft: true }]);
        }
      );
      if (save) loadChats();
      setMessagesLeft(data.messages_left);
      if (current !== view.current) return;

      failed.current = null;
      setMessages([...asked, asMessage(data)]);
      setFacts(data.facts);
      if (save && !data.saved) {
        setNotice(
          "This answer could not be saved, so the bot won't remember it in your next message."
        );
      } else if (data.history_trimmed) {
        setNotice(
          "This chat is long, so the bot no longer sees its earliest messages. Repeat anything important, or start a new chat."
        );
      }
      if (data.conversation_id && data.conversation_id !== shown.current) {
        shown.current = data.conversation_id;
        setParams({ chat: data.conversation_id }, { replace: true });
      }
    } catch (err) {
      if (current !== view.current) return;
      // Back into the box, so nobody has to type their situation again.
      failed.current = { text, id: messageId };
      setMessages(before);
      setQuery((typed) => typed || text);
      setError(describeError(err, "The bot couldn't answer. Please try again."));
    }
    setLoading(false);
  };

  const deleteChats = async (path, wasOpen) => {
    try {
      await api.delete(path);
      if (wasOpen) startNew();
      loadChats();
    } catch {
      setChatsError("Could not delete that. Please try again.");
    }
  };

  const factPath = (id) =>
    `/api/chats/${encodeURIComponent(shown.current)}/facts/${encodeURIComponent(id)}`;

  // Both reject on failure, so the panel can say so. Nothing is stored for an
  // unsaved chat, or one whose first answer could not be saved.
  const editFact = async (id, text) => {
    const current = view.current;
    if (shown.current) await api.patch(factPath(id), { text });
    if (current !== view.current) return;
    setFacts((prev) => prev.map((f) => (f.id === id ? { ...f, text } : f)));
  };

  const deleteFact = async (id) => {
    const current = view.current;
    if (shown.current) await api.delete(factPath(id));
    if (current !== view.current) return;
    setFacts((prev) => prev.filter((f) => f.id !== id));
  };

  const goToMessage = (id) => {
    setShowFacts(false);
    const target = document.getElementById(`message-${id}`);
    if (target) transcript.current.scrollTop = target.offsetTop - 16;
  };

  const sidebar = (
    <ChatSidebar
      chats={chats}
      activeId={chatId}
      error={chatsError}
      busy={loading}
      onNew={startNew}
      onOpen={(id) => {
        setParams({ chat: id });
        setShowChats(false);
      }}
      onDelete={(id) =>
        deleteChats(`/api/chats/${encodeURIComponent(id)}`, id === shown.current)
      }
      onDeleteAll={() => deleteChats("/api/chats", Boolean(shown.current))}
    />
  );

  return (
    <div className="relative flex h-[92vh] w-full overflow-hidden bg-surface font-poppins">
      {/* Beside the chat on wide screens, over it on small ones. */}
      <aside
        className={`w-72 shrink-0 border-r border-line bg-surface lg:relative lg:block ${
          showChats ? "absolute inset-y-0 left-0 z-20 shadow-brand-card lg:shadow-none" : "hidden"
        }`}
      >
        {sidebar}
      </aside>
      {showChats && (
        <button
          aria-label="Close your chats"
          onClick={() => setShowChats(false)}
          className="absolute inset-0 z-10 bg-black/20 lg:hidden"
        />
      )}

      <div className="relative flex min-w-0 flex-1 flex-col">
        <div className="relative p-6">
          <button
            onClick={() => setShowChats(true)}
            aria-label="Show your chats"
            className="absolute left-4 top-1/2 -translate-y-1/2 rounded-[10px] border border-line bg-white p-2 text-ink lg:hidden"
          >
            <PanelLeft size={18} />
          </button>
          <h1 className="text-center text-[30px] font-bold text-black">
            Chatbot
          </h1>
          {messages.length > 0 && (
            <button
              onClick={() => setShowFacts(true)}
              aria-label={`Show your case file, ${facts.length} entries`}
              className="absolute right-4 top-1/2 flex -translate-y-1/2 items-center gap-1.5 rounded-[10px] border border-line bg-white p-2 text-[13px] text-ink xl:hidden"
            >
              <ClipboardList size={18} /> {facts.length}
            </button>
          )}
        </div>

        {/* relative: the scroll effect measures messages from this box. */}
        <div ref={transcript} className="relative flex-grow overflow-y-auto px-6 pb-4">
          <div className="mx-auto max-w-3xl space-y-4" aria-live="polite" aria-busy={writing}>
            {opening && (
              <p className="flex items-center justify-center gap-2 pt-6 text-[14px] text-ink-muted">
                <Loader2 className="animate-spin text-brand" size={16} />
                Opening chat…
              </p>
            )}

            {!chatId && messages.length === 0 && !loading && (
              <div className="pt-6 text-center">
                <p className="text-[15px] text-ink-muted">
                  Ask about Indian law in your own words — your rights, what a
                  notice means, what to do next.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {STARTERS.map((starter) => (
                    <button
                      key={starter}
                      onClick={() => send(starter)}
                      className="rounded-pill bg-brand/5 px-4 py-2 text-[13px] text-ink transition-colors hover:bg-brand/10"
                    >
                      {starter}
                    </button>
                  ))}
                </div>
                <label className="mt-6 inline-flex cursor-pointer items-center gap-2 text-[13px] text-ink-muted">
                  <input
                    type="checkbox"
                    checked={!save}
                    onChange={(e) => setSave(!e.target.checked)}
                    className="accent-brand"
                  />
                  Don't save this chat
                </label>
              </div>
            )}

            {messages.map((message, index) => (
              <div
                key={index}
                id={message.id && `message-${message.id}`}
                ref={index === messages.length - 1 ? lastMessage : null}
                className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  dir="auto"
                  className={`whitespace-pre-wrap break-words rounded-[20px] p-4 text-[14px] ${
                    message.role === "user"
                      ? // Short and conversational — a narrow bubble reads as
                        // a chat message.
                        "max-w-xs bg-brand-dark text-white md:max-w-md"
                      : // The reply is a paragraph plus up to three lists. At
                        // the user bubble's 448px that became a 1000px-tall
                        // ribbon; it gets the full column instead.
                        "w-full space-y-3 border border-ink-faint/25 bg-white text-ink shadow-brand-card"
                  }`}
                >
                  <p>{message.content}</p>
                  <ReplyList title="Potential charges" items={message.potential_charges} />
                  {/* Not "Your rights": for an advocate they are the client's. */}
                  <ReplyList title="Rights" items={message.rights} />
                  <ReplyList title="Next steps" items={message.next_steps} ordered />
                  {message.follow_up_question && (
                    <p className="rounded-[10px] bg-brand/5 px-3 py-2 font-semibold">
                      {message.follow_up_question}
                    </p>
                  )}
                  <Judgments judgments={message.judgments} searchedFor={message.searched_for} />
                  <CitedSections sections={message.sections} />
                  {message.draft && (
                    <p className="flex items-center gap-2 text-[13px] text-ink-muted">
                      <Loader2 className="animate-spin text-brand" size={14} />
                      Still writing…
                    </p>
                  )}
                </div>
              </div>
            ))}

            {loading && !writing && (
              <div className="flex justify-start">
                <div className="flex items-center gap-2 rounded-[20px] border border-ink-faint/25 bg-white p-4 text-[14px] text-ink-muted shadow-brand-card">
                  <Loader2 className="animate-spin text-brand" size={16} />
                  {searching ? `Searching judgments for “${searching}”…` : "Thinking…"}
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="relative border-t border-ink-faint/20 bg-white p-5">
          {!save && messages.length > 0 && (
            <p className="mb-2 text-center text-[13px] text-ink-muted">
              This chat isn't saved. It disappears when you leave this page.
            </p>
          )}
          <div className="mx-auto flex max-w-3xl flex-col items-center gap-3 sm:flex-row sm:justify-center">
            <textarea
              dir="auto"
              rows={query.length > 80 || query.includes("\n") ? 4 : 1}
              className="w-full resize-none rounded-[20px] border-2 border-brand px-5 py-2.5 text-[15px] text-ink placeholder:text-ink-muted focus:outline-none focus:ring-1 focus:ring-brand"
              placeholder="Describe your situation or ask a question"
              aria-label="Your message"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                // isComposing: Enter is also how Indian-language keyboards
                // accept a suggested word.
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  send(query);
                }
              }}
            />
            <button
              className="flex h-[39px] shrink-0 items-center gap-2 rounded-pill bg-brand-dark px-8 text-[16px] font-semibold text-white transition-colors hover:bg-[#b8300f] disabled:cursor-not-allowed disabled:opacity-60"
              onClick={() => send(query)}
              disabled={loading || opening || tooLong}
            >
              {loading && <Loader2 className="animate-spin" size={15} />}
              {loading ? "Sending..." : "Submit"}
            </button>
          </div>
          {(error || tooLong) && (
            <p role="alert" className="mt-3 text-center text-[14px] text-red-600">
              {tooLong
                ? `That's ${query.trim().length.toLocaleString("en-IN")} characters. Please keep it under ${MAX_MESSAGE.toLocaleString("en-IN")}, or upload the document to Doc.AI.`
                : error}
            </p>
          )}
          {notice && (
            <p role="status" className="mt-3 text-center text-[13px] text-ink">
              {notice}
            </p>
          )}
          {messagesLeft !== null && messagesLeft <= 3 && (
            <p role="status" className="mt-3 text-center text-[13px] text-ink">
              {messagesLeft === 0
                ? "That was your last message for today. You can send more after midnight."
                : `${messagesLeft} ${messagesLeft === 1 ? "message" : "messages"} left today.`}
            </p>
          )}
          {/* Same reasoning as the judgment explainer: this app is used by
              people who may have no lawyer, so the limits of the answer have
              to be on screen, not in a footer somewhere. */}
          <p className="mx-auto mt-3 max-w-3xl text-center text-[12px] text-ink-muted">
            The chatbot gives general information about Indian law, not legal
            advice, and can be wrong. For your own case, consult an advocate or
            your District Legal Services Authority (free legal aid, helpline
            15100). In an emergency, call 112.
          </p>
        </div>
      </div>

      {/* Beside the chat on very wide screens, over it on the rest. */}
      {messages.length > 0 && (
        <aside
          className={`w-72 shrink-0 border-l border-line bg-surface xl:relative xl:block ${
            showFacts
              ? "absolute inset-y-0 right-0 z-20 shadow-brand-card xl:shadow-none"
              : "hidden"
          }`}
        >
          <CaseFile
            facts={facts}
            busy={loading}
            onEdit={editFact}
            onDelete={deleteFact}
            onShowSource={goToMessage}
          />
        </aside>
      )}
      {showFacts && (
        <button
          aria-label="Close your case file"
          onClick={() => setShowFacts(false)}
          className="absolute inset-0 z-10 bg-black/20 xl:hidden"
        />
      )}
    </div>
  );
};

export default QueryPage;
