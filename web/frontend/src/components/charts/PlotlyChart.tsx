import React, { Suspense, useMemo } from "react";
import type { Config, Data, Layout } from "plotly.js";
import { LoadingPanel } from "@/components/shared/StatePanel";

const LazyPlot = React.lazy(async () => {
  const [{ default: createPlotlyComponent }, Plotly] = await Promise.all([
    import("react-plotly.js/factory"),
    import("plotly.js-dist-min"),
  ]);
  const PlotComponent = createPlotlyComponent(Plotly.default ?? Plotly);
  return { default: PlotComponent };
});

export interface PlotlyChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  className?: string;
  height?: number;
  ariaLabel: string;
}

export function PlotlyChart({
  data,
  layout,
  config,
  className = "",
  height = 340,
  ariaLabel,
}: PlotlyChartProps) {
  const isDark =
    typeof document !== "undefined" && document.documentElement.classList.contains("dark");

  const mergedLayout = useMemo<Partial<Layout>>(() => {
    const fg = isDark ? "#e2e8f0" : "#1e293b";
    const muted = isDark ? "#94a3b8" : "#64748b";
    const grid = isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(100, 116, 139, 0.15)";
    const paper = "rgba(0,0,0,0)";
    return {
      autosize: true,
      height,
      paper_bgcolor: paper,
      plot_bgcolor: paper,
      font: {
        family: "Inter, ui-sans-serif, system-ui, sans-serif",
        size: 11,
        color: fg,
      },
      margin: { t: 32, r: 22, b: 48, l: 56 },
      hovermode: "closest",
      legend: {
        orientation: "h",
        yanchor: "bottom",
        y: 1.02,
        xanchor: "left",
        x: 0,
        font: { color: muted, size: 11 },
      },
      ...layout,
      xaxis: {
        gridcolor: grid,
        zerolinecolor: grid,
        tickfont: { color: muted },
        titlefont: { color: fg, size: 11 },
        ...layout?.xaxis,
      },
      yaxis: {
        gridcolor: grid,
        zerolinecolor: grid,
        tickfont: { color: muted },
        titlefont: { color: fg, size: 11 },
        ...layout?.yaxis,
      },
    };
  }, [height, isDark, layout]);

  const mergedConfig = useMemo<Partial<Config>>(
    () => ({
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["select2d", "lasso2d", "sendChartToCloud"],
      ...config,
    }),
    [config],
  );

  return (
    <div
      role="img"
      aria-label={ariaLabel}
      className={`w-full overflow-hidden ${className}`}
      style={{ minHeight: height }}
    >
      <Suspense fallback={<LoadingPanel label="Loading chart engine…" />}>
        <LazyPlot
          data={data}
          layout={mergedLayout}
          config={mergedConfig}
          useResizeHandler
          style={{ width: "100%", height: `${height}px` }}
        />
      </Suspense>
    </div>
  );
}
