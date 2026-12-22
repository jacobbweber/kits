import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);

let tsRuntime;
try {
  tsRuntime = require('typescript');
} catch {
  tsRuntime = require('../../vendor/typescript.cjs');
}

export default tsRuntime;
