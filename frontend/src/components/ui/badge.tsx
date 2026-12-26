import { type VariantProps, cva } from "class-variance-authority";
import type { JSX } from "preact";
import { cn } from "@/lib/utils";

export const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-1.5 py-0.5 text-[10.5px] font-medium leading-tight whitespace-nowrap",
  {
    variants: {
      variant: {
        default: "border-accent-border bg-accent text-accent-foreground",
        secondary: "border-border bg-muted text-muted-foreground",
        success: "border-success-border bg-success-soft text-success",
        warning: "border-warning-border bg-warning-soft text-warning",
        destructive: "border-destructive-border bg-destructive-soft text-destructive",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export type BadgeProps = JSX.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>;

export function Badge({ class: className, variant, ...props }: BadgeProps) {
  return <span class={cn(badgeVariants({ variant }), className as string)} {...props} />;
}
