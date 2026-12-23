import { Suspense, lazy } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell } from "@/components/layout/AppShell";
import { LoadingPanel } from "@/components/shared/StatePanel";

const OverviewPage = lazy(() => import("@/pages/OverviewPage"));
const WeatherPage = lazy(() => import("@/pages/WeatherPage"));
const PowerPage = lazy(() => import("@/pages/PowerPage"));
const TrackingPage = lazy(() => import("@/pages/TrackingPage"));
const EnergyPage = lazy(() => import("@/pages/EnergyPage"));
const EvaluationPage = lazy(() => import("@/pages/EvaluationPage"));
const DatasetsPage = lazy(() => import("@/pages/DatasetsPage"));
const AboutPage = lazy(() => import("@/pages/AboutPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppShell>
          <Suspense fallback={<LoadingPanel label="Loading dashboard view…" />}>
            <Routes>
              <Route path="/" element={<OverviewPage />} />
              <Route path="/weather" element={<WeatherPage />} />
              <Route path="/power" element={<PowerPage />} />
              <Route path="/tracking" element={<TrackingPage />} />
              <Route path="/energy" element={<EnergyPage />} />
              <Route path="/evaluation" element={<EvaluationPage />} />
              <Route path="/datasets" element={<DatasetsPage />} />
              <Route path="/about" element={<AboutPage />} />
              <Route path="*" element={<OverviewPage />} />
            </Routes>
          </Suspense>
        </AppShell>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
