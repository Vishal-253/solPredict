import { Badge } from "@/components/ui/primitives";
import type { OriginType } from "@/types/api";

const CONFIG: Record<OriginType, { label: string; variant: "measured" | "modeled" | "prediction" | "simulation" | "muted" }> = {
  measured: { label: "Measured", variant: "measured" },
  modeled_history: { label: "Modeled History", variant: "modeled" },
  prediction: { label: "ML Prediction", variant: "prediction" },
  simulation: { label: "Simulation", variant: "simulation" },
  mixed: { label: "Mixed Origins", variant: "muted" },
  system: { label: "System Metadata", variant: "muted" },
};

export function OriginBadge({ origin }: { origin: OriginType }) {
  const cfg = CONFIG[origin] ?? { label: origin, variant: "muted" as const };
  return <Badge variant={cfg.variant}>{cfg.label}</Badge>;
}
