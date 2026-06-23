/**
 * Task pane entry point — mounts the React app after Office.js is ready.
 */

import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";

/* global Office */

Office.onReady(() => {
  const container = document.getElementById("root");
  if (container) {
    const root = createRoot(container);
    root.render(
      <React.StrictMode>
        <App />
      </React.StrictMode>
    );
  }
});
