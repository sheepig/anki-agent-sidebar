import type { JSX } from "preact";
import { cn } from "@/lib/utils";

export function Card({ class: className, ...props }: JSX.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      class={cn("rounded-lg border border-border bg-card text-card-foreground", className as string)}
      {...props}
    />
  );
}

export function CardHeader({ class: className, ...props }: JSX.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      class={cn("flex items-center gap-1.5 text-xs font-semibold text-foreground", className as string)}
      {...props}
    />
  );
}
