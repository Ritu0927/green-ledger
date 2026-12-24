import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { RootErrorBoundary } from "./app/RootErrorBoundary";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/layout.css";

const App = React.lazy(() =>
  import.meta.env.VITE_DATA_MODE === "demo"
    ? import("./app/Demo")
    : import("./live/App"),
);
ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <RootErrorBoundary>
      <BrowserRouter>
        <React.Suspense fallback={<p>Loading Green Ledger…</p>}>
          <App />
        </React.Suspense>
      </BrowserRouter>
    </RootErrorBoundary>
  </React.StrictMode>,
);
