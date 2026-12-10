/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "Roboto", "sans-serif"] },
      colors: { ink: { 950: "#0b0d12", 900: "#11141b", 800: "#181c25", 700: "#232836", 600: "#30374a" }, accent: { DEFAULT: "#c6ff3d", dim: "#a3d92a" } },
    },
  },
  plugins: [],
};
