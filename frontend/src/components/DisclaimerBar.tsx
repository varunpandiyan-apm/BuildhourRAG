import { ShieldCheck } from "lucide-react";

export default function DisclaimerBar() {
  return (
    <p className="flex items-center justify-center gap-1.5 px-4 pb-2 text-center text-[11px] text-muted sm:text-xs">
      <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      Facts-only. No investment advice.
    </p>
  );
}
