import type { JSX, RefObject } from "preact";
import { cn } from "@/lib/utils";

export type TextareaProps = JSX.HTMLAttributes<HTMLTextAreaElement> & {
  value?: string;
  placeholder?: string;
  rows?: number;
  disabled?: boolean;
  textareaRef?: RefObject<HTMLTextAreaElement>;
};

export function Textarea({ class: className, textareaRef, ...props }: TextareaProps) {
  return (
    <textarea
      ref={textareaRef}
      class={cn(
        "flex w-full min-w-0 rounded-md border border-input bg-card px-2.5 py-1.5 text-xs leading-relaxed text-foreground placeholder:text-muted-foreground/80 transition-colors focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/20 disabled:cursor-not-allowed disabled:opacity-50",
        className as string,
      )}
      {...props}
    />
  );
}
