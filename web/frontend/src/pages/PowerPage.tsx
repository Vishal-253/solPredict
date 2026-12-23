import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Play, Search } from "lucide-react";
import { api } from "@/services/api";
import type { ImportanceRow, SurrogatePowerResponse } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { EmptyPanel, ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { fmtNum, fmtUtcShort } from "@/utils/format";

const MEASURED_MODELS = [
  "orientation_angle_and_tilt",
  "orientation_angle",
  "orientation_weather",
  "kaggle_1_module",
  "kaggle_1_ambient",
  "kaggle_2_module",
  "kaggle_2_ambient",
];

const DEFAULT_MEASURED_FEATURES: Record<string, Record<string, string>> = {
  orientation_angle_and_tilt: { radiation_wm2: "600", ambient_temp_c: "22", cos_aoi: "0.85", surface_tilt_deg: "30" },
  orientation_angle: { radiation_wm2: "600", ambient_temp_c: "22", cos_aoi: "0.85" },
  orientation_weather: { radiation_wm2: "600", ambient_temp_c: "22" },
  kaggle_1_module: { irradiation_native: "0.65", ambient_temp_c: "29", panel_temp_c: "48" },
  kaggle_1_ambient: { irradiation_native: "0.65", ambient_temp_c: "29" },
  kaggle_2_module: { irradiation_native: "0.65", ambient_temp_c: "29", panel_temp_c: "48" },
  kaggle_2_ambient: { irradiation_native: "0.65", ambient_temp_c: "29" },
};

export default function PowerPage() {
  const [tab, setTab] = useState<"surrogate" | "measured" | "whatif">("surrogate");

  // Surrogate sweep lookup
  const [sweepTs, setSweepTs] = useState("2026-01-07T06:00:00Z");
  const [submittedSweepTs, setSubmittedSweepTs] = useState("2026-01-07T06:00:00Z");

  // Measured evaluation
  const [measuredModel, setMeasuredModel] = useState("orientation_angle_and_tilt");

  // What-if measured
  const [infMode, setInfMode] = useState<"surrogate" | "measured">("surrogate");
  const [infMeasuredModel, setInfMeasuredModel] = useState("orientation_angle_and_tilt");
  const [infFeatures, setInfFeatures] = useState<Record<string, string>>(
    DEFAULT_MEASURED_FEATURES.orientation_angle_and_tilt,
  );
  const [measuredPred, setMeasuredPred] = useState<number | null>(null);

  // What-if surrogate
  const [siteId, setSiteId] = useState<"folsom_sim" | "open_meteo_grid">("folsom_sim");
  const [scnTs, setScnTs] = useState("2016-09-14T19:00:00Z");
  const [scnGhi, setScnGhi] = useState("700");
  const [scnDni, setScnDni] = useState("750");
  const [scnDhi, setScnDhi] = useState("100");
  const [scnTemp, setScnTemp] = useState("20");
  const [scnWind, setScnWind] = useState("1");
  const [scnAngle, setScnAngle] = useState("0");
  const [scnResult, setScnResult] = useState<SurrogatePowerResponse | null>(null);

  const sweepQuery = useQuery({
    queryKey: ["power-sweep", submittedSweepTs],
    queryFn: ({ signal }) => api.powerSweep(submittedSweepTs, signal),
    enabled: tab === "surrogate",
    staleTime: 10 * 60_000,
  });

  const surrogateTestQuery = useQuery({
    queryKey: ["power-results", "power_open_meteo"],
    queryFn: ({ signal }) =>
      api.powerResults<{ timestamp_utc: string; tracker_angle_deg: number; power_pu: number; predicted_pu: number }>(
        { model_id: "power_open_meteo", limit: 500 },
        signal,
      ),
    enabled: tab === "surrogate",
    staleTime: 10 * 60_000,
  });

  const importanceQuery = useQuery({
    queryKey: ["metrics", "power_importance"],
    queryFn: ({ signal }) => api.metrics<ImportanceRow>({ family: "power_importance" }, signal),
    enabled: tab === "surrogate",
    staleTime: 10 * 60_000,
  });

  const measuredResultsQuery = useQuery({
    queryKey: ["power-results", measuredModel],
    queryFn: ({ signal }) =>
      api.powerResults<{ time: string | number; actual: number; predicted: number }>(
        { model_id: measuredModel, limit: 500 },
        signal,
      ),
    enabled: tab === "measured",
    staleTime: 10 * 60_000,
  });

  const measuredMutation = useMutation({
    mutationFn: () => {
      const features: Record<string, number> = {};
      for (const [k, v] of Object.entries(infFeatures)) {
        const n = Number(v);
        if (!Number.isFinite(n)) throw new Error(`Invalid numeric value for ${k}`);
        features[k] = n;
      }
      return api.predictPowerMeasured({ mode: "measured", model_id: infMeasuredModel, features });
    },
    onSuccess: (res) => setMeasuredPred(res.data.value),
  });

  const surrogateMutation = useMutation({
    mutationFn: () =>
      api.predictPowerSurrogate({
        mode: "surrogate",
        site_id: siteId,
        timestamp_utc: scnTs,
        irradiance: { ghi_wm2: Number(scnGhi), dni_wm2: Number(scnDni), dhi_wm2: Number(scnDhi) },
        ambient_temp_c: Number(scnTemp),
        wind_speed_ms: Number(scnWind),
        current_deg: Number(scnAngle),
      }),
    onSuccess: (res) => setScnResult(res.data),
  });

  const sweepPts = sweepQuery.data?.data.points ?? [];
  const testPts = surrogateTestQuery.data?.data.page.rows ?? [];
  const measuredPts = useMemo(
    () => measuredResultsQuery.data?.data.page.rows ?? [],
    [measuredResultsQuery.data],
  );
  const maxMeasuredVal = useMemo(
    () => Math.max(1, ...measuredPts.flatMap((r) => [r.actual, r.predicted])),
    [measuredPts],
  );

  const importanceRows = useMemo(
    () =>
      [...(importanceQuery.data?.data.rows ?? [])].sort(
        (a, b) => a.gain_or_impurity_importance - b.gain_or_impurity_importance,
      ),
    [importanceQuery.data],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Power Modeling & Angle Sweeps"
        subtitle="Explore physics-derived PVWatts angle sweeps, surrogate predictions, separate measured plant/orientation outputs in native units, and hypothetical scenario inference."
      >
        <div className="flex rounded-md border bg-card p-1">
          <Button size="sm" variant={tab === "surrogate" ? "default" : "ghost"} className="h-7 px-3 text-xs" onClick={() => setTab("surrogate")}>
            Surrogate & Sweeps
          </Button>
          <Button size="sm" variant={tab === "measured" ? "default" : "ghost"} className="h-7 px-3 text-xs" onClick={() => setTab("measured")}>
            Measured Models
          </Button>
          <Button size="sm" variant={tab === "whatif" ? "default" : "ghost"} className="h-7 px-3 text-xs" onClick={() => setTab("whatif")}>
            What-If Inference
          </Button>
        </div>
      </PageHeader>

      {tab === "surrogate" && (
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Saved Open-Meteo Angle Sweep Lookup</CardTitle>
                  <CardDescription>
                    Exact UTC interval end timestamp (e.g. <code className="font-mono">2026-01-07T06:00:00Z</code>) · Solar geometry uses preceding-hour midpoint.
                  </CardDescription>
                </div>
                <OriginBadge origin="simulation" />
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Input
                  value={sweepTs}
                  onChange={(e) => setSweepTs(e.target.value)}
                  className="max-w-xs font-mono text-xs"
                  aria-label="Sweep timestamp UTC"
                />
                <Button size="sm" onClick={() => setSubmittedSweepTs(sweepTs)}>
                  <Search className="h-3.5 w-3.5" /> Lookup Sweep
                </Button>
                {sweepQuery.data?.data.timestamp_geometry_utc && (
                  <Badge variant="muted">
                    Geometry midpoint: {fmtUtcShort(sweepQuery.data.data.timestamp_geometry_utc)}
                  </Badge>
                )}
              </div>

              <WarningsBanner warnings={sweepQuery.data?.meta.warnings} />

              {sweepQuery.isLoading ? (
                <LoadingPanel label="Querying 2.1M-row sweep index…" />
              ) : sweepQuery.isError ? (
                <ErrorPanel message={sweepQuery.error instanceof Error ? sweepQuery.error.message : "Sweep lookup failed"} />
              ) : sweepPts.length === 0 ? (
                <EmptyPanel title="No saved sweep at timestamp" detail="Provide an exact hourly UTC interval end from Open-Meteo (2017–2026)." />
              ) : (
                <div className="grid gap-4 lg:grid-cols-2">
                  <PlotlyChart
                    ariaLabel="PVWatts DC physics power in W versus tracker rotation angle in degrees"
                    height={300}
                    data={[
                      {
                        type: "scatter",
                        mode: "lines+markers",
                        name: "PVWatts Physics Power (W)",
                        x: sweepPts.map((p) => p.tracker_angle_deg),
                        y: sweepPts.map((p) => p.power_w),
                        line: { color: "#d97706", width: 2.2 },
                        marker: { size: 6 },
                      },
                    ]}
                    layout={{
                      xaxis: { title: { text: "Tracker Angle (deg; − East / + West)" } },
                      yaxis: { title: { text: "Physics Power (W, 100 W panel)" }, rangemode: "tozero" },
                    }}
                  />
                  <PlotlyChart
                    ariaLabel="Plane of array irradiance in W/m² versus tracker rotation angle"
                    height={300}
                    data={[
                      {
                        type: "scatter",
                        mode: "lines+markers",
                        name: "POA Irradiance (W/m²)",
                        x: sweepPts.map((p) => p.tracker_angle_deg),
                        y: sweepPts.map((p) => p.poa_wm2),
                        line: { color: "#0284c7", width: 2, dash: "dash" },
                        marker: { size: 6, symbol: "diamond" },
                      },
                    ]}
                    layout={{
                      xaxis: { title: { text: "Tracker Angle (deg)" } },
                      yaxis: { title: { text: "POA Irradiance (W/m²)" }, rangemode: "tozero" },
                    }}
                  />
                </div>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Surrogate Test Parity (First 500 Held-Out Rows)</CardTitle>
                  <OriginBadge origin="simulation" />
                </div>
                <CardDescription>
                  Random Forest predictions vs PVWatts labels (p.u.). Measures simulator approximation, not field accuracy.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {surrogateTestQuery.isLoading ? (
                  <LoadingPanel label="Loading surrogate test predictions…" />
                ) : (
                  <PlotlyChart
                    ariaLabel="Predicted versus physics per-unit power scatter with identity line"
                    height={300}
                    data={[
                      {
                        type: "scattergl",
                        mode: "markers",
                        name: "Test Samples",
                        x: testPts.map((p) => p.power_pu),
                        y: testPts.map((p) => p.predicted_pu),
                        marker: { size: 5, color: "#0d9488", opacity: 0.7 },
                      },
                      {
                        type: "scatter",
                        mode: "lines",
                        name: "Identity (y = x)",
                        x: [0, 1],
                        y: [0, 1],
                        line: { color: "#64748b", width: 1.5, dash: "dash" },
                      },
                    ]}
                    layout={{
                      xaxis: { title: { text: "Physics Label (p.u.)" }, range: [-0.02, 1.05] },
                      yaxis: { title: { text: "RF Predicted (p.u.)" }, range: [-0.02, 1.05] },
                    }}
                  />
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Tree Feature Importance (Descriptive Only)</CardTitle>
                <CardDescription>
                  Impurity-based share for `power_open_meteo` — not a causal attribution. POA dominates because PVWatts uses it directly.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <PlotlyChart
                  ariaLabel="Horizontal bar chart of Random Forest impurity feature importance"
                  height={300}
                  data={[
                    {
                      type: "bar",
                      orientation: "h",
                      x: importanceRows.map((r) => r.gain_or_impurity_importance),
                      y: importanceRows.map((r) => r.feature),
                      marker: { color: "#d97706" },
                    },
                  ]}
                  layout={{
                    xaxis: { title: { text: "Impurity Importance (fraction)" } },
                    margin: { t: 20, r: 20, b: 48, l: 120 },
                  }}
                />
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {tab === "measured" && (
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Measured Plant & Orientation Models (Native Units)</CardTitle>
                  <CardDescription>
                    Observed vs predicted and residual histogram (`predicted − actual`). Never join predictions to weather rows by shared timestamp alone.
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <OriginBadge origin="measured" />
                  <Select value={measuredModel} onChange={(e) => setMeasuredModel(e.target.value)} className="w-60">
                    {MEASURED_MODELS.map((id) => (
                      <option key={id} value={id}>{id}</option>
                    ))}
                  </Select>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <WarningsBanner warnings={measuredResultsQuery.data?.meta.warnings} />
              {measuredResultsQuery.isLoading ? (
                <LoadingPanel label="Loading measured model outputs…" />
              ) : measuredResultsQuery.isError ? (
                <ErrorPanel message={measuredResultsQuery.error instanceof Error ? measuredResultsQuery.error.message : "Failed to load predictions"} />
              ) : (
                <div className="grid gap-4 lg:grid-cols-2">
                  <PlotlyChart
                    ariaLabel="Observed versus predicted scatter plot in native units"
                    height={320}
                    data={[
                      {
                        type: "scattergl",
                        mode: "markers",
                        name: "Held-out Rows (first 500)",
                        x: measuredPts.map((r) => r.actual),
                        y: measuredPts.map((r) => r.predicted),
                        marker: { size: 5, color: "#0284c7", opacity: 0.65 },
                      },
                      {
                        type: "scatter",
                        mode: "lines",
                        name: "Identity (y = x)",
                        x: [0, maxMeasuredVal],
                        y: [0, maxMeasuredVal],
                        line: { color: "#64748b", width: 1.5, dash: "dash" },
                      },
                    ]}
                    layout={{
                      xaxis: { title: { text: "Actual (native units)" } },
                      yaxis: { title: { text: "Predicted (native units)" } },
                    }}
                  />
                  <PlotlyChart
                    ariaLabel="Residual histogram of predicted minus actual in native units"
                    height={320}
                    data={[
                      {
                        type: "histogram",
                        name: "Residual (pred − actual)",
                        x: measuredPts.map((r) => r.predicted - r.actual),
                        marker: { color: "#d97706", opacity: 0.85 },
                      },
                    ]}
                    layout={{
                      xaxis: { title: { text: "Residual: predicted − actual (native units)" } },
                      yaxis: { title: { text: "Count" } },
                    }}
                  />
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "whatif" && (
        <div className="space-y-5">
          <div className="flex gap-2">
            <Button size="sm" variant={infMode === "surrogate" ? "default" : "outline"} onClick={() => setInfMode("surrogate")}>
              Hypothetical Surrogate Scenario
            </Button>
            <Button size="sm" variant={infMode === "measured" ? "default" : "outline"} onClick={() => setInfMode("measured")}>
              Measured Native Prediction
            </Button>
          </div>

          {infMode === "surrogate" ? (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Instantaneous Surrogate Scenario (Hypothetical Weather)</CardTitle>
                  <OriginBadge origin="simulation" />
                </div>
                <CardDescription>
                  Calls `POST /api/predict/power` with `interval_minutes = 0`. Calibrated tracking decisions are intentionally disabled for manual weather overrides.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-muted-foreground">Site</span>
                    <Select value={siteId} onChange={(e) => setSiteId(e.target.value as "folsom_sim" | "open_meteo_grid")} className="w-full">
                      <option value="folsom_sim">folsom_sim (38.63°N, 121.14°W)</option>
                      <option value="open_meteo_grid">open_meteo_grid (27.38°N, 88.39°E)</option>
                    </Select>
                  </label>
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-muted-foreground">Timestamp (UTC)</span>
                    <Input value={scnTs} onChange={(e) => setScnTs(e.target.value)} className="w-full font-mono text-xs" />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-muted-foreground">GHI / DNI / DHI (W/m²)</span>
                    <div className="grid grid-cols-3 gap-1">
                      <Input value={scnGhi} onChange={(e) => setScnGhi(e.target.value)} aria-label="GHI" />
                      <Input value={scnDni} onChange={(e) => setScnDni(e.target.value)} aria-label="DNI" />
                      <Input value={scnDhi} onChange={(e) => setScnDhi(e.target.value)} aria-label="DHI" />
                    </div>
                  </label>
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-muted-foreground">Temp °C / Wind m/s / Angle °</span>
                    <div className="grid grid-cols-3 gap-1">
                      <Input value={scnTemp} onChange={(e) => setScnTemp(e.target.value)} aria-label="Ambient temp" />
                      <Input value={scnWind} onChange={(e) => setScnWind(e.target.value)} aria-label="Wind speed" />
                      <Input value={scnAngle} onChange={(e) => setScnAngle(e.target.value)} aria-label="Current angle" />
                    </div>
                  </label>
                </div>
                <Button size="sm" onClick={() => surrogateMutation.mutate()} disabled={surrogateMutation.isPending}>
                  <Play className="h-3.5 w-3.5" /> {surrogateMutation.isPending ? "Evaluating…" : "Run Angle Curve"}
                </Button>
                {surrogateMutation.isError && (
                  <ErrorPanel message={surrogateMutation.error instanceof Error ? surrogateMutation.error.message : "Scenario failed"} />
                )}
                {scnResult && (
                  <PlotlyChart
                    ariaLabel="Physics power versus RF surrogate predicted power across tracker angles"
                    height={320}
                    data={[
                      {
                        type: "scatter",
                        mode: "lines+markers",
                        name: "PVWatts Physics (W)",
                        x: scnResult.points.map((p) => p.angle_deg),
                        y: scnResult.points.map((p) => p.physics_power_w),
                        line: { color: "#0284c7", width: 2, dash: "dash" },
                      },
                      {
                        type: "scatter",
                        mode: "lines+markers",
                        name: "RF Surrogate (W)",
                        x: scnResult.points.map((p) => p.angle_deg),
                        y: scnResult.points.map((p) => p.predicted_w),
                        line: { color: "#d97706", width: 2.2 },
                      },
                    ]}
                    layout={{
                      xaxis: { title: { text: "Tracker Angle (deg; − East / + West)" } },
                      yaxis: { title: { text: "Power (W, 100 W panel)" }, rangemode: "tozero" },
                    }}
                  />
                )}
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Measured Native-Unit Inference</CardTitle>
                  <OriginBadge origin="prediction" />
                </div>
                <CardDescription>
                  Strict feature validation enforces cos_aoi ∈ [−1, 1], surface_tilt_deg ∈ [0, 90], and nonnegative irradiance.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Select
                  value={infMeasuredModel}
                  onChange={(e) => {
                    const id = e.target.value;
                    setInfMeasuredModel(id);
                    setInfFeatures(DEFAULT_MEASURED_FEATURES[id]);
                    setMeasuredPred(null);
                  }}
                  className="max-w-xs"
                >
                  {MEASURED_MODELS.map((id) => (
                    <option key={id} value={id}>{id}</option>
                  ))}
                </Select>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {Object.entries(infFeatures).map(([k, v]) => (
                    <label key={k} className="space-y-1 text-xs">
                      <span className="font-mono font-medium text-muted-foreground">{k}</span>
                      <Input
                        value={v}
                        onChange={(e) => setInfFeatures((prev) => ({ ...prev, [k]: e.target.value }))}
                        className="w-full"
                      />
                    </label>
                  ))}
                </div>
                <div className="flex items-center gap-4">
                  <Button size="sm" onClick={() => measuredMutation.mutate()} disabled={measuredMutation.isPending}>
                    <Play className="h-3.5 w-3.5" /> Predict Native Output
                  </Button>
                  {measuredPred !== null && (
                    <p className="text-lg font-bold tabular-nums">
                      {fmtNum(measuredPred, 2)}{" "}
                      <span className="text-xs font-normal text-muted-foreground">native units (not Watts)</span>
                    </p>
                  )}
                </div>
                {measuredMutation.isError && (
                  <ErrorPanel message={measuredMutation.error instanceof Error ? measuredMutation.error.message : "Prediction failed"} />
                )}
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
