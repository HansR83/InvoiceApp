import { useQuery } from "@tanstack/react-query";
import * as React from "react";
import { useDebounced } from "@/hooks/useDebounced";
import { cn } from "@/lib/utils";

interface Props<T> {
  id: string;
  value: string;                         // text shown in the input
  onTextChange: (text: string) => void;
  onSelect: (item: T) => void;
  fetcher: (q: string) => Promise<T[]>;
  queryKey: string;
  render: (item: T) => React.ReactNode;
  itemKey: (item: T) => string | number;
  placeholder?: string;
  className?: string;
  minChars?: number;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
}

/** Accessible combobox (WAI-ARIA 1.2 pattern): type to search, arrows to move, Enter to pick, Esc to close. */
export function Autocomplete<T>({ id, value, onTextChange, onSelect, fetcher, queryKey, render, itemKey, placeholder,
  className, minChars = 1, ...aria }: Props<T>) {
  const [open, setOpen] = React.useState(false);
  const [active, setActive] = React.useState(0);
  const q = useDebounced(value, 200);
  const results = useQuery({ queryKey: [queryKey, q], queryFn: () => fetcher(q), enabled: open && q.length >= minChars });
  const items = results.data ?? [];
  const listId = `${id}-list`;

  const pick = (item: T) => { onSelect(item); setOpen(false); };
  return (
    <div className={cn("relative", className)}>
      <input
        id={id}
        role="combobox"
        aria-expanded={open && items.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && items[active] ? `${id}-opt-${active}` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        aria-invalid={aria["aria-invalid"]}
        aria-describedby={aria["aria-describedby"]}
        onChange={(e) => { onTextChange(e.target.value); setOpen(true); setActive(0); }}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setActive((a) => Math.min(a + 1, items.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          else if (e.key === "Enter" && open && items[active]) { e.preventDefault(); pick(items[active]); }
          else if (e.key === "Escape") setOpen(false);
        }}
        className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring aria-[invalid=true]:border-destructive"
      />
      {open && items.length > 0 && (
        <ul id={listId} role="listbox" className="absolute z-40 mt-1 max-h-64 w-full min-w-64 overflow-auto rounded-md border bg-card py-1 shadow-lg">
          {items.map((item, i) => (
            <li
              key={itemKey(item)}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => { e.preventDefault(); pick(item); }}
              onMouseEnter={() => setActive(i)}
              className={cn("cursor-pointer px-3 py-2 text-sm", i === active && "bg-muted")}
            >
              {render(item)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
