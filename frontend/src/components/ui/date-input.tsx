import * as React from "react";
import { cn } from "@/lib/utils";

/** Parses dd-mm-jjjj (also d-m-jj, ddmmjjjj, dd/mm/jjjj) into ISO yyyy-mm-dd, or null. */
export function parseDutchDate(text: string): string | null {
  const t = text.trim();
  let d: number, m: number, y: number;
  const compact = t.match(/^(\d{2})(\d{2})(\d{4})$/);
  const parts = t.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$/);
  if (compact) [d, m, y] = [Number(compact[1]), Number(compact[2]), Number(compact[3])];
  else if (parts) [d, m, y] = [Number(parts[1]), Number(parts[2]), Number(parts[3])];
  else return null;
  if (y < 100) y += 2000;
  const date = new Date(Date.UTC(y, m - 1, d));
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) return null;
  return `${y.toString().padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

export function isoToDutch(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}-${m}-${y}`;
}

interface DateInputProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange"> {
  value: string | null;            // ISO yyyy-mm-dd or null
  onChange: (iso: string | null) => void;
}

/**
 * Text date field in Dutch format (dd-mm-jjjj), independent of the browser locale.
 * Invalid input is kept visible and marked with aria-invalid until it is corrected.
 */
export const DateInput = React.forwardRef<HTMLInputElement, DateInputProps>(
  ({ value, onChange, className, onBlur, "aria-invalid": ariaInvalid, ...props }, ref) => {
    const [text, setText] = React.useState(isoToDutch(value));
    const [invalid, setInvalid] = React.useState(false);
    React.useEffect(() => {
      if (parseDutchDate(text) !== value) setText(isoToDutch(value));
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [value]);
    return (
      <input
        ref={ref}
        inputMode="numeric"
        placeholder="dd-mm-jjjj"
        autoComplete="off"
        value={text}
        aria-invalid={invalid || ariaInvalid ? true : undefined}
        onChange={(e) => {
          setText(e.target.value);
          const iso = parseDutchDate(e.target.value);
          if (iso || e.target.value === "") { setInvalid(false); onChange(iso); }
        }}
        onBlur={(e) => {
          const iso = parseDutchDate(text);
          if (text && !iso) setInvalid(true);
          else if (iso) setText(isoToDutch(iso));
          onBlur?.(e);
        }}
        className={cn(
          "flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring aria-[invalid=true]:border-destructive",
          className,
        )}
        {...props}
      />
    );
  },
);
DateInput.displayName = "DateInput";
