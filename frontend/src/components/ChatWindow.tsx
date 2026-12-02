"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import Composer from "@/components/Composer";
import DisclaimerBar from "@/components/DisclaimerBar";
import EmptyState from "@/components/EmptyState";
import MessageBubble from "@/components/MessageBubble";
import TypingIndicator from "@/components/TypingIndicator";
import { ApiError, sendMessage } from "@/lib/api";
import type { ChatMessage, ChatResponse, Message } from "@/types";

// Four turns = at most eight messages; the backend trims to the same window.
const HISTORY_MESSAGES = 8;

function newId() {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function toHistory(messages: Message[]): ChatMessage[] {
  return messages
    .filter((message) => !message.error)
    .slice(-HISTORY_MESSAGES)
    .map((message) => ({ role: message.role, content: message.content }));
}

function assistantMessage(response: ChatResponse): Message {
  return {
    id: newId(),
    role: "assistant",
    content: response.answer,
    citation: response.citation,
    intent: response.intent,
  };
}

export default function ChatWindow() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);

  const inputRef = useRef<HTMLTextAreaElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    bottomRef.current?.scrollIntoView({
      behavior: reducedMotion ? "auto" : "smooth",
      block: "end",
    });
  }, [messages, isSending]);

  const request = useCallback(
    async (prompt: string, conversation: Message[]) => {
      setIsSending(true);
      try {
        const history = toHistory(conversation.slice(0, -1));
        const response = await sendMessage(prompt, history);
        setMessages((previous) => [...previous, assistantMessage(response)]);
      } catch (error) {
        const errorMessage =
          error instanceof ApiError && error.status === 429
            ? error.retryAfter
              ? `Too many requests. Try again in ${error.retryAfter}s.`
              : "Too many requests. Please wait a moment and try again."
            : undefined;
        setMessages((previous) => [
          ...previous,
          {
            id: newId(),
            role: "assistant",
            content: "Couldn't reach the assistant. Try again.",
            error: true,
            errorMessage,
            retryPrompt: prompt,
          },
        ]);
      } finally {
        setIsSending(false);
        inputRef.current?.focus();
      }
    },
    [],
  );

  const submit = useCallback(
    (raw: string) => {
      const prompt = raw.trim();
      if (!prompt || isSending) {
        return;
      }

      const conversation: Message[] = [
        ...messages,
        { id: newId(), role: "user", content: prompt },
      ];
      setMessages(conversation);
      setInput("");
      void request(prompt, conversation);
    },
    [isSending, messages, request],
  );

  const retry = useCallback(
    (messageId: string, prompt: string) => {
      if (isSending) {
        return;
      }
      const index = messages.findIndex((message) => message.id === messageId);
      if (index === -1) {
        return;
      }
      const conversation = messages.slice(0, index);
      setMessages(conversation);
      void request(prompt, conversation);
    },
    [isSending, messages, request],
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div
          role="log"
          aria-live="polite"
          aria-busy={isSending}
          aria-label="Chat messages"
          className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 py-6"
        >
          {messages.length === 0 && !isSending ? (
            <EmptyState onSelect={submit} disabled={isSending} />
          ) : (
            messages.map((message) => (
              <MessageBubble key={message.id} message={message} onRetry={retry} />
            ))
          )}
          {isSending ? <TypingIndicator /> : null}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-border bg-white/90 backdrop-blur">
        <div className="mx-auto w-full max-w-3xl px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2">
          <DisclaimerBar />
          <Composer
            value={input}
            onChange={setInput}
            onSubmit={() => submit(input)}
            disabled={isSending}
            inputRef={inputRef}
          />
        </div>
      </div>
    </div>
  );
}
