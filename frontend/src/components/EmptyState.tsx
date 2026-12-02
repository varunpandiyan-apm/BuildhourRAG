import { MessageCircleQuestion } from "lucide-react";

const EXAMPLE_QUESTIONS = [
  "What is the expense ratio of HDFC Flexi Cap Fund?",
  "What is the lock-in period for HDFC ELSS Tax Saver?",
  "How do I download my capital gains statement?",
];

export default function EmptyState({
  onSelect,
  disabled = false,
}: {
  onSelect: (question: string) => void;
  disabled?: boolean;
}) {
  return (
    <div className="flex flex-col items-center py-10 text-center sm:py-16">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent-soft text-accent">
        <MessageCircleQuestion className="h-6 w-6" aria-hidden="true" />
      </div>
      <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">
        Ask facts about HDFC Mutual Fund schemes
      </h1>
      <p className="mt-2 max-w-md text-sm leading-6 text-muted">
        Expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer and
        benchmark — answered only from official Groww pages, with a source link
        for every answer.
      </p>

      <div className="mt-7 flex w-full max-w-xl flex-col gap-2">
        {EXAMPLE_QUESTIONS.map((question) => (
          <button
            key={question}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(question)}
            className="group flex w-full items-center justify-between gap-3 rounded-xl border border-border bg-white px-4 py-3 text-left text-sm text-foreground shadow-sm transition-colors hover:border-accent hover:bg-accent-soft disabled:cursor-not-allowed disabled:opacity-60"
          >
            <span>{question}</span>
            <span className="text-muted transition-colors group-hover:text-accent">
              &rarr;
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
