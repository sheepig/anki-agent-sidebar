import type { JSX, RefObject } from "preact";
import { cn } from "@/lib/utils";

export type InputProps = JSX.HTMLAttributes<HTMLInputElement> & {
  type?: string;
  value?: string;
  placeholder?: string;
  disabled?: boolean;
  list?: string;
  autocomplete?: string;
  inputRef?: RefObject<HTMLInputElement>;
};

export function Input({ class: className, type = "text", inputRef, ...props }: InputProps) {
  return (
    <input
      ref={inputRef}
      type={type}
      class={cn(
        "flex h-7 w-full min-w-0 rounded-md border border-input bg-card px-2 py-1 text-xs text-foreground placeholder:text-muted-foreground/80 transition-colors focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/20 disabled:cursor-not-allowed disabled:opacity-50",
        className as string,
      )}
      {...props}
    />
  );
}
