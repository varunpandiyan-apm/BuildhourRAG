export default function TypingIndicator() {
  return (
    <div className="flex items-center gap-3" aria-label="Assistant is typing">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-xs font-bold text-accent-strong">
        G
      </span>
      <span className="flex items-center gap-1.5 rounded-2xl rounded-tl-md border border-border bg-white px-4 py-3.5 shadow-sm">
        <span className="sr-only">Assistant is typing…</span>
        {[0, 1, 2].map((dot) => (
          <span
            key={dot}
            className="typing-dot h-1.5 w-1.5 rounded-full bg-muted"
            style={{ animationDelay: `${dot * 0.16}s` }}
            aria-hidden="true"
          />
        ))}
      </span>
    </div>
  );
}
