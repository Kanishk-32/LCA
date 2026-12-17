import { useReducedMotion } from "motion/react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { BoxContribution, CategoryImpactItem, ClimateScopesData } from "./resultsTypes";

function fmtVal(n: unknown): string {
  const num = Number(n);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  if (abs === 0) return "0";
  if (abs >= 1000) return num.toLocaleString(undefined, { maximumFractionDigits: 1 });
  if (abs >= 1) return num.toLocaleString(undefined, { maximumFractionDigits: 3 });
  return num.toPrecision(3);
}

function fmtAxisVal(n: unknown): string {
  const num = Number(n);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  if (abs === 0) return "0";
  if (abs >= 1e9) return `${(num / 1e9).toFixed(1)}B`;
  if (abs >= 1e6) return `${(num / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${(num / 1e3).toFixed(1)}k`;
  if (abs >= 1) return num.toFixed(1);
  return num.toPrecision(2);
}

const TOOLTIP_STYLE = {
  background: "var(--bg-surface, #112019)",
  border: "1px solid var(--border-strong, rgba(183, 228, 123, 0.28))",
  borderRadius: "10px",
  color: "var(--text-primary, #f6f5ef)",
  fontSize: "12px",
  boxShadow: "0 12px 30px rgba(0,0,0,0.28)",
};

export function HotspotRechart({
  boxes,
  impactUnit,
  mode,
  onFocusNode,
}: {
  boxes: BoxContribution[];
  impactUnit: string;
  mode: "bar" | "waterfall";
  onFocusNode: (nodeId: string) => void;
}) {
  const reduced = Boolean(useReducedMotion());
  const top = boxes.slice(0, 10);
  if (!top.length) return null;

  let running = 0;
  const data = top.map((b) => {
    const start = running;
    running += b.impact;
    const isCredit = b.impact < 0;
    const share = Number(b.share_pct ?? 0);
    const fill = isCredit
      ? "#10b981"
      : share >= 40
        ? "#e15a4f"
        : share >= 15
          ? "#e3a84f"
          : "#1e7550";
    return {
      node_id: b.node_id,
      shortName: b.node_name.length > 26 ? `${b.node_name.slice(0, 24)}…` : b.node_name,
      fullName: b.node_name,
      impact: Number(b.impact.toPrecision(6)),
      absRange: mode === "waterfall" ? [Math.min(start, running), Math.max(start, running)] : b.impact,
      sharePct: share,
      fill,
    };
  });

  const chartHeight = Math.max(220, data.length * 32 + 36);

  return (
    <div style={{ width: "100%", height: chartHeight, minWidth: 240 }}>
      <ResponsiveContainer width="100%" height={chartHeight}>
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 8, right: 20, bottom: 8, left: 8 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(183,228,123,0.12)" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
            tickFormatter={(v) => fmtAxisVal(v)}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
          />
          <YAxis
            type="category"
            dataKey="shortName"
            width={158}
            tick={{ fill: "var(--text-primary)", fontSize: 11.5 }}
            axisLine={false}
            tickLine={false}
          />
          <ReferenceLine x={0} stroke="rgba(183,228,123,0.35)" />
          <Tooltip
            cursor={{ fill: "rgba(183,228,123,0.08)" }}
            contentStyle={TOOLTIP_STYLE}
            formatter={(_val, _name, item) => {
              const row = item?.payload as (typeof data)[number] | undefined;
              if (!row) return ["0", impactUnit];
              return [`${fmtVal(row.impact)} ${impactUnit} (${row.sharePct.toFixed(1)}%)`, row.fullName];
            }}
          />
          <Bar
            dataKey={mode === "waterfall" ? "absRange" : "impact"}
            radius={[0, 6, 6, 0]}
            maxBarSize={22}
            isAnimationActive={!reduced}
            onClick={(entry) => {
              const nid = (entry as unknown as { payload?: { node_id?: string }; node_id?: string })?.payload?.node_id
                || (entry as unknown as { node_id?: string })?.node_id;
              if (nid) onFocusNode(nid);
            }}
            style={{ cursor: "pointer" }}
          >
            {data.map((entry) => (
              <Cell key={entry.node_id} fill={entry.fill} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ScopeRechart({ scopes }: { scopes: ClimateScopesData }) {
  const reduced = Boolean(useReducedMotion());
  const data = [
    {
      name: "Scope 1",
      label: "Direct On-Site",
      impact: Number(scopes.scope_1_impact ?? 0),
      share: Number(scopes.scope_1_share_pct ?? 0),
      fill: "#1e7550",
    },
    {
      name: "Scope 2",
      label: "Purchased Energy",
      impact: Number(scopes.scope_2_impact ?? 0),
      share: Number(scopes.scope_2_share_pct ?? 0),
      fill: "#b7e47b",
    },
    {
      name: "Scope 3",
      label: "Value Chain",
      impact: Number(scopes.scope_3_impact ?? 0),
      share: Number(scopes.scope_3_share_pct ?? 0),
      fill: "#5bb2d6",
    },
  ];

  return (
    <div style={{ width: "100%", height: 150, minWidth: 240 }}>
      <ResponsiveContainer width="100%" height={150}>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(183,228,123,0.12)" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
            tickFormatter={(v) => fmtAxisVal(v)}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={68}
            tick={{ fill: "var(--text-primary)", fontSize: 12, fontWeight: 600 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: "rgba(183,228,123,0.08)" }}
            contentStyle={TOOLTIP_STYLE}
            formatter={(_val, _name, item) => {
              const row = item?.payload as (typeof data)[number] | undefined;
              if (!row) return ["0", scopes.impact_unit];
              return [`${fmtVal(row.impact)} ${scopes.impact_unit} (${row.share.toFixed(1)}%)`, row.label];
            }}
          />
          <Bar dataKey="impact" radius={[0, 6, 6, 0]} maxBarSize={20} isAnimationActive={!reduced}>
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.fill} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function MultiCategoryRechart({
  categories,
}: {
  categories: CategoryImpactItem[];
}) {
  const reduced = Boolean(useReducedMotion());
  const useNormalized = categories.some((c) => c.weighted_score != null || c.normalized_impact != null);
  const data = categories.slice(0, 12).map((cat) => {
    const labelRaw = cat.category.replace(/_/g, " ");
    const val = useNormalized
      ? Number(cat.weighted_score ?? cat.normalized_impact ?? cat.total_impact)
      : Number(cat.total_impact);
    return {
      shortName: labelRaw.length > 22 ? `${labelRaw.slice(0, 20)}…` : labelRaw,
      fullName: labelRaw,
      value: Number.isFinite(val) ? val : 0,
      rawImpact: cat.total_impact,
      unit: cat.impact_unit,
    };
  });

  if (!data.length) return null;

  return (
    <div style={{ width: "100%", height: 205, minWidth: 240 }}>
      <ResponsiveContainer width="100%" height={205}>
        <BarChart data={data} margin={{ top: 8, right: 12, bottom: 28, left: 6 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(183,228,123,0.12)" vertical={false} />
          <XAxis
            dataKey="shortName"
            tick={{ fill: "var(--text-secondary)", fontSize: 10.5 }}
            interval={0}
            angle={-16}
            textAnchor="end"
            height={48}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "var(--text-secondary)", fontSize: 10.5 }}
            tickFormatter={(v) => fmtAxisVal(v)}
            axisLine={false}
            tickLine={false}
            width={62}
          />
          <Tooltip
            cursor={{ fill: "rgba(183,228,123,0.08)" }}
            contentStyle={TOOLTIP_STYLE}
            formatter={(_val, _name, item) => {
              const row = item?.payload as (typeof data)[number] | undefined;
              if (!row) return ["0", ""];
              return [`${fmtVal(row.rawImpact)} ${row.unit}`, row.fullName];
            }}
          />
          <Bar dataKey="value" fill="#b7e47b" radius={[6, 6, 0, 0]} maxBarSize={32} isAnimationActive={!reduced} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
