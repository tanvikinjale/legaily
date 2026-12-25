/** @type {import('tailwindcss').Config} */
// Design tokens transcribed from the Figma file (KY7u4Rgz5Nc2FwjLedMlhk).
// That file defines no Figma variables, so these are the raw values used
// consistently across its screens — centralised here so components stop
// hardcoding one-off hexes like #FF7F50 / #FF8A65 / orange-400.
module.exports = {
  content: ["./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#ff512f", // primary actions, active nav, accent text
          dark: "#d63a17", // small text links: readable on white, unlike DEFAULT
          from: "#ff512f", // gradient start
          to: "#f09819", // gradient end
          soft: "#feb29a", // card side-panel gradient start
          "soft-to": "#f7c47c", // card side-panel gradient end
        },
        ink: {
          DEFAULT: "#5c5b5b", // nav links, field labels
          muted: "#767370", // body copy
          faint: "#9a9a9a", // placeholders, helper text
        },
        // Neutral chrome from the "Doc AI" Figma frame
        // (CMV96xEk70INJHT4ZiW7KA, node 2:9). Only the neutrals were taken:
        // that frame's flat #ea580c accent and near-black type were dropped
        // in favour of this app's existing `brand` and `ink` tokens, so the
        // page keeps Legaily's identity while gaining the cleaner layout.
        surface: "#fafafb", // page canvas, slightly off-white
        line: "#e4e4e7", // card and divider hairlines
        ok: "#10b981", // success dot on the output status chip
      },
      fontFamily: {
        // Poppins: headings, nav, marketing copy.
        // Plus Jakarta Sans: form chrome (labels, inputs, buttons).
        poppins: ["Poppins", "ui-sans-serif", "system-ui", "sans-serif"],
        jakarta: ['"Plus Jakarta Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
      },
      backgroundImage: {
        "brand-gradient": "linear-gradient(90deg, #ff512f 0%, #f09819 100%)",
        "brand-gradient-b": "linear-gradient(180deg, #ff512f 0%, #f09819 100%)",
        "brand-soft": "linear-gradient(180deg, #feb29a 0%, #f7c47c 100%)",
      },
      boxShadow: {
        // Feature cards on the marketing/login backdrop.
        "brand-glow": "0px 4px 50px 7px rgba(255,81,47,0.25)",
        // Dashed upload dropzone / raised cards.
        "brand-card": "0px 2px 20px 1px rgba(240,152,25,0.3)",
      },
      borderRadius: {
        card: "51px", // auth modal card
        pill: "30px", // buttons, chips, feature rows
      },
    },
  },
  plugins: [],
};
