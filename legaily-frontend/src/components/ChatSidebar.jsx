import React, { useState } from "react";
import { MessageSquarePlus, Trash2 } from "lucide-react";

const Confirm = ({ question, onYes, onNo }) => (
  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-[13px] text-ink">
    {question}
    <button onClick={onYes} className="font-semibold text-red-600 hover:underline">
      Delete
    </button>
    <button onClick={onNo} className="font-semibold text-ink-muted hover:underline">
      Keep
    </button>
  </div>
);

/** Saved chatbot conversations. `busy` blocks deleting while an answer is on
 * its way, since that answer would be saved after the delete. */
const ChatSidebar = ({ chats, activeId, error, busy, onNew, onOpen, onDelete, onDeleteAll }) => {
  // A chat id, "all", or null.
  const [confirming, setConfirming] = useState(null);
  const done = () => setConfirming(null);

  return (
    <nav aria-label="Your chats" className="flex h-full flex-col p-3">
      <button
        onClick={onNew}
        className="flex items-center gap-2 rounded-[10px] border border-line bg-white px-3 py-2 text-[14px] font-semibold text-brand hover:bg-brand/5"
      >
        <MessageSquarePlus size={16} /> New chat
      </button>

      {error && (
        <p role="alert" className="mt-3 px-3 text-[13px] text-red-600">
          {error}
        </p>
      )}

      <ul className="mt-3 flex-1 space-y-0.5 overflow-y-auto">
        {chats.map((chat) => (
          <li key={chat.id}>
            {confirming === chat.id ? (
              <Confirm
                question="Delete this chat?"
                onNo={done}
                onYes={() => {
                  done();
                  onDelete(chat.id);
                }}
              />
            ) : (
              <div
                className={`flex items-center rounded-[10px] ${
                  chat.id === activeId ? "bg-brand/10" : "hover:bg-brand/5"
                }`}
              >
                <button
                  onClick={() => onOpen(chat.id)}
                  aria-current={chat.id === activeId ? "true" : undefined}
                  title={chat.title}
                  dir="auto"
                  className="min-w-0 flex-1 truncate px-3 py-2 text-left text-[14px] text-ink"
                >
                  {chat.title}
                </button>
                <button
                  onClick={() => setConfirming(chat.id)}
                  disabled={busy}
                  aria-label={`Delete chat: ${chat.title}`}
                  className="p-2 text-ink-faint hover:text-red-600 disabled:opacity-40"
                >
                  <Trash2 size={15} />
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>

      <div className="border-t border-line pt-2 text-[12px] text-ink-muted">
        {confirming === "all" ? (
          <Confirm
            question="Delete every chat?"
            onNo={done}
            onYes={() => {
              done();
              onDeleteAll();
            }}
          />
        ) : (
          <>
            <p className="px-3">Chats are deleted 90 days after their last message.</p>
            {chats.length > 0 && (
              <button
                onClick={() => setConfirming("all")}
                disabled={busy}
                className="px-3 py-1 font-semibold hover:text-red-600 hover:underline disabled:opacity-40"
              >
                Delete all chats
              </button>
            )}
          </>
        )}
      </div>
    </nav>
  );
};

export default ChatSidebar;
