import ChatWindow from "@/components/ChatWindow";

export default function Home() {
  return (
    <div className="flex h-dvh flex-col">
      <header className="shrink-0 border-b border-border bg-white/80 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-3xl items-center justify-between px-4">
          <div className="flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent-strong text-sm font-bold text-white">
              G
            </span>
            <div className="leading-tight">
              <p className="text-sm font-semibold tracking-tight">
                HDFC Mutual Fund FAQ
              </p>
              <p className="text-[11px] text-muted">
                Answered from official Groww pages
              </p>
            </div>
          </div>
          <span className="hidden rounded-full border border-border bg-background px-2.5 py-1 text-[11px] font-medium text-muted sm:inline">
            Facts only
          </span>
        </div>
      </header>

      <ChatWindow />
    </div>
  );
}
