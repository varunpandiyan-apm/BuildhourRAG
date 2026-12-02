"use client";

import { SendHorizontal } from "lucide-react";
import { useEffect } from "react";
import type { KeyboardEvent, RefObject } from "react";

type ComposerProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
  inputRef?: RefObject<HTMLTextAreaElement | null>;
};

export default function Composer({
  value,
  onChange,
  onSubmit,
  disabled = false,
  inputRef,
}: ComposerProps) {
  const canSend = value.trim().length > 0 && !disabled;

  useEffect(() => {
    const textarea = inputRef?.current;
    if (!textarea) {
      return;
    }
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 160)}px`;
  }, [inputRef, value]);

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (canSend) {
        onSubmit();
      }
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (canSend) {
          onSubmit();
        }
      }}
      className="flex items-end gap-2 rounded-2xl border border-border bg-white p-2 shadow-sm transition-colors focus-within:border-accent-strong"
    >
      <label htmlFor="chat-composer" className="sr-only">
        Ask about HDFC Mutual Fund
      </label>
      <textarea
        id="chat-composer"
        ref={inputRef}
        rows={1}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask about HDFC Mutual Fund…"
        aria-describedby="composer-hint"
        className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm leading-6 outline-none placeholder:text-muted disabled:cursor-not-allowed"
      />
      <button
        type="submit"
        disabled={!canSend}
        aria-label="Send message"
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent-strong text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        <SendHorizontal className="h-4 w-4" aria-hidden="true" />
      </button>
      <span id="composer-hint" className="sr-only">
        Press Enter to send, Shift+Enter for a new line.
      </span>
    </form>
  );
}
