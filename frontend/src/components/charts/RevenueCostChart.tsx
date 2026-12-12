import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { formatMoney } from "@/lib/format";

export interface MonthRow { month: number; revenue: string; costs: string; result: string }

const H = 260, PAD = { top: 12, right: 8, bottom: 28, left: 64 };
const SERIES = [
  { key: "revenue", color: "var(--series-1)" },
  { key: "costs", color: "var(--series-2)" },
] as const;

function niceStep(range: number): number {
  const raw = range / 4;
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw) ?? p * 10;
}

/** Column with a 4px rounded data end and a square end on the baseline (also for negative values). */
function bar(x: number, w: number, y0: number, y1: number): string {
  const h = Math.abs(y1 - y0);
  if (h < 0.5) return "";
  const r = Math.min(4, h, w / 2);
  if (y1 < y0) return `M${x},${y0}V${y1 + r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 + r}V${y0}Z`;
  return `M${x},${y0}V${y1 - r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 - r}V${y0}Z`;
}

const compact = new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR", notation: "compact", maximumFractionDigits: 1 });

/** Revenue against costs per month: grouped columns, hover/focus tooltip, and a table view. */
export function RevenueCostChart({ months, year }: { months: MonthRow[]; year: number }) {
  const { t } = useTranslation();
  const labels = t("dash.months", { returnObjects: true }) as string[];
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(320, Math.floor(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [asTable]);

  const values = months.flatMap((m) => [Number(m.revenue), Number(m.costs)]);
  const lo = Math.min(0, ...values), hi = Math.max(0, ...values);
  const step = niceStep(hi - lo || 1000);
  const yMin = Math.floor(lo / step) * step, yMax = Math.max(step, Math.ceil(hi / step) * step);
  const plotW = width - PAD.left - PAD.right, plotH = H - PAD.top - PAD.bottom;
  const y = (v: number) => PAD.top + ((yMax - v) / (yMax - yMin)) * plotH;
  const band = plotW / 12;
  const barW = Math.min(20, Math.max(4, (band - 10) / 2));
  const ticks: number[] = [];
  for (let v = yMin; v <= yMax + step / 2; v += step) ticks.push(v);
  const zero = y(0);

  const legend = (
    <ul className="flex flex-wrap gap-4 text-sm text-muted-foreground">
      {SERIES.map((s) => (
        <li key={s.key} className="flex items-center gap-2"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: s.color }} aria-hidden />{t(`dash.${s.key}`)}</li>
      ))}
    </ul>
  );

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {legend}
        <button type="button" className="text-sm text-primary hover:underline" onClick={() => setAsTable(!asTable)}>
          {asTable ? t("dash.showChart") : t("dash.showTable")}
        </button>
      </div>
      {asTable ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("dash.chart")} {year}</caption>
            <thead className="text-left text-muted-foreground"><tr>
              <th className="py-1 font-medium">{t("dash.month")}</th><th className="py-1 text-right font-medium">{t("dash.revenue")}</th>
              <th className="py-1 text-right font-medium">{t("dash.costs")}</th><th className="py-1 text-right font-medium">{t("dash.result")}</th>
            </tr></thead>
            <tbody>
              {months.map((m) => (
                <tr key={m.month} className="border-t">
                  <td className="py-1">{labels[m.month - 1]}</td>
                  <td className="py-1 text-right tabular-nums">{formatMoney(m.revenue)}</td>
                  <td className="py-1 text-right tabular-nums">{formatMoney(m.costs)}</td>
                  <td className="py-1 text-right tabular-nums">{formatMoney(m.result)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div ref={box} className="relative" data-testid="revenue-cost-chart">
          <svg width={width} height={H} role="img" aria-label={`${t("dash.chart")} ${year}`} className="block max-w-full overflow-visible">
            {ticks.map((v) => (
              <g key={v}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--border)" strokeWidth={v === 0 ? 1.5 : 1} />
                <text x={PAD.left - 8} y={y(v)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[11px]">{compact.format(v)}</text>
              </g>
            ))}
            {months.map((m, i) => {
              const cx = PAD.left + band * i + band / 2;
              const active = hover === i;
              return (
                <g key={m.month}>
                  {active && <rect x={PAD.left + band * i + 2} y={PAD.top} width={band - 4} height={plotH} rx={4} fill="var(--muted)" />}
                  {SERIES.map((s, si) => {
                    const x = cx - barW - 1 + si * (barW + 2);
                    return <path key={s.key} d={bar(x, barW, zero, y(Number(m[s.key])))} fill={s.color} />;
                  })}
                  <text x={cx} y={H - 8} textAnchor="middle" className="fill-muted-foreground text-[11px]">{labels[m.month - 1]}</text>
                  <rect x={PAD.left + band * i} y={PAD.top} width={band} height={plotH + PAD.bottom} fill="transparent" tabIndex={0}
                        aria-label={`${labels[m.month - 1]}: ${t("dash.revenue")} ${formatMoney(m.revenue)}, ${t("dash.costs")} ${formatMoney(m.costs)}, ${t("dash.result")} ${formatMoney(m.result)}`}
                        onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}
                        className="cursor-default outline-none" />
                </g>
              );
            })}
          </svg>
          {hover !== null && (
            <div role="status" className="pointer-events-none absolute top-0 z-10 grid min-w-44 gap-1 rounded-md border bg-card p-2 text-xs shadow-lg"
                 style={hover < 6 ? { left: PAD.left + band * (hover + 1) + 4 } : { right: width - (PAD.left + band * hover) + 4 }}>
              <div className="font-medium">{labels[hover]} {year}</div>
              {SERIES.map((s) => (
                <div key={s.key} className="flex items-center justify-between gap-3">
                  <span className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} />{t(`dash.${s.key}`)}</span>
                  <span className="tabular-nums">{formatMoney(months[hover][s.key])}</span>
                </div>
              ))}
              <div className="flex justify-between gap-3 border-t pt-1 font-medium"><span>{t("dash.result")}</span><span className="tabular-nums">{formatMoney(months[hover].result)}</span></div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
