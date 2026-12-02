import { RotateCcw } from "lucide-react";

import CitationLink from "@/components/CitationLink";
import type { Message } from "@/types";

type MessageBubbleProps = {
  message: Message;
  onRetry?: (messageId: string, prompt: string) => void;
};

const LAST_UPDATED = /^last updated from sources:/i;

function splitLastUpdated(content: string) {
  const lines = content.split("\n");
  const index = lines.findIndex((line) => LAST_UPDATED.test(line.trim()));
  if (index === -1) {
    return { body: content, footer: null };
  }
  return {
    body: lines.slice(0, index).join("\n").trim(),
    footer: lines[index].trim(),
  };
}

export default function MessageBubble({ message, onRetry }: MessageBubbleProps) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-accent-strong px-4 py-2.5 text-sm leading-6 text-white shadow-sm sm:max-w-[75%]">
          {message.content}
        </div>
      </div>
    );
  }

  if (message.error) {
    const retryPrompt = message.retryPrompt;
    return (
      <div
        role="alert"
        className="flex flex-col gap-2 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 sm:flex-row sm:items-center sm:justify-between"
      >
        <span>
          {message.errorMessage ??
            "Couldn't reach the assistant. Try again."}
        </span>
        {retryPrompt && onRetry ? (
          <button
            type="button"
            onClick={() => onRetry(message.id, retryPrompt)}
            className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-lg border border-red-300 bg-white px-2.5 py-1.5 text-xs font-medium text-red-800 transition-colors hover:bg-red-100 sm:self-auto"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        ) : null}
      </div>
    );
  }

  const { body, footer } = splitLastUpdated(message.content);

  return (
    <div className="flex gap-3">
      <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-xs font-bold text-accent-strong">
        G
      </span>
      <div className="min-w-0 flex-1">
        <div className="rounded-2xl rounded-tl-md border border-border bg-white px-4 py-3 text-sm leading-6 shadow-sm">
          <p className="whitespace-pre-wrap break-words">{body}</p>
          {message.citation ? <CitationLink citation={message.citation} /> : null}
          {footer ? (
            <p className="mt-2 border-t border-border pt-2 text-[11px] text-muted">
              {footer}
            </p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
