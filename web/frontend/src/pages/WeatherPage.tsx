import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Play, Table as TableIcon } from "lucide-react";
import { api } from "@/services/api";
import type { IntervalMetric, PredictIrradianceResponse } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { EmptyPanel, ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { fmtNum, fmtPct, fmtUtcShort } from "@/utils/format";

const FOLSOM_FIELDS = ["ghi_wm2", "dni_wm2", "dhi_wm2"];
const OPEN_METEO_FIELDS = [
  "ghi_wm2",
  "dni_wm2",
  "dhi_wm2",
  "ambient_temp_c",
  "humidity_pct",
  "cloud_cover_pct",
  "wind_speed_ms",
  "pressure_hpa",
  "precipitation_mm",
];

export default function WeatherPage() {
  const [tab, setTab] = useState<"history" | "forecast">("history");

  // History state (sites strictly separated)
  const [dataset, setDataset] = useState<"folsom" | "open_meteo">("folsom");
  const [bucket, setBucket] = useState<string>("15min");
  const [start, setStart] = useState<string>("2016-09-14T00:00:00Z");
  const [end, setEnd] = useState<string>("2016-09-15T00:00:00Z");
  const [selectedFields, setSelectedFields] = useState<string[]>(["ghi_wm2", "dni_wm2", "dhi_wm2"]);
  const [showTable, setShowTable] = useState(false);

  // Forecast tab state
  const [fcTarget, setFcTarget] = useState<"ghi_wm2" | "dni_wm2" | "dhi_wm2">("ghi_wm2");
  const [fcHorizon, setFcHorizon] = useState<5 | 10 | 15>(5);
  const [fcStart, setFcStart] = useState<string>("2016-09-14T13:00:00Z");
  const [fcEnd, setFcEnd] = useState<string>("2016-09-15T02:00:00Z");
  const [fcDaylight, setFcDaylight] = useState<"all" | "true" | "false">("true");
  const [fcRamp, setFcRamp] = useState<"all" | "true">("all");
  const [issueUtc, setIssueUtc] = useState<string>("2016-09-14T19:00:00Z");
  const [liveResult, setLiveResult] = useState<PredictIrradianceResponse | null>(null);

  const switchDataset = (next: "folsom" | "open_meteo") => {
    setDataset(next);
    if (next === "folsom") {
      setStart("2016-09-14T00:00:00Z");
      setEnd("2016-09-15T00:00:00Z");
      setBucket("15min");
      setSelectedFields(["ghi_wm2", "dni_wm2", "dhi_wm2"]);
    } else {
      setStart("2026-01-07T00:00:00Z");
      setEnd("2026-01-14T00:00:00Z");
      setBucket("1h");
      setSelectedFields(["ghi_wm2", "ambient_temp_c", "humidity_pct", "wind_speed_ms"]);
    }
  };

  const toggleField = (field: string) => {
    setSelectedFields((prev) =>
      prev.includes(field) ? (prev.length > 1 ? prev.filter((f) => f !== field) : prev) : [...prev, field],
    );
  };

  const weatherQuery = useQuery({
    queryKey: ["weather", dataset, start, end, bucket, selectedFields.join(",")],
    queryFn: ({ signal }) =>
      api.weatherHistory(
        {
          dataset,
          start,
          end,
          bucket,
          fields: selectedFields.join(","),
        },
        signal,
      ),
    enabled: tab === "history",
    staleTime: 5 * 60_000,
  });

  const fcResultsQuery = useQuery({
    queryKey: ["forecast-results", fcTarget, fcHorizon, fcStart, fcEnd, fcDaylight, fcRamp],
    queryFn: ({ signal }) =>
      api.forecastResults(
        {
          target: fcTarget,
          horizon_minutes: fcHorizon,
          start: fcStart,
          end: fcEnd,
          daylight: fcDaylight === "all" ? undefined : fcDaylight === "true",
          ghi_ramp_100: fcRamp === "all" ? undefined : true,
          limit: 500,
        },
        signal,
      ),
    enabled: tab === "forecast",
    staleTime: 5 * 60_000,
  });

  const intervalQuery = useQuery({
    queryKey: ["metrics", "forecast_intervals", fcTarget],
    queryFn: ({ signal }) => api.metrics<IntervalMetric>({ family: "forecast_intervals", target: fcTarget }, signal),
    enabled: tab === "forecast",
    staleTime: 10 * 60_000,
  });

  const liveForecastMutation = useMutation({
    mutationFn: async (issueIso: string) => {
      const endMs = Date.parse(issueIso);
      if (!Number.isFinite(endMs)) {
        throw new Error("Enter a valid UTC ISO-8601 timestamp ending in Z (e.g. 2016-09-14T19:00:00Z).");
      }
      const startIso = new Date(endMs - 15 * 60_000).toISOString();
      const endExclusive = new Date(endMs + 60_000).toISOString();
      const recs = await api.datasetRecords("folsom", {
        start: startIso,
        end: endExclusive,
        limit: 20,
      });
      const rows = recs.data.rows.map((r) => ({
        timestamp_utc: String(r.timestamp_utc),
        ghi_wm2: Number(r.ghi_wm2),
        dni_wm2: Number(r.dni_wm2),
        dhi_wm2: Number(r.dhi_wm2),
      }));
      return api.predictIrradiance({
        issued_at: issueIso,
        horizons_minutes: [5, 10, 15],
        history: rows,
      });
    },
    onSuccess: (res) => setLiveResult(res.data),
  });

  const availableFields = dataset === "folsom" ? FOLSOM_FIELDS : OPEN_METEO_FIELDS;
  const series = weatherQuery.data?.data.series ?? [];
  const irrSeries = series.filter((s) => ["ghi_wm2", "dni_wm2", "dhi_wm2"].includes(s.field));
  const auxSeries = series.filter((s) => !["ghi_wm2", "dni_wm2", "dhi_wm2"].includes(s.field));

  const fcRows = fcResultsQuery.data?.data.rows ?? [];
  const intervalRows = intervalQuery.data?.data.rows ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Weather History & Irradiance Forecasts"
        subtitle="Inspect separate measured Folsom observations and modeled Open-Meteo weather history, benchmark saved nowcasts against valid UTC, or trigger a live 5/10/15-minute ML forecast."
      >
        <div className="flex rounded-md border bg-card p-1">
          <Button
            size="sm"
            variant={tab === "history" ? "default" : "ghost"}
            className="h-7 px-3 text-xs"
            onClick={() => setTab("history")}
          >
            Weather History
          </Button>
          <Button
            size="sm"
            variant={tab === "forecast" ? "default" : "ghost"}
            className="h-7 px-3 text-xs"
            onClick={() => setTab("forecast")}
          >
            Forecast Comparison & Intervals
          </Button>
        </div>
      </PageHeader>

      {tab === "history" ? (
        <div className="space-y-5">
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Site & Time Window Controls</CardTitle>
                  <CardDescription>
                    Sites are kept strictly separate — never merged onto a shared trace.
                  </CardDescription>
                </div>
                <OriginBadge origin={dataset === "folsom" ? "measured" : "modeled_history"} />
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-muted-foreground">Dataset / Site</span>
                  <Select value={dataset} onChange={(e) => switchDataset(e.target.value as "folsom" | "open_meteo")} className="w-full">
                    <option value="folsom">Folsom (measured, 1-min)</option>
                    <option value="open_meteo">Open-Meteo Grid (modeled, 1-h)</option>
                  </Select>
                </label>
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-muted-foreground">Start (UTC ISO-8601)</span>
                  <Input value={start} onChange={(e) => setStart(e.target.value)} className="w-full font-mono text-xs" />
                </label>
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-muted-foreground">End (UTC ISO-8601)</span>
                  <Input value={end} onChange={(e) => setEnd(e.target.value)} className="w-full font-mono text-xs" />
                </label>
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-muted-foreground">Resolution Bucket</span>
                  <Select value={bucket} onChange={(e) => setBucket(e.target.value)} className="w-full">
                    <option value="native">Native (gap-preserving)</option>
                    {dataset === "folsom" && <option value="15min">15-minute aggregate</option>}
                    <option value="1h">1-hour aggregate</option>
                    <option value="1d">1-day aggregate</option>
                  </Select>
                </label>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-muted-foreground mr-1">Series:</span>
                {availableFields.map((f) => {
                  const active = selectedFields.includes(f);
                  return (
                    <button
                      key={f}
                      type="button"
                      onClick={() => toggleField(f)}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-mono transition-colors ${
                        active
                          ? "border-primary bg-accent text-accent-foreground font-semibold"
                          : "border-border bg-card text-muted-foreground hover:bg-muted"
                      }`}
                    >
                      {f}
                    </button>
                  );
                })}
                <Button variant="outline" size="sm" className="ml-auto h-7 text-xs" onClick={() => setShowTable((v) => !v)}>
                  <TableIcon className="h-3.5 w-3.5" /> {showTable ? "Hide" : "Show"} Table
                </Button>
              </div>
            </CardContent>
          </Card>

          <WarningsBanner warnings={weatherQuery.data?.meta.warnings} />

          {weatherQuery.isLoading ? (
            <LoadingPanel label="Loading weather time series…" />
          ) : weatherQuery.isError ? (
            <ErrorPanel
              message={weatherQuery.error instanceof Error ? weatherQuery.error.message : "Failed to fetch weather history"}
              onRetry={() => weatherQuery.refetch()}
            />
          ) : series.every((s) => s.points.length === 0) ? (
            <EmptyPanel
              title="No matching observations"
              detail="No weather rows exist in this UTC interval. Try selecting a range within Folsom (2014–2016) or Open-Meteo (2017–2026)."
            />
          ) : (
            <div className="space-y-5">
              {irrSeries.length > 0 && (
                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle>Solar Irradiance ({dataset === "folsom" ? "Folsom Measured" : "Open-Meteo Modeled"})</CardTitle>
                        <CardDescription>
                          Units: W/m² · Axis: UTC · Aggregation: {weatherQuery.data?.meta.aggregation ?? bucket}
                        </CardDescription>
                      </div>
                      <OriginBadge origin={dataset === "folsom" ? "measured" : "modeled_history"} />
                    </div>
                  </CardHeader>
                  <CardContent>
                    <PlotlyChart
                      ariaLabel="Irradiance time series chart in W/m² against UTC"
                      height={340}
                      data={irrSeries.map((s) => {
                        const color = s.field === "ghi_wm2" ? "#d97706" : s.field === "dni_wm2" ? "#0284c7" : "#0d9488";
                        const dash = s.field === "ghi_wm2" ? "solid" : s.field === "dni_wm2" ? "dash" : "dot";
                        return {
                          type: "scatter",
                          mode: "lines",
                          name: `${s.field} (${s.unit})`,
                          x: s.points.map((p) => p.timestamp_utc),
                          y: s.points.map((p) => p.value),
                          line: { color, width: 2, dash },
                          connectgaps: false,
                        };
                      })}
                      layout={{
                        xaxis: { title: { text: "Timestamp (UTC)" } },
                        yaxis: { title: { text: "Irradiance (W/m²)" }, rangemode: "tozero" },
                      }}
                    />
                  </CardContent>
                </Card>
              )}

              {auxSeries.length > 0 && (
                <div className="grid gap-4 lg:grid-cols-2">
                  {auxSeries.map((s) => (
                    <Card key={s.field}>
                      <CardHeader className="pb-2">
                        <div className="flex items-center justify-between">
                          <CardTitle className="text-sm font-mono">{s.field}</CardTitle>
                          <Badge variant="modeled">{s.unit}</Badge>
                        </div>
                        <CardDescription>Open-Meteo modeled history · {bucket}</CardDescription>
                      </CardHeader>
                      <CardContent>
                        <PlotlyChart
                          ariaLabel={`${s.field} time series in ${s.unit}`}
                          height={240}
                          data={[
                            {
                              type: s.field === "precipitation_mm" ? "bar" : "scatter",
                              mode: "lines",
                              name: `${s.field} (${s.unit})`,
                              x: s.points.map((p) => p.timestamp_utc),
                              y: s.points.map((p) => p.value),
                              line: { color: "#6366f1", width: 2 },
                              marker: { color: "#0284c7" },
                            },
                          ]}
                          layout={{
                            xaxis: { title: { text: "UTC" } },
                            yaxis: { title: { text: s.unit } },
                            margin: { t: 24, r: 16, b: 44, l: 54 },
                          }}
                        />
                      </CardContent>
                    </Card>
                  ))}
                </div>
              )}

              {showTable && (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">Sampled Values (first 50 buckets)</CardTitle>
                  </CardHeader>
                  <CardContent className="overflow-x-auto">
                    <table className="w-full text-xs tabular-nums">
                      <thead className="border-b text-left text-muted-foreground">
                        <tr>
                          <th className="py-2 pr-3 font-medium">Timestamp (UTC)</th>
                          {series.map((s) => (
                            <th key={s.field} className="py-2 px-2 font-medium font-mono">
                              {s.field} ({s.unit})
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {(series[0]?.points.slice(0, 50) ?? []).map((pt, idx) => (
                          <tr key={pt.timestamp_utc}>
                            <td className="py-1.5 pr-3 font-mono whitespace-nowrap">{fmtUtcShort(pt.timestamp_utc)}</td>
                            {series.map((s) => (
                              <td key={s.field} className="py-1.5 px-2">
                                {fmtNum(s.points[idx]?.value, 2)}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </CardContent>
                </Card>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-5">
          {/* Forecast controls */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Historical Forecast Evaluation Filters</CardTitle>
                  <CardDescription>
                    Plotted against validity UTC (`valid_utc`) for alignment with actual measurements. Historical rows have no per-point intervals.
                  </CardDescription>
                </div>
                <OriginBadge origin="prediction" />
              </div>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
              <label className="space-y-1 text-xs">
                <span className="font-medium text-muted-foreground">Target Component</span>
                <Select value={fcTarget} onChange={(e) => setFcTarget(e.target.value as "ghi_wm2" | "dni_wm2" | "dhi_wm2")} className="w-full">
                  <option value="ghi_wm2">GHI (W/m²)</option>
                  <option value="dni_wm2">DNI (W/m²)</option>
                  <option value="dhi_wm2">DHI (W/m²)</option>
                </Select>
              </label>
              <label className="space-y-1 text-xs">
                <span className="font-medium text-muted-foreground">Horizon</span>
                <Select value={String(fcHorizon)} onChange={(e) => setFcHorizon(Number(e.target.value) as 5 | 10 | 15)} className="w-full">
                  <option value="5">5 minutes</option>
                  <option value="10">10 minutes</option>
                  <option value="15">15 minutes</option>
                </Select>
              </label>
              <label className="space-y-1 text-xs">
                <span className="font-medium text-muted-foreground">Valid Start (UTC)</span>
                <Input value={fcStart} onChange={(e) => setFcStart(e.target.value)} className="w-full font-mono text-xs" />
              </label>
              <label className="space-y-1 text-xs">
                <span className="font-medium text-muted-foreground">Valid End (UTC)</span>
                <Input value={fcEnd} onChange={(e) => setFcEnd(e.target.value)} className="w-full font-mono text-xs" />
              </label>
              <label className="space-y-1 text-xs">
                <span className="font-medium text-muted-foreground">Daylight</span>
                <Select value={fcDaylight} onChange={(e) => setFcDaylight(e.target.value as "all" | "true" | "false")} className="w-full">
                  <option value="true">Daylight only</option>
                  <option value="all">All hours</option>
                  <option value="false">Night only</option>
                </Select>
              </label>
              <label className="space-y-1 text-xs">
                <span className="font-medium text-muted-foreground">Ramp Filter</span>
                <Select value={fcRamp} onChange={(e) => setFcRamp(e.target.value as "all" | "true")} className="w-full">
                  <option value="all">All events</option>
                  <option value="true">|ΔGHI| ≥ 100 W/m²</option>
                </Select>
              </label>
            </CardContent>
          </Card>

          {/* Forecast comparison chart */}
          <Card>
            <CardHeader>
              <CardTitle>
                {fcTarget.toUpperCase()} {fcHorizon}-min Forecast vs Actual (Valid UTC)
              </CardTitle>
              <CardDescription>
                Showing {fcRows.length} rows (capped at 500 per view) · Units: W/m² · Dashed lines distinguish baselines.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {fcResultsQuery.isLoading ? (
                <LoadingPanel label="Loading forecast comparisons…" />
              ) : fcResultsQuery.isError ? (
                <ErrorPanel
                  message={fcResultsQuery.error instanceof Error ? fcResultsQuery.error.message : "Failed to load forecasts"}
                  onRetry={() => fcResultsQuery.refetch()}
                />
              ) : fcRows.length === 0 ? (
                <EmptyPanel title="No forecast records" detail="Adjust validity UTC bounds or daylight/ramp filters." />
              ) : (
                <PlotlyChart
                  ariaLabel="Actual versus ML, persistence, and smart persistence irradiance forecasts"
                  height={340}
                  data={[
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Actual (measured)",
                      x: fcRows.map((r) => r.valid_utc),
                      y: fcRows.map((r) => r.actual),
                      line: { color: "#0f172a", width: 2.2 },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "ML Nowcast",
                      x: fcRows.map((r) => r.valid_utc),
                      y: fcRows.map((r) => r.ml),
                      line: { color: "#d97706", width: 2 },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Persistence",
                      x: fcRows.map((r) => r.valid_utc),
                      y: fcRows.map((r) => r.persistence),
                      line: { color: "#0284c7", width: 1.5, dash: "dash" },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Smart Persistence",
                      x: fcRows.map((r) => r.valid_utc),
                      y: fcRows.map((r) => r.smart_persistence),
                      line: { color: "#0d9488", width: 1.5, dash: "dot" },
                    },
                  ]}
                  layout={{
                    xaxis: { title: { text: "Valid Timestamp (UTC)" } },
                    yaxis: { title: { text: `${fcTarget} (W/m²)` }, rangemode: "tozero" },
                  }}
                />
              )}
            </CardContent>
          </Card>

          {/* Live Inference + Empirical Coverage */}
          <div className="grid gap-5 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Run On-Demand Forecast (With Intervals)</CardTitle>
                  <OriginBadge origin="prediction" />
                </div>
                <CardDescription>
                  Fetches exact 16 consecutive raw Folsom 1-minute readings ending at issue UTC and invokes `POST /api/predict/irradiance`.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  <Input
                    value={issueUtc}
                    onChange={(e) => setIssueUtc(e.target.value)}
                    placeholder="2016-09-14T19:00:00Z"
                    className="flex-1 min-w-[210px] font-mono text-xs"
                    aria-label="Issue timestamp in UTC"
                  />
                  <Button
                    onClick={() => liveForecastMutation.mutate(issueUtc)}
                    disabled={liveForecastMutation.isPending}
                    size="sm"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {liveForecastMutation.isPending ? "Running…" : "Run Nowcast"}
                  </Button>
                </div>

                {liveForecastMutation.isError && (
                  <ErrorPanel
                    message={liveForecastMutation.error instanceof Error ? liveForecastMutation.error.message : "Forecast failed"}
                  />
                )}

                {liveResult ? (
                  <div className="space-y-3">
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs tabular-nums">
                        <thead className="border-b text-left text-muted-foreground">
                          <tr>
                            <th className="py-1.5 pr-2">Horizon</th>
                            <th className="py-1.5 px-2">Valid UTC</th>
                            <th className="py-1.5 px-2">GHI (W/m²)</th>
                            <th className="py-1.5 px-2">90% Interval</th>
                            <th className="py-1.5 px-2">DNI</th>
                            <th className="py-1.5 pl-2">DHI</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y">
                          {liveResult.points.map((pt) => (
                            <tr key={pt.horizon_minutes}>
                              <td className="py-1.5 pr-2 font-semibold">+{pt.horizon_minutes} min</td>
                              <td className="py-1.5 px-2 font-mono">{fmtUtcShort(pt.valid_utc)}</td>
                              <td className="py-1.5 px-2 font-semibold">{fmtNum(pt.ghi_wm2, 2)}</td>
                              <td className="py-1.5 px-2 text-muted-foreground">
                                [{fmtNum(pt.bounds.ghi_wm2?.lower, 1)}, {fmtNum(pt.bounds.ghi_wm2?.upper, 1)}]
                              </td>
                              <td className="py-1.5 px-2">{fmtNum(pt.dni_wm2, 2)}</td>
                              <td className="py-1.5 pl-2">{fmtNum(pt.dhi_wm2, 2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      Models invoked:{" "}
                      {liveResult.models.map((m) => `${m.id} (${m.candidate})`).slice(0, 3).join(", ")}…
                    </p>
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Try <code className="font-mono">2016-09-14T19:00:00Z</code> (daylight) or{" "}
                    <code className="font-mono">2016-09-14T06:00:00Z</code> (night zero masking).
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Empirical 90% Interval Coverage ({fcTarget.toUpperCase()})</CardTitle>
                <CardDescription>
                  Observed test coverage by current GHI regime (`low` &lt;20, `medium` 20–400, `high` ≥400 W/m²) vs 90% nominal target.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {intervalQuery.isLoading ? (
                  <LoadingPanel label="Loading interval calibration…" />
                ) : (
                  <PlotlyChart
                    ariaLabel="Empirical coverage by horizon and irradiance regime compared to 90 percent nominal target"
                    height={265}
                    data={[5, 10, 15].map((h, i) => {
                      const sub = intervalRows.filter((r) => r.horizon_minutes === h);
                      return {
                        type: "bar",
                        name: `${h} min`,
                        x: sub.map((r) => r.regime),
                        y: sub.map((r) => r.coverage * 100),
                        marker: { color: ["#d97706", "#0284c7", "#0d9488"][i] },
                        text: sub.map((r) => fmtPct(r.coverage, 1)),
                        textposition: "auto",
                      };
                    })}
                    layout={{
                      barmode: "group",
                      yaxis: { title: { text: "Coverage (%)" }, range: [0, 108] },
                      xaxis: { title: { text: "Current GHI Regime" } },
                      shapes: [
                        {
                          type: "line",
                          x0: -0.5,
                          x1: 2.5,
                          y0: 90,
                          y1: 90,
                          line: { color: "#be123c", width: 2, dash: "dash" },
                        },
                      ],
                    }}
                  />
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
