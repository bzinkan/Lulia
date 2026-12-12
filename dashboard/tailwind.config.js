/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './src/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Segoe UI"', 'Arial', 'sans-serif'],
        serif: ['"Century Gothic"', '"Trebuchet MS"', 'Arial', 'sans-serif'],
      },
      colors: {
        coral: { DEFAULT: '#25635C', light: '#BBD1BE', dark: '#164641' },
        sage: { DEFAULT: '#43745B', light: '#AEC8B5' },
        teal: { DEFAULT: '#326965', light: '#A6C7C4' },
        mustard: { DEFAULT: '#A66B1C', light: '#F2CD76' },
        'dusty-pink': '#B16D62',
        plum: '#79586F',
        cream: '#ECE8D9',
        'warm-bg': '#F3EFE2',
        'warm-card': '#FFFCF3',
        'warm-brown': '#6B5347',
        'text-dark': '#123D3C',
        'text-mid': '#405951',
        'text-light': '#55695F',
        border: '#B9C2AE',
      },
      borderRadius: {
        'card': '10px',
        'stat': '9px',
      },
      boxShadow: {
        'warm': '0 4px 16px rgba(60, 40, 20, 0.08)',
        'warm-md': '0 8px 28px rgba(60, 40, 20, 0.12)',
        'warm-lg': '0 8px 30px rgba(107, 160, 138, 0.25)',
      },
    },
  },
  plugins: [],
};
