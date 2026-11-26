import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
// components
import { BRAND_SERIES, rgb } from "@/components/branding/eaglelion";

type TChartSpec = {
  type: "bar" | "line" | "pie";
  title?: string;
  labels: string[];
  series: { name: string; values: number[] }[];
};

const COLOURS = BRAND_SERIES.map((triple) => rgb(triple));

// the theme's own colours, so the hover box reads in light and dark mode alike
const TOOLTIP_STYLE = {
  background: "var(--background-color-surface-1)",
  border: "1px solid var(--border-color-subtle)",
  borderRadius: 8,
  fontSize: 12,
  color: "var(--text-color-primary)",
  boxShadow: "0 8px 24px -12px rgba(0, 0, 0, 0.45)",
};
// recharts colours each line of the box itself (dark by default); the theme's text colour keeps it readable
const TOOLTIP_TEXT = { color: "var(--text-color-primary)" };

/** Reads the assistant's chart JSON; anything malformed is dropped rather than drawn wrong. */
const parseSpec = (source: string): TChartSpec | null => {
  try {
    const raw = JSON.parse(source) as Partial<TChartSpec>;
    if (!raw || !["bar", "line", "pie"].includes(raw.type ?? "")) return null;
    const labels = Array.isArray(raw.labels) ? raw.labels.slice(0, 12).map(String) : [];
    const series = (Array.isArray(raw.series) ? raw.series : [])
      .slice(0, 4)
      .map((item) => ({
        name: String(item?.name ?? ""),
        values: (Array.isArray(item?.values) ? item.values : []).slice(0, labels.length).map((value) => Number(value)),
      }))
      .filter((item) => item.values.length === labels.length && item.values.every(Number.isFinite));
    if (labels.length === 0 || series.length === 0) return null;
    return { type: raw.type as TChartSpec["type"], title: raw.title ? String(raw.title) : undefined, labels, series };
  } catch {
    return null;
  }
};

/** A chart the assistant put in its answer (a ```chart block), drawn in the brand colours. */
export function AnswerChart(props: { source: string }) {
  const spec = parseSpec(props.source);
  if (!spec) return null;

  const rows = spec.labels.map((label, index) => ({
    label,
    ...Object.fromEntries(spec.series.map((item) => [item.name, item.values[index]])),
  }));
  const axis = { tick: { fill: "currentColor", fontSize: 11 }, stroke: "currentColor", strokeOpacity: 0.25 };

  return (
    <figure className="my-3 rounded-xl border border-subtle bg-layer-1/60 p-3">
      {spec.title && <figcaption className="mb-2 text-12 font-semibold text-secondary">{spec.title}</figcaption>}
      <div className="h-56 w-full text-tertiary">
        <ResponsiveContainer width="100%" height="100%">
          {spec.type === "pie" ? (
            <PieChart>
              <Pie
                data={spec.labels.map((label, index) => ({ name: label, value: spec.series[0].values[index] }))}
                dataKey="value"
                nameKey="name"
                innerRadius="45%"
                outerRadius="80%"
                paddingAngle={2}
                stroke="none"
              >
                {spec.labels.map((label, index) => (
                  <Cell key={label} fill={COLOURS[index % COLOURS.length]} />
                ))}
              </Pie>
              <Tooltip contentStyle={TOOLTIP_STYLE} itemStyle={TOOLTIP_TEXT} labelStyle={TOOLTIP_TEXT} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          ) : spec.type === "line" ? (
            <LineChart data={rows} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="currentColor" strokeOpacity={0.12} vertical={false} />
              <XAxis dataKey="label" {...axis} />
              <YAxis {...axis} allowDecimals={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} itemStyle={TOOLTIP_TEXT} labelStyle={TOOLTIP_TEXT} />
              {spec.series.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
              {spec.series.map((item, index) => (
                <Line
                  key={item.name}
                  type="monotone"
                  dataKey={item.name}
                  stroke={COLOURS[index % COLOURS.length]}
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                />
              ))}
            </LineChart>
          ) : (
            <BarChart data={rows} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="currentColor" strokeOpacity={0.12} vertical={false} />
              <XAxis dataKey="label" {...axis} />
              <YAxis {...axis} allowDecimals={false} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                itemStyle={TOOLTIP_TEXT}
                labelStyle={TOOLTIP_TEXT}
                cursor={{ fill: "currentColor", fillOpacity: 0.06 }}
              />
              {spec.series.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
              {spec.series.map((item, index) => (
                <Bar
                  key={item.name}
                  dataKey={item.name}
                  fill={COLOURS[index % COLOURS.length]}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={36}
                />
              ))}
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
