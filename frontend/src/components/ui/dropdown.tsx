import type { ComponentChildren, JSX } from "preact";
import { useEffect, useRef } from "preact/hooks";
import { cn } from "@/lib/utils";

export interface DropdownProps {
  id?: string;
  open: boolean;
  onClose: () => void;
  class?: string;
  children: ComponentChildren;
}

export function Dropdown({ id, open, onClose, class: className, children }: DropdownProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        onClose();
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("click", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  return (
    <div id={id} ref={ref} class={cn("relative", className)}>
      {children}
    </div>
  );
}

export interface DropdownMenuProps {
  id?: string;
  open: boolean;
  class?: string;
  children: ComponentChildren;
}

export function DropdownMenu({ id, open, class: className, children }: DropdownMenuProps) {
  return (
    <div
      id={id}
      role="listbox"
      hidden={!open}
      class={cn(
        "absolute left-0 top-[calc(100%+5px)] z-30 max-h-[300px] w-[max(100%,248px)] max-w-[calc(100vw-24px)] overflow-y-auto rounded-lg border border-border bg-popover p-1 shadow-[var(--shadow-menu)]",
        className,
      )}
    >
      {children}
    </div>
  );
}

export type DropdownItemProps = JSX.HTMLAttributes<HTMLDivElement> & {
  selected?: boolean;
  disabled?: boolean;
};

export function DropdownItem({
  selected = false,
  disabled = false,
  class: className,
  ...props
}: DropdownItemProps) {
  return (
    <div
      role="option"
      aria-disabled={disabled ? "true" : "false"}
      aria-selected={selected ? "true" : "false"}
      class={cn(
        "flex items-center justify-between gap-2 rounded-md px-2 py-1.5 text-xs transition-colors",
        disabled
          ? "cursor-default text-muted-foreground opacity-75"
          : "cursor-pointer text-foreground hover:bg-muted",
        selected && "selected bg-accent text-accent-foreground font-medium",
        className as string,
      )}
      {...props}
    />
  );
}

export function DropdownFooter({ class: className, ...props }: JSX.HTMLAttributes<HTMLDivElement>) {
  return <div class={cn("mt-1 border-t border-border pt-1", className as string)} {...props} />;
}
