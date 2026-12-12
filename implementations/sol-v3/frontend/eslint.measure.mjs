import tseslint from "typescript-eslint";

export default [
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: { parser: tseslint.parser },
    rules: {
      complexity: ["warn", { max: 0 }],
      "max-lines": [
        "warn",
        { max: 0, skipBlankLines: false, skipComments: false },
      ],
      "max-lines-per-function": [
        "warn",
        { max: 0, skipBlankLines: false, skipComments: false, IIFEs: true },
      ],
    },
  },
];
