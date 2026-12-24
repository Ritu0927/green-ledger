import React from "react";
import { AppProvider } from "./appContext";
import { AppRouter } from "./router";
import { AuthProvider } from "../context/AuthContext";
export default function Demo() {
  return (
    <AuthProvider>
      <AppProvider>
        <div className="eyebrow" style={{ textAlign: "center" }}>
          Demo mode · Simulated records and analysis
        </div>
        <AppRouter />
      </AppProvider>
    </AuthProvider>
  );
}
