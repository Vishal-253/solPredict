import { useMemo } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, CloudSun, Compass, WifiOff, ServerOff, ShieldAlert, Zap } from "lucide-react";
import { api } from "@/services/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Badge, Button } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { fmtAlreadyPct, fmtInt, fmtNum, fmtPct, fmtUtcShort, policyColor, policyLabel } from "@/utils/format";

const PIPELINE_STEPS = [
  { step: "1", title: "Folsom History", desc: "1-min measured GHI/DNI/DHI (no gaps bridged)", origin: "measured" as const },
  { step: "2", title: "ML Forecasts", desc: "5 / 10 / 15 min direct nowcasts + regime quantiles", origin: "prediction" as const },
  { step: "3", title: "PVWatts Physics", desc: "Isotropic POA & Faiman cell temp across 25 angles", origin: "simulation" as const },
  { step: "4", title: "Power Surrogate", desc: "Random Forest predicts p.u. output × 100 W panel", origin: "simulation" as const },
  { step: "5", title: "Motor & Uncertainty", desc: "0.05 Wh startup + 0.005 Wh/° + paired penalty", origin: "simulation" as const },
  { step: "6", title: "Recommend / Hold", desc: "Safe hold on low light, cooldown, or missing cal.", origin: "system" as const },
  { step: "7", title: "Offline Replay", desc: "1,087 test windows across 12 representative days", origin: "simulation" as const },
];

export default function OverviewPage() {
  const overviewQuery = useQuery({
    queryKey: ["overview"],
    queryFn: ({ signal }) => api.overview(signal),
    staleTime: 5 * 60_000,
  });

  const replayByPolicy = useMemo(() => {
    const rows = overviewQuery.data?.data.replay ?? [];
    return Object.fromEntries(rows.map((r) => [r.policy, r]));
  }, [overviewQuery.data]);

  const ghiSummary = useMemo(() => {
    const rows = overviewQuery.data?.data.forecast_ghi ?? [];
    return [5, 10, 15].map((h) => {
      const sub = rows.filter((r) => r.horizon_minutes === h);
      const ml = sub.find((r) => r.model !== "persistence" && r.model !== "smart_persistence");
      const pers = sub.find((r) => r.model === "persistence");
      const smart = sub.find((r) => r.model === "smart_persistence");
      return { horizon: h, ml, pers, smart };
    });
  }, [overviewQuery.data]);

  if (overviewQuery.isLoading) return <LoadingPanel label="Loading benchmark overview…" />;
  if (overviewQuery.isError) {
    return (
      <ErrorPanel
        message={overviewQuery.error instanceof Error ? overviewQuery.error.message : "Failed to load overview"}
        onRetry={() => overviewQuery.refetch()}
      />
    );
  }

  const data = overviewQuery.data!.data;
  const meta = overviewQuery.data!.meta;
  const astro = replayByPolicy.astronomical;
  const fcNet = replayByPolicy.ml_forecast_net;
  const fcRobust = replayByPolicy.ml_forecast_robust;
  const fixed = replayByPolicy.fixed;

  const orderedPolicies = [
    "fixed",
    "astronomical",
    "ml_forecast_robust",
    "ml_current_net",
    "ml_current_max",
    "physics_persistence",
    "ml_forecast_net",
  ].filter((p) => replayByPolicy[p]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="solPredict Research Overview"
        subtitle="AI/ML Integrated Solar Tracking and Weather Monitoring System Using IoT — traceable proof-of-concept benchmarks, offline policy replay, and interactive tracking analysis."
      >
        <Badge variant="muted">
          <WifiOff className="h-3 w-3" /> Radar: Unavailable
        </Badge>
        <Badge variant="muted">
          <ServerOff className="h-3 w-3" /> Hardware: Offline
        </Badge>
        <Button asChild size="sm">
          <Link to="/tracking">
            Open Simulator <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </Button>
      </PageHeader>

      <WarningsBanner warnings={meta.warnings} />

      {/* Explicit Scope Notice */}
      <div className="flex flex-col gap-2 rounded-lg border border-sky-500/30 bg-sky-500/5 px-4 py-3 text-xs text-foreground sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-2">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-sky-600 dark:text-sky-400" />
          <p>
            <strong>Offline Proof of Concept:</strong> Energy figures below come from base motor-cost (1×) simulation replay across{" "}
            <strong className="tabular-nums">{fmtInt(data.coverage?.windows)}</strong> valid 15-minute windows (
            <strong className="tabular-nums">{fmtNum(data.coverage?.hours_evaluated, 2)} h</strong>) from{" "}
            {fmtUtcShort(data.coverage?.first_issue)} to {fmtUtcShort(data.coverage?.last_issue)}. No live actuator or campus radar feed is connected.
          </p>
        </div>
        <OriginBadge origin="simulation" />
      </div>

      {/* Primary KPIs */}
      <section aria-label="Simulation replay summary metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <div className="flex items-center justify-between">
              <CardDescription>ML Forecast Net Policy</CardDescription>
              <OriginBadge origin="simulation" />
            </div>
            <CardTitle className="text-2xl font-bold tabular-nums">
              {fcNet ? `${fmtNum(fcNet.net_wh, 2)} Wh` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground space-y-1 tabular-nums">
            <p>
              <span className="font-semibold text-teal-700 dark:text-teal-400">
                {fcNet ? fmtAlreadyPct(fcNet.pct_vs_astronomical, 2) : "—"}
              </span>{" "}
              vs astronomical ({fcNet ? `${fmtNum(fcNet.delta_vs_astronomical_wh, 2)} Wh` : "—"})
            </p>
            <p>{fcNet ? `${fcNet.moves} moves · ${fmtNum(fcNet.motor_wh, 2)} Wh motor cost` : "No data"}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <div className="flex items-center justify-between">
              <CardDescription>Astronomical Baseline</CardDescription>
              <OriginBadge origin="simulation" />
            </div>
            <CardTitle className="text-2xl font-bold tabular-nums">
              {astro ? `${fmtNum(astro.net_wh, 2)} Wh` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground space-y-1 tabular-nums">
            <p>Comparator baseline (fixed 0°: {fixed ? `${fmtNum(fixed.net_wh, 2)} Wh` : "—"})</p>
            <p>{astro ? `${astro.moves} moves · ${astro.unnecessary_moves} unnecessary` : "No data"}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <div className="flex items-center justify-between">
              <CardDescription>ML Forecast Robust</CardDescription>
              <OriginBadge origin="simulation" />
            </div>
            <CardTitle className="text-2xl font-bold tabular-nums">
              {fcRobust ? `${fmtNum(fcRobust.net_wh, 2)} Wh` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground space-y-1 tabular-nums">
            <p>
              <span className="font-semibold text-rose-700 dark:text-rose-400">
                {fcRobust ? fmtAlreadyPct(fcRobust.pct_vs_astronomical, 2) : "—"}
              </span>{" "}
              vs astronomical (traded energy for fewer moves)
            </p>
            <p>{fcRobust ? `${fcRobust.moves} moves · ${fcRobust.unnecessary_moves} unnecessary` : "No data"}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <div className="flex items-center justify-between">
              <CardDescription>Power Surrogate (Test)</CardDescription>
              <OriginBadge origin="simulation" />
            </div>
            <CardTitle className="text-2xl font-bold tabular-nums">
              {data.power_test ? `${fmtNum(data.power_test.rmse, 6)} p.u.` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground space-y-1 tabular-nums">
            <p>
              {data.power_test
                ? `≈ ${fmtNum(data.power_test.rmse * 100, 3)} W on 100 W panel (${data.power_test.model})`
                : "Unavailable"}
            </p>
            <p>
              {data.power_test
                ? `${fmtInt(data.power_test.samples)} held-out rows · R²=${fmtNum(data.power_test.r2, 5)}`
                : "—"}
            </p>
          </CardContent>
        </Card>
      </section>

      {/* Forecast GHI cards */}
      <section aria-label="Held-out GHI forecast RMSE" className="grid gap-4 md:grid-cols-3">
        {ghiSummary.map(({ horizon, ml, pers, smart }) => (
          <Card key={horizon}>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="text-sm">Folsom GHI {horizon}-min Nowcast (Test)</CardTitle>
                <OriginBadge origin="prediction" />
              </div>
              <CardDescription>
                Model: <span className="font-mono">{ml?.model ?? "—"}</span> · {fmtInt(ml?.samples)} samples · W/m²
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 tabular-nums">
              <div className="flex items-baseline justify-between">
                <span className="text-2xl font-bold">{ml ? `${fmtNum(ml.rmse, 2)}` : "—"} <span className="text-xs font-normal text-muted-foreground">W/m² RMSE</span></span>
                <Badge variant="prediction">
                  Skill {fmtPct(ml?.skill_vs_persistence, 1)}
                </Badge>
              </div>
              <div className="flex justify-between text-xs text-muted-foreground border-t pt-2">
                <span>Persistence: {pers ? fmtNum(pers.rmse, 2) : "—"} W/m²</span>
                <span>Smart: {smart ? fmtNum(smart.rmse, 2) : "—"} W/m²</span>
              </div>
            </CardContent>
          </Card>
        ))}
      </section>

      {/* Chart + System Readiness */}
      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Simulated Net Energy vs Moves (Motor Multiplier 1×)</CardTitle>
                <CardDescription>
                  Unit: Wh (net) and move count · Scope: 1,087 common UTC test windows · 100 W assumed panel
                </CardDescription>
              </div>
              <OriginBadge origin="simulation" />
            </div>
          </CardHeader>
          <CardContent>
            <PlotlyChart
              ariaLabel="Grouped bar chart comparing net energy in Wh and actuator moves across tracking policies"
              height={320}
              data={[
                {
                  type: "bar",
                  name: "Net Energy (Wh)",
                  x: orderedPolicies.map((p) => policyLabel(p)),
                  y: orderedPolicies.map((p) => replayByPolicy[p].net_wh),
                  marker: { color: orderedPolicies.map((p) => policyColor(p)) },
                  text: orderedPolicies.map((p) => `${fmtNum(replayByPolicy[p].net_wh, 0)} Wh`),
                  textposition: "auto",
                  yaxis: "y",
                },
                {
                  type: "scatter",
                  mode: "lines+markers",
                  name: "Actuator Moves",
                  x: orderedPolicies.map((p) => policyLabel(p)),
                  y: orderedPolicies.map((p) => replayByPolicy[p].moves),
                  line: { color: "#0284c7", width: 2, dash: "dot" },
                  marker: { size: 8, symbol: "diamond", color: "#0284c7" },
                  yaxis: "y2",
                },
              ]}
              layout={{
                xaxis: { tickangle: -18, automargin: true },
                yaxis: { title: { text: "Net Energy (Wh)" }, range: [3100, 4800] },
                yaxis2: { title: { text: "Moves (count)" }, overlaying: "y", side: "right", showgrid: false, rangemode: "tozero" },
                margin: { t: 36, r: 58, b: 84, l: 64 },
              }}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Capability Readiness & Quick Links</CardTitle>
            <CardDescription>Verified live from backend `/api/health` (read-only)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <ul className="space-y-2 text-xs">
              {Object.entries(data.availability).map(([key, ok]) => (
                <li key={key} className="flex items-center justify-between rounded-md border px-3 py-2">
                  <span className="font-mono text-[11px]">{key}</span>
                  <span className={ok ? "inline-flex items-center gap-1 font-medium text-teal-700 dark:text-teal-400" : "font-medium text-destructive"}>
                    {ok && <CheckCircle2 className="h-3.5 w-3.5" />}
                    {ok ? "Available" : "Unavailable"}
                  </span>
                </li>
              ))}
            </ul>

            <div className="grid grid-cols-1 gap-2 pt-1">
              <Button asChild variant="outline" size="sm" className="justify-between">
                <Link to="/weather">
                  <span className="inline-flex items-center gap-2"><CloudSun className="h-3.5 w-3.5" /> Weather & Nowcasts</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm" className="justify-between">
                <Link to="/power">
                  <span className="inline-flex items-center gap-2"><Zap className="h-3.5 w-3.5" /> Power & Angle Sweeps</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm" className="justify-between">
                <Link to="/tracking">
                  <span className="inline-flex items-center gap-2"><Compass className="h-3.5 w-3.5" /> 3D Tracking Simulator</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* End-to-End Pipeline Diagram */}
      <Card>
        <CardHeader>
          <CardTitle>End-to-End Experiment Pipeline</CardTitle>
          <CardDescription>
            Data provenance flows from measured observations through forecasting, physics-derived power modeling, and risk-adjusted control.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
            {PIPELINE_STEPS.map((item) => (
              <li key={item.step} className="relative flex flex-col gap-1.5 rounded-lg border bg-muted/30 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-primary text-[11px] font-bold text-primary-foreground tabular-nums">
                    {item.step}
                  </span>
                  <OriginBadge origin={item.origin} />
                </div>
                <p className="text-xs font-semibold text-foreground">{item.title}</p>
                <p className="text-[11px] leading-snug text-muted-foreground">{item.desc}</p>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </div>
  );
}
