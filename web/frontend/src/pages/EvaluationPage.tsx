import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { ForecastMetric, IntervalMetric, MeasuredMetric, PowerMetric } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Select } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { fmtInt, fmtNum, fmtPct } from "@/utils/format";

type EvalTab = "forecast" | "intervals" | "measured" | "power" | "models";

export default function EvaluationPage() {
  const [tab, setTab] = useState<EvalTab>("forecast");
  const [fcTarget, setFcTarget] = useState("ghi_wm2");
  const [fcSplit, setFcSplit] = useState("test");
  const [measuredSplit, setMeasuredSplit] = useState("test");

  const forecastQuery = useQuery({
    queryKey: ["metrics", "forecast", fcTarget, fcSplit],
    queryFn: ({ signal }) =>
      api.metrics<ForecastMetric>({ family: "forecast", target: fcTarget, split: fcSplit }, signal),
    enabled: tab === "forecast",
    staleTime: 10 * 60_000,
  });

  const intervalQuery = useQuery({
    queryKey: ["metrics", "forecast_intervals"],
    queryFn: ({ signal }) => api.metrics<IntervalMetric>({ family: "forecast_intervals" }, signal),
    enabled: tab === "intervals",
    staleTime: 10 * 60_000,
  });

  const measuredQuery = useQuery({
    queryKey: ["metrics", "measured", measuredSplit],
    queryFn: ({ signal }) => api.metrics<MeasuredMetric>({ family: "measured", split: measuredSplit }, signal),
    enabled: tab === "measured",
    staleTime: 10 * 60_000,
  });

  const powerQuery = useQuery({
    queryKey: ["metrics", "power"],
    queryFn: ({ signal }) => api.metrics<PowerMetric>({ family: "power" }, signal),
    enabled: tab === "power",
    staleTime: 10 * 60_000,
  });

  const modelsQuery = useQuery({
    queryKey: ["models"],
    queryFn: ({ signal }) => api.models(signal),
    enabled: tab === "models",
    staleTime: 10 * 60_000,
  });

  const fcRows = forecastQuery.data?.data.rows ?? [];
  const intRows = intervalQuery.data?.data.rows ?? [];
  const measRows = measuredQuery.data?.data.rows ?? [];
  const pwrRows = powerQuery.data?.data.rows ?? [];
  const models = modelsQuery.data?.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Model Evaluation & Registry"
        subtitle="Chronological day-grouped benchmark metrics (65% train / 15% validation / 10% calibration / 10% test). All tasks are regression; classification metrics (ROC, F1, accuracy) are out of scope."
      >
        <div className="flex flex-wrap rounded-md border bg-card p-1 gap-0.5">
          {(
            [
              ["forecast", "Forecast"],
              ["intervals", "Intervals"],
              ["measured", "Measured"],
              ["power", "Surrogate"],
              ["models", "Models (17)"],
            ] as const
          ).map(([id, label]) => (
            <Button
              key={id}
              size="sm"
              variant={tab === id ? "default" : "ghost"}
              className="h-7 px-3 text-xs"
              onClick={() => setTab(id)}
            >
              {label}
            </Button>
          ))}
        </div>
      </PageHeader>

      {tab === "forecast" && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-3">
            <Select value={fcTarget} onChange={(e) => setFcTarget(e.target.value)} className="w-44" aria-label="Target">
              <option value="ghi_wm2">GHI (W/m²)</option>
              <option value="dni_wm2">DNI (W/m²)</option>
              <option value="dhi_wm2">DHI (W/m²)</option>
            </Select>
            <Select value={fcSplit} onChange={(e) => setFcSplit(e.target.value)} className="w-52" aria-label="Split">
              <option value="test">Test (all held-out)</option>
              <option value="test_daylight">Test Daylight Only</option>
              <option value="test_ghi_ramp_100">Test Ramp ≥100 W/m²</option>
              <option value="validation">Validation (model selection)</option>
            </Select>
            <OriginBadge origin="prediction" />
          </div>

          {forecastQuery.isLoading ? (
            <LoadingPanel />
          ) : forecastQuery.isError ? (
            <ErrorPanel message={forecastQuery.error instanceof Error ? forecastQuery.error.message : "Error"} />
          ) : (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>{fcTarget.toUpperCase()} RMSE by Horizon ({fcSplit})</CardTitle>
                  <CardDescription>Units: W/m² · Lower is better · Compare ML winner directly against persistence baselines.</CardDescription>
                </CardHeader>
                <CardContent>
                  <PlotlyChart
                    ariaLabel="Grouped RMSE bar chart comparing models across 5, 10, and 15 minute horizons"
                    height={300}
                    data={[...new Set(fcRows.map((r) => r.model))].map((mName, idx) => {
                      const sub = fcRows.filter((r) => r.model === mName).sort((a, b) => a.horizon_minutes - b.horizon_minutes);
                      return {
                        type: "bar",
                        name: mName,
                        x: sub.map((r) => `${r.horizon_minutes} min`),
                        y: sub.map((r) => r.rmse),
                        marker: { color: ["#d97706", "#0284c7", "#0d9488", "#6366f1", "#64748b", "#be123c"][idx % 6] },
                      };
                    })}
                    layout={{
                      barmode: "group",
                      yaxis: { title: { text: "RMSE (W/m²)" } },
                      xaxis: { title: { text: "Forecast Horizon" } },
                    }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardContent className="overflow-x-auto pt-5">
                  <table className="w-full text-xs tabular-nums">
                    <thead className="border-b text-left text-muted-foreground">
                      <tr>
                        <th className="py-2 pr-2">Horizon</th>
                        <th className="py-2 px-2">Model</th>
                        <th className="py-2 px-2 text-right">Samples</th>
                        <th className="py-2 px-2 text-right">RMSE (W/m²)</th>
                        <th className="py-2 px-2 text-right">MAE (W/m²)</th>
                        <th className="py-2 px-2 text-right">R²</th>
                        <th className="py-2 px-2 text-right">Bias</th>
                        <th className="py-2 pl-2 text-right">Skill vs Pers.</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {fcRows.map((r, i) => (
                        <tr key={`${r.horizon_minutes}-${r.model}-${i}`}>
                          <td className="py-1.5 pr-2 font-medium">{r.horizon_minutes} min</td>
                          <td className="py-1.5 px-2 font-mono">{r.model}</td>
                          <td className="py-1.5 px-2 text-right">{fmtInt(r.samples)}</td>
                          <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(r.rmse, 2)}</td>
                          <td className="py-1.5 px-2 text-right">{fmtNum(r.mae, 2)}</td>
                          <td className="py-1.5 px-2 text-right">{fmtNum(r.r2, 4)}</td>
                          <td className="py-1.5 px-2 text-right">{fmtNum(r.bias, 2)}</td>
                          <td className="py-1.5 pl-2 text-right">{fmtPct(r.skill_vs_persistence, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>
            </>
          )}
        </div>
      )}

      {tab === "intervals" && (
        <Card>
          <CardHeader>
            <CardTitle>Forecast Interval Calibration Metrics (Nominal 90%)</CardTitle>
            <CardDescription>
              Empirical coverage and mean width (W/m²) across component, horizon, and current GHI regime.
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {intervalQuery.isLoading ? (
              <LoadingPanel />
            ) : (
              <table className="w-full text-xs tabular-nums">
                <thead className="border-b text-left text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-2">Target</th>
                    <th className="py-2 px-2">Horizon</th>
                    <th className="py-2 px-2">Regime</th>
                    <th className="py-2 px-2 text-right">Cal. Rows</th>
                    <th className="py-2 px-2 text-right">Test Samples</th>
                    <th className="py-2 px-2 text-right">Radius (W/m²)</th>
                    <th className="py-2 px-2 text-right">Mean Width (W/m²)</th>
                    <th className="py-2 pl-2 text-right">Empirical Cov.</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {intRows.map((r, i) => (
                    <tr key={`${r.target}-${r.horizon_minutes}-${r.regime}-${i}`}>
                      <td className="py-1.5 pr-2 font-mono">{r.target}</td>
                      <td className="py-1.5 px-2">{r.horizon_minutes} min</td>
                      <td className="py-1.5 px-2">{r.regime}</td>
                      <td className="py-1.5 px-2 text-right">{fmtInt(r.calibration_rows)}</td>
                      <td className="py-1.5 px-2 text-right">{fmtInt(r.samples)}</td>
                      <td className="py-1.5 px-2 text-right">{fmtNum(r.radius, 2)}</td>
                      <td className="py-1.5 px-2 text-right">{fmtNum(r.mean_width, 2)}</td>
                      <td className={`py-1.5 pl-2 text-right font-semibold ${r.coverage < 0.85 ? "text-amber-700 dark:text-amber-400" : "text-teal-700 dark:text-teal-400"}`}>
                        {fmtPct(r.coverage, 1)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      )}

      {tab === "measured" && (
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <Select value={measuredSplit} onChange={(e) => setMeasuredSplit(e.target.value)} className="w-52">
              <option value="test">Test (held-out winners)</option>
              <option value="validation">Validation (all candidates)</option>
            </Select>
            <OriginBadge origin="measured" />
          </div>
          <WarningsBanner warnings={measuredQuery.data?.meta.warnings} />
          <Card>
            <CardContent className="overflow-x-auto pt-5">
              {measuredQuery.isLoading ? (
                <LoadingPanel />
              ) : (
                <table className="w-full text-xs tabular-nums">
                  <thead className="border-b text-left text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-2">Dataset</th>
                      <th className="py-2 px-2">Variant</th>
                      <th className="py-2 px-2">Model</th>
                      <th className="py-2 px-2">Units</th>
                      <th className="py-2 px-2 text-right">Samples</th>
                      <th className="py-2 px-2 text-right">RMSE</th>
                      <th className="py-2 px-2 text-right">MAE</th>
                      <th className="py-2 px-2 text-right">R²</th>
                      <th className="py-2 pl-2 text-right">Bias</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {measRows.map((r, i) => (
                      <tr key={`${r.dataset}-${r.variant}-${r.model}-${i}`}>
                        <td className="py-1.5 pr-2 font-mono">{r.dataset}</td>
                        <td className="py-1.5 px-2 font-mono">{r.variant}</td>
                        <td className="py-1.5 px-2 font-mono">{r.model}</td>
                        <td className="py-1.5 px-2">{r.target_units}</td>
                        <td className="py-1.5 px-2 text-right">{fmtInt(r.samples)}</td>
                        <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(r.rmse, 2)}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(r.mae, 2)}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(r.r2, 4)}</td>
                        <td className="py-1.5 pl-2 text-right">{fmtNum(r.bias, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "power" && (
        <div className="space-y-4">
          <WarningsBanner warnings={powerQuery.data?.meta.warnings} />
          <Card>
            <CardHeader>
              <CardTitle>Power Surrogate Metrics (per-unit, 100 W assumed panel)</CardTitle>
              <CardDescription>Validation candidates and held-out test result vs PVWatts physics labels.</CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {powerQuery.isLoading ? (
                <LoadingPanel />
              ) : (
                <table className="w-full text-xs tabular-nums">
                  <thead className="border-b text-left text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-2">Model</th>
                      <th className="py-2 px-2">Split</th>
                      <th className="py-2 px-2 text-right">Samples</th>
                      <th className="py-2 px-2 text-right">RMSE (p.u.)</th>
                      <th className="py-2 px-2 text-right">MAE (p.u.)</th>
                      <th className="py-2 px-2 text-right">R²</th>
                      <th className="py-2 px-2 text-right">Angular Regret</th>
                      <th className="py-2 pl-2 text-right">Interval Cov.</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {pwrRows.map((r, i) => (
                      <tr key={`${r.model}-${r.split}-${i}`}>
                        <td className="py-1.5 pr-2 font-mono">
                          {r.model}
                          {r.model === "pvwatts_label_reference" && (
                            <Badge variant="muted" className="ml-2">Identity Check</Badge>
                          )}
                        </td>
                        <td className="py-1.5 px-2">{r.split}</td>
                        <td className="py-1.5 px-2 text-right">{fmtInt(r.samples)}</td>
                        <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(r.rmse, 6)}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(r.mae, 6)}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(r.r2, 6)}</td>
                        <td className="py-1.5 px-2 text-right">{r.mean_angular_regret_pu !== null ? fmtNum(r.mean_angular_regret_pu, 6) : "—"}</td>
                        <td className="py-1.5 pl-2 text-right">{fmtPct(r.marginal_interval_coverage, 1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "models" && (
        <Card>
          <CardHeader>
            <CardTitle>Trusted Artifact Model Registry (Metadata Only)</CardTitle>
            <CardDescription>
              Read directly from repository JSON metadata. Binary sidecars and serialized coefficients are never exposed over HTTP.
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {modelsQuery.isLoading ? (
              <LoadingPanel />
            ) : (
              <table className="w-full text-xs tabular-nums">
                <thead className="border-b text-left text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-2">Model ID</th>
                    <th className="py-2 px-2">Dataset</th>
                    <th className="py-2 px-2">Algorithm</th>
                    <th className="py-2 px-2">Format</th>
                    <th className="py-2 px-2">Target / Units</th>
                    <th className="py-2 px-2 text-right">Train Rows</th>
                    <th className="py-2 pl-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {models.map((m) => (
                    <tr key={m.id}>
                      <td className="py-1.5 pr-2 font-mono font-medium">{m.id}</td>
                      <td className="py-1.5 px-2">{m.dataset}</td>
                      <td className="py-1.5 px-2 font-mono">{m.candidate}</td>
                      <td className="py-1.5 px-2">{m.format}</td>
                      <td className="py-1.5 px-2">{m.target} ({m.units})</td>
                      <td className="py-1.5 px-2 text-right">{m.train_rows !== null ? fmtInt(m.train_rows) : "—"}</td>
                      <td className="py-1.5 pl-2">
                        <Badge variant={m.available ? "prediction" : "destructive"}>
                          {m.available ? "Available" : "Missing"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
