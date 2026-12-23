import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, ExternalLink, RotateCcw } from "lucide-react";
import { api } from "@/services/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { OriginBadge } from "@/components/shared/OriginBadge";
import { WarningsBanner } from "@/components/shared/WarningsBanner";
import { ErrorPanel, LoadingPanel, PageHeader } from "@/components/shared/StatePanel";
import { fmtInt } from "@/utils/format";

export default function DatasetsPage() {
  const [selectedId, setSelectedId] = useState("folsom");
  const [cursor, setCursor] = useState<string | null>(null);
  const [filterStart, setFilterStart] = useState("");
  const [filterEnd, setFilterEnd] = useState("");
  const [filterPanel, setFilterPanel] = useState("");
  const [filterInverter, setFilterInverter] = useState("");
  const [filterFlag, setFilterFlag] = useState("");

  const datasetsQuery = useQuery({
    queryKey: ["datasets"],
    queryFn: ({ signal }) => api.datasets(signal),
    staleTime: 10 * 60_000,
  });

  const recordsQuery = useQuery({
    queryKey: ["dataset-records", selectedId, cursor, filterStart, filterEnd, filterPanel, filterInverter, filterFlag],
    queryFn: ({ signal }) =>
      api.datasetRecords(
        selectedId,
        {
          limit: 25,
          cursor,
          start: filterStart.trim() || undefined,
          end: filterEnd.trim() || undefined,
          panel_id: selectedId === "orientation" && filterPanel.trim() ? filterPanel.trim() : undefined,
          inverter_id:
            (selectedId === "kaggle_1" || selectedId === "kaggle_2") && filterInverter.trim()
              ? filterInverter.trim()
              : undefined,
          quality_flag: filterFlag.trim() || undefined,
        },
        signal,
      ),
    staleTime: 5 * 60_000,
  });

  if (datasetsQuery.isLoading) return <LoadingPanel label="Loading dataset catalog…" />;
  if (datasetsQuery.isError) {
    return (
      <ErrorPanel
        message={datasetsQuery.error instanceof Error ? datasetsQuery.error.message : "Failed to load datasets"}
        onRetry={() => datasetsQuery.refetch()}
      />
    );
  }

  const datasets = datasetsQuery.data!.data;
  const active = datasets.find((d) => d.id === selectedId) ?? datasets[0];
  const rows = recordsQuery.data?.data.rows ?? [];
  const nextCursor = recordsQuery.data?.data.next_cursor ?? null;
  const columns = rows.length ? Object.keys(rows[0]) : active.columns.map((c) => c.name);

  const selectDataset = (id: string) => {
    setSelectedId(id);
    setCursor(null);
    setFilterStart("");
    setFilterEnd("");
    setFilterPanel("");
    setFilterInverter("");
    setFilterFlag("");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dataset Explorer"
        subtitle="Traceable provenance, raw vs prepared row counts, missingness profiles, schema metadata, and bounded cursor-paginated record browsing across all 5 datasets."
      />

      {/* Dataset cards */}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
        {datasets.map((ds) => {
          const isSelected = ds.id === selectedId;
          return (
            <button
              key={ds.id}
              type="button"
              onClick={() => selectDataset(ds.id)}
              className={`flex flex-col items-start rounded-lg border p-3.5 text-left transition-all ${
                isSelected
                  ? "border-primary bg-accent/50 shadow-sm ring-1 ring-primary"
                  : "bg-card hover:bg-muted/60"
              }`}
            >
              <div className="flex w-full items-center justify-between gap-2">
                <span className="font-mono text-xs font-bold">{ds.id}</span>
                <OriginBadge origin={ds.origin} />
              </div>
              <p className="mt-1.5 text-xs font-semibold text-foreground line-clamp-2">{ds.title}</p>
              <div className="mt-2 flex w-full items-center justify-between text-[11px] text-muted-foreground tabular-nums">
                <span>{fmtInt(ds.processed_count)} rows</span>
                <span>{ds.cadence_minutes ? `${ds.cadence_minutes}m` : "—"}</span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Selected Detail */}
      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>{active.title}</CardTitle>
                <CardDescription>
                  Time basis: <code className="font-mono">{active.coverage.time_basis}</code> · License: {active.license_note}
                </CardDescription>
              </div>
              <a
                href={active.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium hover:bg-muted"
              >
                Source <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="grid gap-3 sm:grid-cols-3 tabular-nums">
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Raw Counts</p>
                <p className="font-semibold">{active.raw_counts.map((c) => fmtInt(c)).join(" + ")}</p>
                <p className="text-[10px] text-muted-foreground truncate">{active.raw_files.join(", ")}</p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Prepared Rows</p>
                <p className="font-semibold">{fmtInt(active.processed_count)}</p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Coverage</p>
                <p className="font-mono text-[11px] truncate">{active.coverage.start ?? "—"}</p>
                <p className="font-mono text-[11px] truncate">→ {active.coverage.end ?? "—"}</p>
              </div>
            </div>

            <div>
              <h4 className="mb-1.5 font-semibold text-foreground">Preprocessing & Semantics</h4>
              <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
                {active.preprocessing.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ul>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Raw Missingness Summary</CardTitle>
            <CardDescription>Source-level missing cell counts from manifest</CardDescription>
          </CardHeader>
          <CardContent className="max-h-60 overflow-y-auto">
            <ul className="divide-y text-xs tabular-nums">
              {Object.entries(active.missing)
                .filter(([, count]) => count > 0)
                .map(([col, count]) => (
                  <li key={col} className="flex justify-between py-1.5">
                    <span className="font-mono">{col}</span>
                    <Badge variant="simulation">{fmtInt(count)} missing</Badge>
                  </li>
                ))}
              {Object.values(active.missing).every((c) => c === 0) && (
                <li className="py-2 text-muted-foreground">Zero missing values reported in raw manifest fields.</li>
              )}
            </ul>
          </CardContent>
        </Card>
      </div>

      {/* Record Browser */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Bounded Record Browser ({active.id})</CardTitle>
              <CardDescription>Cursor-paginated (25 rows/page). No full-dataset downloads.</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              {cursor && (
                <Button variant="outline" size="sm" onClick={() => setCursor(null)}>
                  <RotateCcw className="h-3.5 w-3.5" /> First Page
                </Button>
              )}
              <Button variant="outline" size="sm" disabled={!nextCursor} onClick={() => setCursor(nextCursor)}>
                Next Page <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            <Input
              value={filterStart}
              onChange={(e) => {
                setFilterStart(e.target.value);
                setCursor(null);
              }}
              placeholder={
                active.coverage.time_basis === "utc"
                  ? "start (UTC ISO-8601)"
                  : active.coverage.time_basis === "local_unresolved"
                    ? "start (local, no TZ)"
                    : "start (ordinal_hour 1-7080)"
              }
              className="font-mono text-xs"
            />
            <Input
              value={filterEnd}
              onChange={(e) => {
                setFilterEnd(e.target.value);
                setCursor(null);
              }}
              placeholder={
                active.coverage.time_basis === "utc"
                  ? "end (UTC ISO-8601)"
                  : active.coverage.time_basis === "local_unresolved"
                    ? "end (local, no TZ)"
                    : "end (ordinal_hour)"
              }
              className="font-mono text-xs"
            />
            {selectedId === "orientation" && (
              <Input
                value={filterPanel}
                onChange={(e) => {
                  setFilterPanel(e.target.value);
                  setCursor(null);
                }}
                placeholder="panel_id (e.g. PV-1)"
                className="font-mono text-xs"
              />
            )}
            {(selectedId === "kaggle_1" || selectedId === "kaggle_2") && (
              <Input
                value={filterInverter}
                onChange={(e) => {
                  setFilterInverter(e.target.value);
                  setCursor(null);
                }}
                placeholder="inverter_id"
                className="font-mono text-xs"
              />
            )}
            <Input
              value={filterFlag}
              onChange={(e) => {
                setFilterFlag(e.target.value);
                setCursor(null);
              }}
              placeholder="quality_flag (ok / incomplete)"
              className="font-mono text-xs"
            />
          </div>

          <WarningsBanner warnings={recordsQuery.data?.meta.warnings} />

          {recordsQuery.isLoading ? (
            <LoadingPanel label="Loading paginated records…" />
          ) : recordsQuery.isError ? (
            <ErrorPanel message={recordsQuery.error instanceof Error ? recordsQuery.error.message : "Failed to read records"} />
          ) : rows.length === 0 ? (
            <p className="py-6 text-center text-xs text-muted-foreground">No rows matched the current filter.</p>
          ) : (
            <div className="overflow-x-auto rounded border">
              <table className="w-full text-[11px] tabular-nums">
                <thead className="border-b bg-muted/60 text-left text-muted-foreground">
                  <tr>
                    {columns.map((c) => (
                      <th key={c} className="whitespace-nowrap px-2.5 py-2 font-mono font-medium">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {rows.map((r, i) => (
                    <tr key={i} className="hover:bg-muted/30">
                      {columns.map((c) => {
                        const val = r[c];
                        return (
                          <td key={c} className="whitespace-nowrap px-2.5 py-1.5 font-mono">
                            {val === null || val === undefined ? <span className="text-muted-foreground">null</span> : String(val)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
