/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#eef4ff", 100: "#dbe7ff", 500: "#3b6fe0", 600: "#2f5bc4", 700: "#274a9e" },
      },
    },
  },
  plugins: [],
};
