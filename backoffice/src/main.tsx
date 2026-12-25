import React from "react";
import ReactDOM from "react-dom/client";
import { reportBackofficeError } from "./api/telemetry";
import App from "./App";
import "./index.css";

window.addEventListener("error", (event) => {
  void reportBackofficeError({
    message: event.message || "Error de ejecución en el navegador",
    detail: event.error instanceof Error ? event.error.stack : undefined,
    error_code: "WINDOW_ERROR",
  });
});

window.addEventListener("unhandledrejection", (event) => {
  const reason = event.reason;
  const message =
    reason instanceof Error
      ? reason.message
      : typeof reason === "string"
        ? reason
        : "Promesa rechazada sin controlar";
  void reportBackofficeError({
    message,
    detail: reason instanceof Error ? reason.stack : undefined,
    error_code: "UNHANDLED_REJECTION",
  });
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
