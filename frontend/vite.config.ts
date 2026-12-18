import { defineConfig } from "vite"; // Vite configuration helper with TypeScript autocompletion
import react from "@vitejs/plugin-react"; // Official React Fast Refresh & JSX plugin

export default defineConfig({
  plugins: [react()], // Enable React JSX transform and HMR
  server: {
    port: 5173, // Local development server port matching backend CORS defaults
  },
});
