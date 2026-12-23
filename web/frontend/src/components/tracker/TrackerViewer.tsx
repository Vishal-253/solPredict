import React, { Suspense, useState } from "react";
import { Box, Layers } from "lucide-react";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { Button } from "@/components/ui/primitives";
import { LoadingPanel } from "@/components/shared/StatePanel";
import type { TrackerSceneProps } from "./TrackerScene";

const LazyTrackerScene = React.lazy(() => import("./TrackerScene"));

class WebGLErrorBoundary extends React.Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) return this.props.fallback;
    return this.props.children;
  }
}

function Tracker2DFallback({
  currentDeg,
  recommendedDeg,
  solarZenithDeg,
  solarAzimuthDeg,
}: Omit<TrackerSceneProps, "orientations" | "reducedMotion">) {
  const cx = 190;
  const cy = 148;
  const sunUp = solarZenithDeg < 90;
  const eastComp = Math.sin((solarZenithDeg * Math.PI) / 180) * Math.sin((solarAzimuthDeg * Math.PI) / 180);
  const upComp = Math.cos((solarZenithDeg * Math.PI) / 180);
  const sx = cx + eastComp * 110;
  const sy = cy - Math.max(upComp, 0) * 110;

  // In E-W cross section looking North: negative angle faces East (+X right), positive faces West (-X left).
  const currentRot = currentDeg;
  const recRot = recommendedDeg;

  return (
    <div className="flex h-full flex-col items-center justify-center rounded-lg bg-slate-950 p-4 text-slate-100">
      <svg viewBox="0 0 380 205" className="w-full max-w-[440px]" role="img" aria-label={`2D tracker cross section showing current angle ${currentDeg}° and recommended angle ${recommendedDeg}°`}>
        {/* Horizon arc */}
        <path d="M 55 155 A 135 135 0 0 1 325 155" fill="none" stroke="#334155" strokeDasharray="4 4" strokeWidth="1.5" />
        <line x1="30" y1="155" x2="350" y2="155" stroke="#475569" strokeWidth="2" />
        <text x="36" y="172" fill="#38bdf8" fontSize="11" fontWeight="600">West (+60°)</text>
        <text x="278" y="172" fill="#fbbf24" fontSize="11" fontWeight="600">East (−60°)</text>
        <text x="174" y="172" fill="#94a3b8" fontSize="10">0° Flat</text>

        {/* Pedestal */}
        <line x1={cx} y1={cy} x2={cx} y2={155} stroke="#94a3b8" strokeWidth="6" />
        <circle cx={cx} cy={cy} r="5" fill="#cbd5e1" />

        {/* Current ghost */}
        <g transform={`translate(${cx}, ${cy}) rotate(${-currentRot})`}>
          <line x1="-58" y1="0" x2="58" y2="0" stroke="#38bdf8" strokeOpacity="0.45" strokeWidth="6" strokeLinecap="round" />
        </g>

        {/* Recommended panel */}
        <g transform={`translate(${cx}, ${cy}) rotate(${-recRot})`}>
          <line x1="-60" y1="0" x2="60" y2="0" stroke="#f59e0b" strokeWidth="7" strokeLinecap="round" />
          <line x1="0" y1="0" x2="0" y2="-48" stroke="#f59e0b" strokeWidth="2" strokeDasharray="3 2" />
        </g>

        {/* Sun */}
        {sunUp ? (
          <>
            <line x1={cx} y1={cy} x2={sx} y2={sy} stroke="#fde047" strokeWidth="1.3" strokeDasharray="4 4" />
            <circle cx={sx} cy={sy} r="10" fill="#fbbf24" />
          </>
        ) : (
          <text x="115" y="42" fill="#94a3b8" fontSize="12">Sun below horizon (z={solarZenithDeg.toFixed(1)}°)</text>
        )}
      </svg>
      <p className="mt-2 text-xs text-slate-300 tabular-nums">
        Cross-section looking North · Current: <span className="font-semibold text-sky-300">{currentDeg}°</span> ·
        Recommended: <span className="font-semibold text-amber-300">{recommendedDeg}°</span>
      </p>
    </div>
  );
}

export function TrackerViewer(props: Omit<TrackerSceneProps, "reducedMotion">) {
  const reducedMotion = useReducedMotion();
  const [viewMode, setViewMode] = useState<"3d" | "2d">(reducedMotion ? "2d" : "3d");

  const fallback = <Tracker2DFallback {...props} />;

  return (
    <div className="relative overflow-hidden rounded-lg border bg-slate-950">
      <div className="absolute right-3 top-3 z-10 flex items-center gap-1.5 rounded-md bg-slate-900/90 p-1 border border-slate-700">
        <Button
          size="sm"
          variant={viewMode === "3d" ? "default" : "ghost"}
          className={viewMode === "3d" ? "h-7 px-2.5 text-xs" : "h-7 px-2.5 text-xs text-slate-200 hover:bg-slate-800"}
          onClick={() => setViewMode("3d")}
        >
          <Box className="h-3.5 w-3.5" /> 3D
        </Button>
        <Button
          size="sm"
          variant={viewMode === "2d" ? "default" : "ghost"}
          className={viewMode === "2d" ? "h-7 px-2.5 text-xs" : "h-7 px-2.5 text-xs text-slate-200 hover:bg-slate-800"}
          onClick={() => setViewMode("2d")}
        >
          <Layers className="h-3.5 w-3.5" /> 2D
        </Button>
      </div>
      <div className="h-[340px] w-full">
        {viewMode === "2d" ? (
          fallback
        ) : (
          <WebGLErrorBoundary fallback={fallback}>
            <Suspense fallback={<LoadingPanel label="Loading 3D tracker view…" />}>
              <LazyTrackerScene {...props} reducedMotion={reducedMotion} />
            </Suspense>
          </WebGLErrorBoundary>
        )}
      </div>
    </div>
  );
}
