/**
 * Vite plugin: drop the `assert { type: "json" }` that Next's SWC writes for a JSON import.
 *
 * `@storybook/nextjs-vite` compiles sources with Next's SWC, and Next 16 hard-codes
 * `jsc.experimental.emitAssertForImportAttributes: true` (`next/dist/build/swc/options.js`, no option to turn it
 * off), so `import x from './a.json' with { type: 'json' }` is served as `... assert { type: 'json' }`. Current
 * Chromium no longer parses `assert`: the story fails with "Unexpected identifier 'assert'" and the whole suite with
 * "Vitest failed to find the current suite". Vite turns the JSON into a JS module anyway, so the attribute is not
 * needed. Remove this when Next emits `with`.
 *
 * Vendored with the shared base as `storybook/json-import-attributes.ts`; the two files are kept equal by a test.
 */
const ASSERT_JSON = /\s+assert\s*\{\s*type:\s*["']json["']\s*\}/g;

export const jsonImportAttributes = {
  name: 'json-import-attributes',
  enforce: 'post' as const,
  transform(code: string) {
    return code.includes('assert') ? code.replace(ASSERT_JSON, '') : null;
  },
};
