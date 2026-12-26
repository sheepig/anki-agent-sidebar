import type { JSX } from "preact";
import { cn } from "@/lib/utils";

export type NativeSelectProps = JSX.HTMLAttributes<HTMLSelectElement> & {
  value?: string;
  disabled?: boolean;
};

export function NativeSelect({ class: className, ...props }: NativeSelectProps) {
  return (
    <select
      class={cn(
        "h-7 w-full min-w-0 rounded-md border border-input bg-card px-2 py-0.5 text-xs text-foreground transition-colors focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/20 disabled:cursor-not-allowed disabled:opacity-50",
        className as string,
      )}
      {...props}
    />
  );
}
