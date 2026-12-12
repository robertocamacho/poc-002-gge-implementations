import prettier from "eslint-config-prettier";
import hooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default tseslint.config(
  {
    ignores: [
      "dist/**",
      "coverage/**",
      "playwright-report/**",
      "test-results/**",
      "*.mjs",
      "*.cjs",
    ],
  },
  {
    files: ["**/*.{ts,tsx}"],
    extends: tseslint.configs.recommendedTypeChecked,
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: { "react-hooks": hooks },
    rules: {
      ...hooks.configs.recommended.rules,
      // Review signals (warnings, never automatic blockers).
      complexity: ["warn", { max: 10 }],
      "max-lines-per-function": [
        "warn",
        { max: 60, skipBlankLines: false, skipComments: false, IIFEs: true },
      ],
      "max-lines": [
        "warn",
        { max: 240, skipBlankLines: false, skipComments: false },
      ],
      // Error handling and insecure patterns.
      "no-empty": ["error", { allowEmptyCatch: false }],
      "no-eval": "error",
      "no-implied-eval": "off",
      "@typescript-eslint/no-implied-eval": "error",
      "no-new-func": "error",
    },
  },
  {
    files: ["**/*.test.{ts,tsx}", "e2e/**/*.ts"],
    rules: { "max-lines-per-function": "off", "max-lines": "off" },
  },
  prettier,
);
