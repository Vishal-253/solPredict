declare module "react-plotly.js/factory" {
  import type Plotly from "plotly.js";
  import type { ComponentType } from "react";
  import type { PlotParams } from "react-plotly.js";

  export default function createPlotlyComponent(plotly: typeof Plotly): ComponentType<PlotParams>;
}

declare module "plotly.js-dist-min" {
  import type Plotly from "plotly.js";
  const dist: typeof Plotly & { default?: typeof Plotly };
  export default dist;
}
