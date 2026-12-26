import { type VariantProps, cva } from "class-variance-authority";
import type { JSX } from "preact";
import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md text-xs font-medium transition-colors cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40 disabled:pointer-events-none disabled:opacity-45",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground border border-primary hover:bg-primary-hover",
        secondary:
          "bg-secondary text-secondary-foreground border border-border hover:border-border-strong hover:bg-muted",
        outline:
          "bg-card text-foreground border border-border hover:bg-muted hover:border-border-strong",
        accentOutline:
          "bg-accent text-accent-foreground border border-accent-border hover:bg-primary hover:text-primary-foreground hover:border-primary",
        ghost:
          "bg-transparent text-muted-foreground border border-transparent hover:bg-muted hover:text-foreground",
        destructive:
          "bg-destructive-soft text-destructive border border-destructive-border hover:bg-destructive hover:text-destructive-foreground hover:border-destructive",
      },
      size: {
        default: "h-7 px-2.5 py-1",
        sm: "h-6 px-2 text-[11.5px]",
        xs: "h-5 px-1.5 text-[11px]",
        icon: "h-7 w-7 p-0",
        iconSm: "h-6 w-6 p-0",
      },
    },
    defaultVariants: {
      variant: "outline",
      size: "default",
    },
  },
);

export type ButtonProps = Omit<JSX.HTMLAttributes<HTMLButtonElement>, "size"> &
  VariantProps<typeof buttonVariants> & {
    type?: "button" | "submit" | "reset";
    disabled?: boolean;
  };

export function Button({
  class: className,
  variant,
  size,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      class={cn(buttonVariants({ variant, size }), className as string)}
      {...props}
    />
  );
}
