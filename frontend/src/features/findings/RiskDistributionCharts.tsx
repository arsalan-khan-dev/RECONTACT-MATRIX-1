import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

function DistributionChart({
  title,
  values,
  color,
}: {
  title: string;
  values: Record<string, number>;
  color: string;
}) {
  const data = Object.entries(values).map(([name, count]) => ({
    name: name.replaceAll("_", " "),
    count,
  }));
  return (
    <div className="min-w-0">
      <h3 className="mb-2 text-xs font-medium capitalize text-text-secondary">{title}</h3>
      {data.length === 0 ? (
        <p className="py-8 text-center text-xs text-text-muted">No records</p>
      ) : (
        <div role="img" aria-label={`${title} distribution`} className="h-48 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 4, right: 12, bottom: 4, left: -20 }}>
              <CartesianGrid stroke="#243042" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 10 }} />
              <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 10 }} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#111923",
                  borderColor: "#243042",
                  color: "#E6EDF3",
                }}
              />
              <Bar dataKey="count" fill={color} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function RiskDistributionCharts({
  bySeverity,
  byStatus,
  byPriority,
}: {
  bySeverity: Record<string, number>;
  byStatus: Record<string, number>;
  byPriority: Record<string, number>;
}) {
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <DistributionChart title="Severity distribution" values={bySeverity} color="#F87171" />
      <DistributionChart title="Status distribution" values={byStatus} color="#60A5FA" />
      <DistributionChart title="Risk priority distribution" values={byPriority} color="#A78BFA" />
    </div>
  );
}
