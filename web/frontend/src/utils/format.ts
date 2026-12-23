export function fmtNum(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function fmtInt(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return Math.round(value).toLocaleString();
}

export function fmtPct(fraction: number | null | undefined, digits = 1): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return "—";
  return `${(fraction * 100).toFixed(digits)}%`;
}

export function fmtAlreadyPct(pct: number | null | undefined, digits = 2, signed = true): string {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return "—";
  const prefix = signed && pct > 0 ? "+" : "";
  return `${prefix}${pct.toFixed(digits)}%`;
}

export function fmtUtcShort(iso: string | null | undefined): string {
  if (!iso) return "—";
  return iso.replace("T", " ").replace("+00:00", " UTC").replace(/Z$/, " UTC");
}

export function policyLabel(policy: string): string {
  const map: Record<string, string> = {
    fixed: "Fixed Horizontal (0°)",
    astronomical: "Astronomical Baseline",
    physics_persistence: "Physics + Persistence",
    ml_current_max: "ML Current Max-Power",
    ml_current_net: "ML Current Net",
    ml_forecast_net: "ML Forecast Net",
    ml_forecast_robust: "ML Forecast Robust",
  };
  return map[policy] ?? policy;
}

export function policyColor(policy: string): string {
  const map: Record<string, string> = {
    fixed: "#64748b",
    astronomical: "#475569",
    physics_persistence: "#0284c7",
    ml_current_max: "#6366f1",
    ml_current_net: "#0d9488",
    ml_forecast_net: "#d97706",
    ml_forecast_robust: "#be123c",
  };
  return map[policy] ?? "#64748b";
}

export function reasonLabel(reason: string): string {
  const map: Record<string, string> = {
    positive_risk_adjusted_gain: "Move recommended (positive gain)",
    insufficient_gain: "Hold — insufficient net gain",
    low_light: "Hold — low irradiance (<20 W/m²)",
    cooldown: "Hold — actuator cooldown active",
    unavailable_uncertainty: "Hold — uncertainty calibration unavailable",
    stale_or_future_observation: "Hold — stale or future observation",
    invalid_inputs: "Hold — invalid or incomplete inputs",
    fixed: "Fixed position (no tracking)",
    scheduled_hold: "Scheduled adaptive hold",
  };
  return map[reason] ?? reason;
}
