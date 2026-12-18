/** @type {import('tailwindcss').Config} */
export default {
  // Scan index.html and all React/TS files for Tailwind utility classes
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {}, // Theme colors are driven dynamically via CSS variables in index.css
  },
  plugins: [],
};
