import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Compass, Info, PauseCircle, Play, WifiOff } from "lucide-react";
import { api } from "@/services/api";
import type { Candidate, OptimizeData } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { TrackerViewer } from "@/components/tracker/TrackerViewer";
import { fmtNum, fmtUtcShort, reasonLabel } from "@/utils/format";

const PRESETS = [
  { label: "Daylight Midday (2016-09-14 19:00 UTC)", ts: "2016-09-14T19:00:00Z", angle: 0 },
  { label: "Afternoon West (2016-09-14 22:00 UTC)", ts: "2016-09-14T22:00:00Z", angle: -20 },
  { label: "Cloudy Oct Day (2016-10-03 20:00 UTC)", ts: "2016-10-03T20:00:00Z", angle: 10 },
  { label: "Night Hold (2016-09-14 06:00 UTC)", ts: "2016-09-14T06:00:00Z", angle: 0 },
];

export default function TrackingPage() {
  const [issuedAt, setIssuedAt] = useState("2016-09-14T19:00:00Z");
  const [currentDeg, setCurrentDeg] = useState(0);
  const [lastMove, setLastMove] = useState("");
  const [mode, setMode] = useState<"robust" | "uncalibrated_demo">("robust");
  const [result, setResult] = useState<OptimizeData | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [showStaticExample, setShowStaticExample] = useState(false);

  const optimizeMutation = useMutation({
    mutationFn: () =>
      api.optimize({
        issued_at: issuedAt,
        current_deg: currentDeg,
        last_move: lastMove.trim() ? lastMove.trim() : null,
        mode,
      }),
    onSuccess: (res) => {
      setResult(res.data);
      setWarnings(res.meta.warnings);
    },
  });

  const staticExampleQuery = useQuery({
    queryKey: ["simulation-results", "candidate_example"],
    queryFn: ({ signal }) => api.simulationResults<Candidate>({ view: "candidate_example", limit: 50 }, signal),
    enabled: showStaticExample,
    staleTime: 10 * 60_000,
  });

  const activeCandidates = result?.candidates ?? [];
  const dec = result?.decision;
  const prov = result?.provenance;
  const geom = result?.geometry;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tracking Decision Simulator"
        subtitle="Evaluate mechanically feasible single-axis angles (−60° East to +60° West) using cached Folsom forecasts, the PVWatts surrogate, motor cost, and paired uncertainty calibration. No physical hardware is actuated."
      >
        <Badge variant="muted">
          <WifiOff className="h-3 w-3" /> Radar Used: False
        </Badge>
        <OriginBadge origin="simulation" />
      </PageHeader>

      <div className="grid gap-5 xl:grid-cols-12">
        {/* Controls */}
        <Card className="xl:col-span-4">
          <CardHeader>
            <CardTitle>Decision Inputs</CardTitle>
            <CardDescription>
              Historical Folsom observation up through issue UTC (no future rows). Grid angles (multiples of 5°) qualify for replay calibration.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <span className="text-xs font-medium text-muted-foreground">Presets</span>
              <div className="grid gap-1.5">
                {PRESETS.map((p) => (
                  <button
                    key={p.ts}
                    type="button"
                    onClick={() => {
                      setIssuedAt(p.ts);
                      setCurrentDeg(p.angle);
                    }}
                    className="rounded-md border bg-muted/40 px-2.5 py-1.5 text-left text-[11px] hover:bg-muted transition-colors"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted-foreground">Issued At (UTC ISO-8601)</span>
              <Input
                value={issuedAt}
                onChange={(e) => setIssuedAt(e.target.value)}
                className="w-full font-mono text-xs"
              />
            </label>

            <label className="block space-y-1 text-xs">
              <div className="flex justify-between">
                <span className="font-medium text-muted-foreground">Current Rotation (deg)</span>
                <span className="font-mono font-semibold tabular-nums">
                  {currentDeg}° {currentDeg % 5 !== 0 ? "(off-grid)" : "(on-grid)"}
                </span>
              </div>
              <input
                type="range"
                min={-60}
                max={60}
                step={2.5}
                value={currentDeg}
                onChange={(e) => setCurrentDeg(Number(e.target.value))}
                className="w-full accent-amber-600"
                aria-label="Current tracker rotation angle in degrees"
              />
              <div className="flex justify-between text-[10px] text-muted-foreground">
                <span>−60° East</span>
                <span>0° Flat</span>
                <span>+60° West</span>
              </div>
            </label>

            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted-foreground">Last Move (optional UTC, tests cooldown)</span>
              <Input
                value={lastMove}
                onChange={(e) => setLastMove(e.target.value)}
                placeholder="Leave blank or e.g. 2016-09-14T18:55:00Z"
                className="w-full font-mono text-xs"
              />
            </label>

            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted-foreground">Decision Mode</span>
              <Select value={mode} onChange={(e) => setMode(e.target.value as "robust" | "uncalibrated_demo")} className="w-full">
                <option value="robust">Robust (paired uncertainty penalty)</option>
                <option value="uncalibrated_demo">Uncalibrated Demo (penalty = 0)</option>
              </Select>
            </label>

            <Button
              onClick={() => optimizeMutation.mutate()}
              disabled={optimizeMutation.isPending}
              className="w-full"
            >
              <Play className="h-4 w-4" />
              {optimizeMutation.isPending ? "Evaluating Candidates…" : "Compute Recommendation"}
            </Button>

            {optimizeMutation.isError && (
              <ErrorPanel
                message={optimizeMutation.error instanceof Error ? optimizeMutation.error.message : "Optimization failed"}
              />
            )}
          </CardContent>
        </Card>

        {/* 3D / 2D Viewer + Decision Output */}
        <div className="space-y-5 xl:col-span-8">
          <WarningsBanner warnings={warnings} />

          {geom ? (
            <TrackerViewer
              currentDeg={dec!.current_deg}
              recommendedDeg={dec!.recommended_deg}
              solarZenithDeg={geom.solar_zenith_deg}
              solarAzimuthDeg={geom.solar_azimuth_deg}
              orientations={geom.orientations}
            />
          ) : (
            <Card className="flex h-[340px] flex-col items-center justify-center gap-3 text-center p-6">
              <Compass className="h-9 w-9 text-primary/70" />
              <div>
                <p className="text-sm font-semibold">Ready to simulate a tracking decision</p>
                <p className="max-w-md text-xs text-muted-foreground mt-1">
                  Submit an issue timestamp and starting angle to render server-derived 3D panel orientation, sun geometry, and candidate energy scores.
                </p>
              </div>
              <Button size="sm" variant="outline" onClick={() => optimizeMutation.mutate()}>
                Run Default Midday Example
              </Button>
            </Card>
          )}

          {dec && prov && (
            <div className="grid gap-4 md:grid-cols-2">
              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-sm">Controller Decision</CardTitle>
                    <Badge variant={dec.move ? "default" : "secondary"}>
                      {dec.move ? "MOVE" : "SAFE HOLD"}
                    </Badge>
                  </div>
                  <CardDescription>{reasonLabel(dec.reason)}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs tabular-nums">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Current → Recommended</span>
                    <span className="font-semibold">
                      {dec.current_deg}° → {dec.recommended_deg}°
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Reevaluate in</span>
                    <span className="font-semibold">{dec.reevaluate_minutes} min</span>
                  </div>
                  <div className="flex justify-between border-t pt-2">
                    <span className="text-muted-foreground">Stay Net / Selected Net</span>
                    <span className="font-semibold">
                      {fmtNum(dec.stay_net_wh, 3)} Wh / {fmtNum(dec.selected_net_wh, 3)} Wh
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Motor Cost / Risk Gain</span>
                    <span className="font-semibold">
                      {fmtNum(dec.selected_motor_wh, 3)} Wh / {fmtNum(dec.selected_risk_adjusted_gain_wh, 3)} Wh
                    </span>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">Execution Provenance</CardTitle>
                  <CardDescription>Auditable runtime flags returned by backend</CardDescription>
                </CardHeader>
                <CardContent className="grid grid-cols-2 gap-2 text-[11px]">
                  <div className="rounded border p-2">
                    <p className="text-muted-foreground">Irradiance Source</p>
                    <p className="font-mono font-semibold">{prov.irradiance_source}</p>
                  </div>
                  <div className="rounded border p-2">
                    <p className="text-muted-foreground">Power Model</p>
                    <p className="font-mono font-semibold">{prov.power_model ?? "none"}</p>
                  </div>
                  <div className="rounded border p-2">
                    <p className="text-muted-foreground">Uncertainty Calibrated</p>
                    <p className="font-semibold">{prov.uncertainty_calibrated ? "Yes (replay)" : "No (uncalibrated/hold)"}</p>
                  </div>
                  <div className="rounded border p-2">
                    <p className="text-muted-foreground">Radar Avail. / Used</p>
                    <p className="font-semibold">
                      {String(prov.radar_available)} / {String(prov.radar_used)}
                    </p>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </div>

      {/* Candidate Energy Scores Chart */}
      {result && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Candidate Angle Energy Scores ({fmtUtcShort(result.decision.issued_at)})</CardTitle>
                <CardDescription>
                  15-minute integrated trajectory (5/10/15 min endpoints) · Units: Wh
                </CardDescription>
              </div>
              <OriginBadge origin="simulation" />
            </div>
          </CardHeader>
          <CardContent>
            {activeCandidates.length === 0 ? (
              <div className="flex items-center gap-2 rounded-md border border-dashed p-5 text-sm text-muted-foreground">
                <PauseCircle className="h-4 w-4 shrink-0" />
                <span>
                  Safe hold returned with empty candidate scores (reason: <code className="font-mono">{result.decision.reason}</code>).
                </span>
              </div>
            ) : (
              <PlotlyChart
                ariaLabel="Candidate tracker angle gross energy, net energy, and risk-adjusted gain in Wh"
                height={330}
                data={[
                  {
                    type: "scatter",
                    mode: "lines+markers",
                    name: "Gross Energy (Wh)",
                    x: activeCandidates.map((c) => c.angle_deg),
                    y: activeCandidates.map((c) => c.gross_wh),
                    line: { color: "#0284c7", width: 1.8, dash: "dot" },
                  },
                  {
                    type: "scatter",
                    mode: "lines+markers",
                    name: "Net Energy (Wh)",
                    x: activeCandidates.map((c) => c.angle_deg),
                    y: activeCandidates.map((c) => c.net_wh),
                    line: { color: "#0d9488", width: 2 },
                  },
                  {
                    type: "bar",
                    name: "Risk-Adjusted Gain vs Stay (Wh)",
                    x: activeCandidates.map((c) => c.angle_deg),
                    y: activeCandidates.map((c) => c.risk_adjusted_gain_wh),
                    marker: {
                      color: activeCandidates.map((c) =>
                        c.angle_deg === result.decision.recommended_deg
                          ? "#d97706"
                          : c.risk_adjusted_gain_wh > 0
                            ? "rgba(13, 148, 136, 0.45)"
                            : "rgba(148, 163, 184, 0.45)",
                      ),
                    },
                  },
                ]}
                layout={{
                  xaxis: { title: { text: "Candidate Angle (deg; − East / + West)" } },
                  yaxis: { title: { text: "Energy / Gain (Wh)" } },
                }}
              />
            )}
          </CardContent>
        </Card>
      )}

      {/* Separate Untimed Static Replay Example */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm flex items-center gap-1.5">
                <Info className="h-4 w-4 text-muted-foreground" /> Static Untimed Replay Example (`candidate_scores.csv`)
              </CardTitle>
              <CardDescription>
                One saved robust replay snapshot with no timestamp key — kept strictly separate from live simulator runs above.
              </CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => setShowStaticExample((v) => !v)}>
              {showStaticExample ? "Hide" : "Inspect"} Static Example
            </Button>
          </div>
        </CardHeader>
        {showStaticExample && (
          <CardContent>
            {staticExampleQuery.isLoading ? (
              <LoadingPanel label="Loading static candidate example…" />
            ) : (
              <PlotlyChart
                ariaLabel="Static untimed robust replay candidate scores example"
                height={260}
                data={[
                  {
                    type: "bar",
                    name: "Net Energy (Wh)",
                    x: (staticExampleQuery.data?.data.page.rows ?? []).map((c) => c.angle_deg),
                    y: (staticExampleQuery.data?.data.page.rows ?? []).map((c) => c.net_wh),
                    marker: { color: "#0284c7" },
                  },
                  {
                    type: "scatter",
                    mode: "lines+markers",
                    name: "Risk-Adjusted Gain (Wh)",
                    x: (staticExampleQuery.data?.data.page.rows ?? []).map((c) => c.angle_deg),
                    y: (staticExampleQuery.data?.data.page.rows ?? []).map((c) => c.risk_adjusted_gain_wh),
                    line: { color: "#d97706", width: 2 },
                  },
                ]}
                layout={{
                  xaxis: { title: { text: "Candidate Angle (deg)" } },
                  yaxis: { title: { text: "Wh (static untimed example)" } },
                }}
              />
            )}
          </CardContent>
        )}
      </Card>
    </div>
  );
}
