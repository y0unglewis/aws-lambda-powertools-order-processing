import js from "@eslint/js";
import tseslint from "typescript-eslint";

export default [
  { ignores: ["dist/**", "coverage/**", "node_modules/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.ts"],
    rules: { "@typescript-eslint/no-explicit-any": "error" },
  },
  {
    files: ["tests/unit/**/*.cjs"],
    languageOptions: {
      globals: { require: "readonly", describe: "readonly", test: "readonly", expect: "readonly" },
    },
  },
];
