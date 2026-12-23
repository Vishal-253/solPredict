import { ExternalLink, WifiOff, ServerOff, ShieldCheck } from "lucide-react";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import { PageHeader } from "@/components/shared/StatePanel";

const CITATIONS = [
  {
    name: "Folsom Irradiance Dataset",
    detail: "1-minute measured GHI, DNI, DHI (2014–2016 UTC), 1,552,320 rows.",
    url: "https://doi.org/10.5281/zenodo.2826939",
  },
  {
    name: "Open-Meteo Historical Weather API",
    detail: "Hourly modeled weather at 27.38137° N, 88.39106° E, 1,919 m (2017–2026 UTC).",
    url: "https://open-meteo.com/en/docs/historical-weather-api",
  },
  {
    name: "Kaggle Solar Power Generation Data",
    detail: "Plant 1 & Plant 2 inverter generation and weather sensors, unresolved local time.",
    url: "https://www.kaggle.com/datasets/anikannal/solar-power-generation-data",
  },
  {
    name: "Multi-Tilt Orientation Panel Study (PV_Data.xlsx)",
    detail: "7,080 ordinal hourly observations across 5 fixed panels (PV-1..PV-5).",
    url: "https://doi.org/10.5281/zenodo.19245713",
  },
  {
    name: "Associated Orientation Paper (PeerJ CS)",
    detail: "Background reference for panel tilt geometry and rated power assumptions.",
    url: "https://peerj.com/articles/cs-4068/",
  },
];

export default function AboutPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="About, Methodology & Experiment Limits"
        subtitle="Transparent scope documentation for university reviewers evaluating the AI/ML Integrated Solar Tracking and Weather Monitoring System Using IoT."
      >
        <Badge variant="muted">
          <WifiOff className="h-3 w-3" /> Radar: Unavailable
        </Badge>
        <Badge variant="muted">
          <ServerOff className="h-3 w-3" /> Hardware: Offline
        </Badge>
      </PageHeader>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Project Objective & Architecture</CardTitle>
            <CardDescription>Read-only web dashboard layered strictly over the verified ML system</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-muted-foreground leading-relaxed">
            <p>
              This proof of concept investigates whether short-horizon ML irradiance forecasting (5, 10, and 15 minutes)
              combined with explicit motor-energy accounting improves single-axis tracker net generation relative to
              conventional astronomical tracking and persistence baselines.
            </p>
            <p>
              The ML pipeline fits Ridge, Random Forest, and XGBoost regressors on chronological day-grouped splits
              (65% train / 15% validation / 10% calibration / 10% test), selecting winners strictly by validation RMSE.
              The tracking controller evaluates 25 candidate rotations (−60° East to +60° West at 5° resolution) using
              PVWatts DC + isotropic POA + Faiman cell temperature features, subtracts actuator energy
              (<code className="font-mono text-xs">0.05 Wh startup + 0.005 Wh/°</code>), and applies paired energy
              uncertainty penalties in robust mode.
            </p>
            <div className="flex items-start gap-2 rounded-md border bg-muted/40 p-3 text-xs text-foreground">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-teal-600 dark:text-teal-400" />
              <p>
                <strong>Read-Only Integrity:</strong> All dashboard code lives under <code className="font-mono">web/</code>.
                Original ML code, datasets, models, reports, and configurations remain unmodified and read-only.
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Key Experiment Limitations</CardTitle>
            <CardDescription>Essential context for interpreting reported metrics honestly</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-2 pl-4 text-sm text-muted-foreground">
              <li>
                <strong>No live field validation:</strong> All energy savings figures come from offline simulation replay
                on 12 representative UTC test days (1,087 windows, 271.75 h) with assumed 100 W panel and constant
                ambient weather (20 °C, 1 m/s wind).
              </li>
              <li>
                <strong>Cross-site surrogate transfer:</strong> The Random Forest power surrogate was trained on Open-Meteo
                modeled history (27.38° N, 88.39° E) and evaluated at the Folsom simulation site (38.63° N, 121.14° W).
              </li>
              <li>
                <strong>Conservative robust tracking traded energy:</strong> In simulation, the robust adaptive policy
                reduced moves from 96 to 35 (−64%) but gave up 241.02 Wh of net generation (−4.54% vs astronomical).
              </li>
              <li>
                <strong>Unresolved native metadata:</strong> Kaggle datasets lack verified W conversion and timezone;
                orientation workbook lacks confirmed absolute calendar and radiation plane.
              </li>
              <li>
                <strong>No radar or actuator hardware:</strong> The current <code className="font-mono text-xs">NoRadar</code> provider
                reports status only (<code className="font-mono text-xs">radar_available=false</code>,{" "}
                <code className="font-mono text-xs">radar_used=false</code>). No live motor commands exist.
              </li>
            </ul>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Dataset & Reference Citations</CardTitle>
          <CardDescription>All displayed numbers trace directly to these public datasets and local artifacts.</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="divide-y">
            {CITATIONS.map((c) => (
              <li key={c.name} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="text-sm font-medium text-foreground">{c.name}</p>
                  <p className="text-xs text-muted-foreground">{c.detail}</p>
                </div>
                <a
                  href={c.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex shrink-0 items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium hover:bg-muted"
                >
                  Open Reference <ExternalLink className="h-3 w-3" />
                </a>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Future Campus Integration Scope</CardTitle>
          <CardDescription>Requirements before moving from proof-of-concept dashboard to physical deployment</CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground space-y-2">
          <p>
            Connecting a campus X-band radar feed or physical single-axis tracker requires a separately verified data
            acquisition contract, site-specific irradiance and electrical calibration, measured actuator power draw,
            independent hardware safety limits/watchdogs, and a dedicated field-validation campaign distinct from the
            historical benchmarks shown here.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
