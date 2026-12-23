import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { ReplayDailyRow, ReplayPairedDayRow } from "@/types/api";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Select } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { fmtAlreadyPct, fmtInt, fmtNum, fmtUtcShort, policyColor, policyLabel } from "@/utils/format";

export default function EnergyPage() {
  const [multiplier, setMultiplier] = useState<number>(1);
  const [selectedPolicy, setSelectedPolicy] = useState<string>("");

  const comparisonQuery = useQuery({
    queryKey: ["simulation-comparison", multiplier, selectedPolicy],
    queryFn: ({ signal }) =>
      api.simulationComparison(
        {
          motor_multiplier: multiplier,
          policy: selectedPolicy || undefined,
        },
        signal,
      ),
    staleTime: 10 * 60_000,
  });

  const dailyQuery = useQuery({
    queryKey: ["simulation-results", "daily"],
    queryFn: ({ signal }) => api.simulationResults<ReplayDailyRow>({ view: "daily", limit: 500 }, signal),
    staleTime: 10 * 60_000,
  });

  const pairedQuery = useQuery({
    queryKey: ["simulation-results", "paired_daily"],
    queryFn: ({ signal }) => api.simulationResults<ReplayPairedDayRow>({ view: "paired_daily", limit: 100 }, signal),
    staleTime: 10 * 60_000,
  });

  const cumulativeByPolicy = useMemo(() => {
    const rows = dailyQuery.data?.data.page.rows ?? [];
    const grouped: Record<string, { days: string[]; cumNet: number[] }> = {};
    const sorted = [...rows].sort((a, b) => a.day.localeCompare(b.day));
    for (const r of sorted) {
      if (selectedPolicy && r.policy !== selectedPolicy) continue;
      if (!grouped[r.policy]) grouped[r.policy] = { days: [], cumNet: [] };
      const arr = grouped[r.policy];
      const prev = arr.cumNet.length ? arr.cumNet[arr.cumNet.length - 1] : 0;
      arr.days.push(r.day.slice(0, 10));
      arr.cumNet.push(prev + r.net_wh);
    }
    return grouped;
  }, [dailyQuery.data, selectedPolicy]);

  if (comparisonQuery.isLoading) return <LoadingPanel label="Loading simulation replay aggregates…" />;
  if (comparisonQuery.isError) {
    return (
      <ErrorPanel
        message={comparisonQuery.error instanceof Error ? comparisonQuery.error.message : "Failed to load replay data"}
        onRetry={() => comparisonQuery.refetch()}
      />
    );
  }

  const { summary, manifest, sensitivity } = comparisonQuery.data!.data;
  const pairedRows = pairedQuery.data?.data.page.rows ?? [];
  const pairedPolicies = pairedRows.length
    ? Object.keys(pairedRows[0]).filter((k) => k !== "day" && k !== "astronomical" && (!selectedPolicy || k === selectedPolicy))
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Energy Performance & Replay Trade-offs"
        subtitle="Compare gross, motor, and net Wh across all 7 frozen policies on the identical 1,087-window Folsom test replay. Daily series and decision logs exist only for motor multiplier 1×."
      >
        <Select
          value={String(multiplier)}
          onChange={(e) => setMultiplier(Number(e.target.value))}
          aria-label="Motor cost multiplier"
          className="w-40"
        >
          <option value="0.5">Motor Cost: 0.5×</option>
          <option value="1">Motor Cost: 1.0× (base)</option>
          <option value="2">Motor Cost: 2.0×</option>
        </Select>
        <Select
          value={selectedPolicy}
          onChange={(e) => setSelectedPolicy(e.target.value)}
          aria-label="Filter by policy"
          className="w-52"
        >
          <option value="">All 7 Policies</option>
          <option value="fixed">Fixed Horizontal</option>
          <option value="astronomical">Astronomical Baseline</option>
          <option value="physics_persistence">Physics + Persistence</option>
          <option value="ml_current_max">ML Current Max</option>
          <option value="ml_current_net">ML Current Net</option>
          <option value="ml_forecast_net">ML Forecast Net</option>
          <option value="ml_forecast_robust">ML Forecast Robust</option>
        </Select>
      </PageHeader>

      <WarningsBanner warnings={comparisonQuery.data?.meta.warnings} />

      {/* Coverage Banner */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
        <div className="rounded-lg border bg-card p-3">
          <p className="text-muted-foreground">Evaluated Windows</p>
          <p className="text-lg font-bold tabular-nums">{fmtInt(manifest.windows)} ({fmtNum(manifest.hours_evaluated, 2)} h)</p>
        </div>
        <div className="rounded-lg border bg-card p-3">
          <p className="text-muted-foreground">Calibration Windows</p>
          <p className="text-lg font-bold tabular-nums">{fmtInt(manifest.calibration_windows)} windows</p>
        </div>
        <div className="rounded-lg border bg-card p-3">
          <p className="text-muted-foreground">Paired Uncertainty Penalty</p>
          <p className="text-lg font-bold tabular-nums">{fmtNum(manifest.calibration.penalty_wh, 3)} Wh</p>
        </div>
        <div className="rounded-lg border bg-card p-3">
          <p className="text-muted-foreground">Paired Test Coverage</p>
          <p className="text-lg font-bold tabular-nums">
            {manifest.paired_test_coverage !== null ? `${(manifest.paired_test_coverage * 100).toFixed(1)}%` : "—"}{" "}
            <span className="text-[11px] font-normal text-muted-foreground">({fmtInt(manifest.paired_test_cases)} cases)</span>
          </p>
        </div>
      </div>

      {/* Gross / Net / Motor Bars + Moves */}
      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Gross vs Net Energy (Motor {multiplier}×)</CardTitle>
              <OriginBadge origin="simulation" />
            </div>
            <CardDescription>
              Reconciled identically: <code className="font-mono">net_wh = gross_wh − motor_wh</code> · Units: Wh
            </CardDescription>
          </CardHeader>
          <CardContent>
            <PlotlyChart
              ariaLabel="Grouped bar chart comparing gross Wh and net Wh across tracking policies"
              height={320}
              data={[
                {
                  type: "bar",
                  name: "Gross (Wh)",
                  x: summary.map((r) => policyLabel(r.policy)),
                  y: summary.map((r) => r.gross_wh),
                  marker: { color: "#0284c7" },
                },
                {
                  type: "bar",
                  name: "Net (Wh)",
                  x: summary.map((r) => policyLabel(r.policy)),
                  y: summary.map((r) => r.net_wh),
                  marker: { color: "#d97706" },
                },
              ]}
              layout={{
                barmode: "group",
                xaxis: { tickangle: -18, automargin: true },
                yaxis: { title: { text: "Energy (Wh)" }, range: [3100, 4800] },
                margin: { t: 28, r: 20, b: 84, l: 60 },
              }}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Actuator Moves & Unnecessary Moves ({multiplier}×)</CardTitle>
              <OriginBadge origin="simulation" />
            </div>
            <CardDescription>
              Unnecessary moves are movements that failed to repay their motor energy cost in simulation.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <PlotlyChart
              ariaLabel="Grouped bar chart comparing total moves and unnecessary moves per policy"
              height={320}
              data={[
                {
                  type: "bar",
                  name: "Total Moves",
                  x: summary.map((r) => policyLabel(r.policy)),
                  y: summary.map((r) => r.moves),
                  marker: { color: "#0d9488" },
                },
                {
                  type: "bar",
                  name: "Unnecessary Moves",
                  x: summary.map((r) => policyLabel(r.policy)),
                  y: summary.map((r) => r.unnecessary_moves),
                  marker: { color: "#be123c" },
                },
              ]}
              layout={{
                barmode: "group",
                xaxis: { tickangle: -18, automargin: true },
                yaxis: { title: { text: "Moves (count)" }, rangemode: "tozero" },
                margin: { t: 28, r: 20, b: 84, l: 56 },
              }}
            />
          </CardContent>
        </Card>
      </div>

      {/* Cumulative Net Energy + Paired Daily Delta (base 1x only) */}
      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Cumulative Net Energy Across Replay Days</CardTitle>
              <Badge variant="simulation">Base 1× Only</Badge>
            </div>
            <CardDescription>
              Discrete sum across 12 non-contiguous representative UTC test days (no interpolation across absent days).
            </CardDescription>
          </CardHeader>
          <CardContent>
            {dailyQuery.isLoading ? (
              <LoadingPanel label="Loading daily cumulative series…" />
            ) : (
              <PlotlyChart
                ariaLabel="Cumulative simulated net Wh across the 12 replay days per policy"
                height={320}
                data={Object.entries(cumulativeByPolicy).map(([pol, vals]) => ({
                  type: "scatter",
                  mode: "lines+markers",
                  name: policyLabel(pol),
                  x: vals.days,
                  y: vals.cumNet,
                  line: { color: policyColor(pol), width: 2 },
                  marker: { size: 5 },
                }))}
                layout={{
                  xaxis: { type: "category", title: { text: "Representative UTC Test Day" }, tickangle: -25 },
                  yaxis: { title: { text: "Cumulative Net (Wh)" } },
                  margin: { t: 28, r: 16, b: 70, l: 60 },
                }}
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Paired Daily Net Wh Δ vs Astronomical</CardTitle>
              <Badge variant="simulation">Base 1× Only</Badge>
            </div>
            <CardDescription>
              Positive values indicate the policy outperformed astronomical tracking on that day.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {pairedQuery.isLoading ? (
              <LoadingPanel label="Loading paired daily deltas…" />
            ) : (
              <PlotlyChart
                ariaLabel="Paired daily net energy difference in Wh versus astronomical baseline"
                height={320}
                data={pairedPolicies.map((pol) => ({
                  type: "bar",
                  name: policyLabel(pol),
                  x: pairedRows.map((r) => String(r.day).slice(0, 10)),
                  y: pairedRows.map((r) => Number(r[pol] ?? 0)),
                  marker: { color: policyColor(pol) },
                }))}
                layout={{
                  barmode: "group",
                  xaxis: { type: "category", title: { text: "UTC Test Day" }, tickangle: -25 },
                  yaxis: { title: { text: "Δ Net vs Astronomical (Wh)" } },
                  margin: { t: 28, r: 16, b: 70, l: 60 },
                }}
              />
            )}
          </CardContent>
        </Card>
      </div>

      {/* Exact Reconciliation Table */}
      <Card>
        <CardHeader>
          <CardTitle>Policy Accounting Reconciliation (Motor {multiplier}×)</CardTitle>
          <CardDescription>
            Window: {fmtUtcShort(manifest.first_issue)} → {fmtUtcShort(manifest.last_issue)} · All percentages use astronomical baseline on identical windows.
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs tabular-nums">
            <thead className="border-b text-left text-muted-foreground">
              <tr>
                <th className="py-2 pr-3 font-medium">Policy</th>
                <th className="py-2 px-2 text-right font-medium">Gross (Wh)</th>
                <th className="py-2 px-2 text-right font-medium">Motor (Wh)</th>
                <th className="py-2 px-2 text-right font-medium">Net (Wh)</th>
                <th className="py-2 px-2 text-right font-medium">Δ vs Astro (Wh)</th>
                <th className="py-2 px-2 text-right font-medium">% vs Astro</th>
                <th className="py-2 px-2 text-right font-medium">Moves</th>
                <th className="py-2 px-2 text-right font-medium">Unnec.</th>
                <th className="py-2 pl-2 text-right font-medium">Travel (°)</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {summary.map((r) => (
                <tr key={r.policy} className="hover:bg-muted/40">
                  <td className="py-2 pr-3 font-medium whitespace-nowrap">{policyLabel(r.policy)}</td>
                  <td className="py-2 px-2 text-right">{fmtNum(r.gross_wh, 2)}</td>
                  <td className="py-2 px-2 text-right">{fmtNum(r.motor_wh, 2)}</td>
                  <td className="py-2 px-2 text-right font-semibold">{fmtNum(r.net_wh, 2)}</td>
                  <td className="py-2 px-2 text-right">{fmtNum(r.delta_vs_astronomical_wh, 2)}</td>
                  <td className="py-2 px-2 text-right">{fmtAlreadyPct(r.pct_vs_astronomical, 2)}</td>
                  <td className="py-2 px-2 text-right">{fmtInt(r.moves)}</td>
                  <td className="py-2 px-2 text-right">{fmtInt(r.unnecessary_moves)}</td>
                  <td className="py-2 pl-2 text-right">{fmtNum(r.travel_deg, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Sensitivity Scenarios */}
      <Card>
        <CardHeader>
          <CardTitle>Sensitivity Scenario Reruns (Separate from Base Totals)</CardTitle>
          <CardDescription>
            Independent perturbations of forecasted power (×0.8, ×1.2) and move margin (×0.5, ×2.0).
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs tabular-nums">
            <thead className="border-b text-left text-muted-foreground">
              <tr>
                <th className="py-2 pr-3 font-medium">Scenario</th>
                <th className="py-2 px-2 font-medium">Policy</th>
                <th className="py-2 px-2 text-right font-medium">Gross (Wh)</th>
                <th className="py-2 px-2 text-right font-medium">Motor (Wh)</th>
                <th className="py-2 px-2 text-right font-medium">Net (Wh)</th>
                <th className="py-2 pl-2 text-right font-medium">Moves</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {sensitivity.map((s, i) => (
                <tr key={`${s.scenario}-${s.policy}-${i}`}>
                  <td className="py-1.5 pr-3 font-mono">{s.scenario}</td>
                  <td className="py-1.5 px-2">{policyLabel(s.policy)}</td>
                  <td className="py-1.5 px-2 text-right">{fmtNum(s.gross_wh, 2)}</td>
                  <td className="py-1.5 px-2 text-right">{fmtNum(s.motor_wh, 2)}</td>
                  <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(s.net_wh, 2)}</td>
                  <td className="py-1.5 pl-2 text-right">{fmtInt(s.move)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
