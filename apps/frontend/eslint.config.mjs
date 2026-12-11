import { defineConfig, globalIgnores } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  globalIgnores([
    ".next/**",
    "next-env.d.ts",
    "playwright-report/**",
    "playwright-server-logs/**",
    "test-results/**",
  ]),
  tseslint.configs.recommended,
);
