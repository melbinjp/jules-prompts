// Minimum lint config required by the contract. Extend; do not remove these rules.
import js from "@eslint/js";
export default [
  js.configs.recommended,
  { rules: { "no-dupe-class-members": "error", "no-unused-vars": "error", "no-console": ["error", { allow: ["warn", "error"] }] } },
];
