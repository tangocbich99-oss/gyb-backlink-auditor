/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Be Vietnam Pro"', "system-ui", "sans-serif"],
      },
      colors: {
        navy: "#142B49",
        brandBlue: "#2563EB",
        brandGreen: "#15803D",
        brandAmber: "#D97706",
        brandRed: "#DC2626",
        borderSoft: "#E2E8F0",
      },
    },
  },
  plugins: [],
};
