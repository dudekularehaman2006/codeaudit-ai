import { StrictMode } from "react"; // Enables React strict-mode development checks
import { createRoot } from "react-dom/client"; // React 18 concurrent root mount API
import App from "./App"; // Root application component
import "./index.css"; // Global Tailwind & theme stylesheet

// Mount React app inside <div id="root">
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
