import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";
import "./index.css";

import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import App from "./App";
import { AuthProvider } from "./context/AuthContext";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
        <Toaster
          position="bottom-right"
          toastOptions={{
            style: { background: "#192438", color: "#F5F7FA", border: "1px solid #24314A", fontSize: "14px" },
            success: { iconTheme: { primary: "#00D4AA", secondary: "#0B1020" } },
            error: { iconTheme: { primary: "#F2626B", secondary: "#0B1020" }, duration: 6000 },
          }}
        />
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
