import type {
  ApiErrorBody,
  DatasetDetail,
  Envelope,
  ForecastResult,
  HealthData,
  MeasuredPowerResponse,
  ModelInfo,
  OptimizeData,
  OverviewData,
  Page,
  PowerSweepData,
  PredictIrradianceResponse,
  SimulationComparisonData,
  SurrogatePowerResponse,
  WeatherSeries,
} from "@/types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiClientError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<Envelope<T>> {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, {
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const text = await res.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    throw new ApiClientError(res.status, "invalid_json", `Server returned unreadable response (HTTP ${res.status})`);
  }
  if (!res.ok) {
    const err = parsed as Partial<ApiErrorBody> | null;
    throw new ApiClientError(
      res.status,
      err?.error?.code ?? `http_${res.status}`,
      err?.error?.message ?? `Request failed (HTTP ${res.status})`,
      err?.error?.details,
    );
  }
  return parsed as Envelope<T>;
}

function buildQuery(params: Record<string, string | number | boolean | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  baseUrl: API_BASE,
  health: (signal?: AbortSignal) => request<HealthData>("/api/health", { signal }),
  overview: (signal?: AbortSignal) => request<OverviewData>("/api/overview", { signal }),
  datasets: (signal?: AbortSignal) => request<DatasetDetail[]>("/api/datasets", { signal }),
  dataset: (id: string, signal?: AbortSignal) => request<DatasetDetail>(`/api/datasets/${encodeURIComponent(id)}`, { signal }),
  datasetRecords: (
    id: string,
    params: {
      limit?: number;
      cursor?: string | null;
      start?: string;
      end?: string;
      columns?: string;
      quality_flag?: string;
      panel_id?: string;
      inverter_id?: string;
    },
    signal?: AbortSignal,
  ) =>
    request<Page<Record<string, unknown>>>(
      `/api/datasets/${encodeURIComponent(id)}/records${buildQuery(params)}`,
      { signal },
    ),
  models: (signal?: AbortSignal) => request<ModelInfo[]>("/api/models", { signal }),
  metrics: <R = Record<string, unknown>>(
    params: {
      family: string;
      dataset?: string;
      variant?: string;
      target?: string;
      model?: string;
      split?: string;
      horizon_minutes?: number;
    },
    signal?: AbortSignal,
  ) => request<{ family: string; rows: R[] }>(`/api/metrics${buildQuery(params)}`, { signal }),
  weatherHistory: (
    params: { dataset: "folsom" | "open_meteo"; start?: string; end?: string; bucket?: string; fields?: string },
    signal?: AbortSignal,
  ) => request<{ series: WeatherSeries[] }>(`/api/weather/history${buildQuery(params)}`, { signal }),
  forecastResults: (
    params: {
      target: string;
      horizon_minutes: number;
      start?: string;
      end?: string;
      daylight?: boolean;
      ghi_ramp_100?: boolean;
      limit?: number;
      cursor?: string | null;
    },
    signal?: AbortSignal,
  ) => request<Page<ForecastResult>>(`/api/forecast/results${buildQuery(params)}`, { signal }),
  predictIrradiance: (
    body: {
      issued_at: string;
      horizons_minutes: number[];
      history: { timestamp_utc: string; ghi_wm2: number; dni_wm2: number; dhi_wm2: number }[];
    },
    signal?: AbortSignal,
  ) => request<PredictIrradianceResponse>("/api/predict/irradiance", { method: "POST", body: JSON.stringify(body), signal }),
  powerResults: <R = Record<string, unknown>>(
    params: { model_id: string; start?: string; end?: string; angle_deg?: number; limit?: number; cursor?: string | null },
    signal?: AbortSignal,
  ) =>
    request<{ model_id: string; time_basis: string; units: string; page: Page<R> }>(
      `/api/power/results${buildQuery(params)}`,
      { signal },
    ),
  powerSweep: (timestamp_utc: string, signal?: AbortSignal) =>
    request<PowerSweepData>(`/api/power/sweep${buildQuery({ timestamp_utc })}`, { signal }),
  predictPowerMeasured: (
    body: { mode: "measured"; model_id: string; features: Record<string, number> },
    signal?: AbortSignal,
  ) => request<MeasuredPowerResponse>("/api/predict/power", { method: "POST", body: JSON.stringify(body), signal }),
  predictPowerSurrogate: (
    body: {
      mode: "surrogate";
      site_id: "folsom_sim" | "open_meteo_grid";
      timestamp_utc: string;
      irradiance: { ghi_wm2: number; dni_wm2: number; dhi_wm2: number };
      ambient_temp_c?: number;
      wind_speed_ms?: number;
      current_deg?: number;
    },
    signal?: AbortSignal,
  ) => request<SurrogatePowerResponse>("/api/predict/power", { method: "POST", body: JSON.stringify(body), signal }),
  optimize: (
    body: { issued_at: string; current_deg: number; last_move?: string | null; mode: "robust" | "uncalibrated_demo" },
    signal?: AbortSignal,
  ) => request<OptimizeData>("/api/optimize", { method: "POST", body: JSON.stringify(body), signal }),
  simulationComparison: (params: { motor_multiplier?: number; policy?: string }, signal?: AbortSignal) =>
    request<SimulationComparisonData>(`/api/simulation/comparison${buildQuery(params)}`, { signal }),
  simulationResults: <R = Record<string, unknown>>(
    params: {
      view: "decisions" | "daily" | "paired_daily" | "candidate_example";
      start?: string;
      end?: string;
      policy?: string;
      limit?: number;
      cursor?: string | null;
    },
    signal?: AbortSignal,
  ) =>
    request<{ view: string; motor_multiplier: number; page: Page<R> }>(
      `/api/simulation/results${buildQuery(params)}`,
      { signal },
    ),
};
