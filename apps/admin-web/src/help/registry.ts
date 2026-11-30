// The Help Center registry the UI uses: every `content/*.ts` module is collected here, so adding a content file needs no
// edit in any other one. The machinery is in build.ts.
import { buildRegistry } from './build.ts';
import type { ContentModule, Registry } from './build.ts';

export * from './build.ts';

const modules = import.meta.glob<ContentModule>('./content/*.ts', { eager: true });
export const registry: Registry = buildRegistry(
  Object.keys(modules)
    .sort()
    .map((k) => modules[k]),
);
