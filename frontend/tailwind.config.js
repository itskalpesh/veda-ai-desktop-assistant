/** Local Tailwind build config. Keep generated classes in sync with index.html/app.js. */
module.exports = {
  darkMode: 'class',
  content: ['./frontend/index.html', './frontend/app.js'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
};
