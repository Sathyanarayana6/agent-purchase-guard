import "./index.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";

import { ApiError } from "./api/client";
import { ToastProvider } from "./components/Toast";
import { SessionProvider } from "./lib/session";
import SignIn from "./routes/SignIn";

// Each surface is its own chunk: a cardholder never downloads the ops console (charts, tables).
const AppLayout = lazy(() => import("./routes/app/AppLayout"));
const Home = lazy(() => import("./routes/app/Home"));
const Ask = lazy(() => import("./routes/app/Ask"));
const Activity = lazy(() => import("./routes/app/Activity"));
const Controls = lazy(() => import("./routes/app/Controls"));
const OpsLayout = lazy(() => import("./routes/ops/OpsLayout"));
const Overview = lazy(() => import("./routes/ops/Overview"));
const Decisions = lazy(() => import("./routes/ops/Decisions"));
const Queue = lazy(() => import("./routes/ops/Queue"));
const Model = lazy(() => import("./routes/ops/Model"));
const Agents = lazy(() => import("./routes/ops/Agents"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      // Don't retry permission or validation errors; do retry network blips.
      retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
      refetchOnWindowFocus: true,
    },
  },
});

const router = createBrowserRouter([
  { path: "/", element: <SignIn /> },
  {
    path: "/app",
    element: <AppLayout />,
    children: [
      { index: true, element: <Home /> },
      { path: "ask", element: <Ask /> },
      { path: "activity", element: <Activity /> },
      { path: "controls", element: <Controls /> },
    ],
  },
  {
    path: "/ops",
    element: <OpsLayout />,
    children: [
      { index: true, element: <Overview /> },
      { path: "decisions", element: <Decisions /> },
      { path: "queue", element: <Queue /> },
      { path: "model", element: <Model /> },
      { path: "agents", element: <Agents /> },
    ],
  },
  { path: "*", element: <Navigate to="/" replace /> },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <ToastProvider>
          <Suspense fallback={<div className="p-8 text-sm text-muted">Loading...</div>}>
            <RouterProvider router={router} />
          </Suspense>
        </ToastProvider>
      </SessionProvider>
    </QueryClientProvider>
  </StrictMode>,
);
