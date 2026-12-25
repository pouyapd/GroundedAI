import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "dist-docstress", "dist-docstress-browser", "node_modules", "coverage"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // A misspelt or missing local named like one of these silently reads the window property.
      "no-restricted-globals": ["error", "name", "status", "event", "length", "parent", "top", "origin", "close", "open", "find", "print", "history", "location"],
    },
  },
);
