/**
 * Prints the real contract of the two repository endpoints from FastAPI's OpenAPI schema.
 * Usage: npm run contract -- http://localhost:8000
 *    or: npm run contract -- path/to/openapi.json
 */
import { readFile } from 'node:fs/promises';

const source = process.argv[2] ?? 'http://localhost:8000';
const OPERATIONS = [
  ['get', '/api/repositories'],
  ['post', '/api/repositories/sync'],
];

async function loadSchema() {
  if (!/^https?:\/\//.test(source)) return JSON.parse(await readFile(source, 'utf8'));
  const response = await fetch(`${source.replace(/\/+$/, '')}/openapi.json`);
  if (!response.ok) throw new Error(`openapi.json returned HTTP ${response.status}`);
  return response.json();
}

/** Inlines $ref pointers so each operation is readable on its own. */
function resolve(node, schema, seen = new Set()) {
  if (Array.isArray(node)) return node.map((item) => resolve(item, schema, seen));
  if (!node || typeof node !== 'object') return node;
  if (typeof node.$ref === 'string') {
    if (seen.has(node.$ref)) return { circular: node.$ref };
    const target = node.$ref.replace(/^#\//, '').split('/').reduce((value, key) => value?.[key], schema);
    return resolve(target, schema, new Set([...seen, node.$ref]));
  }
  return Object.fromEntries(Object.entries(node).map(([key, value]) => [key, resolve(value, schema, seen)]));
}

try {
  const schema = await loadSchema();
  for (const [method, path] of OPERATIONS) {
    const operation = schema.paths?.[path]?.[method] ?? schema.paths?.[`${path}/`]?.[method];
    console.log(`\n=== ${method.toUpperCase()} ${path} ===`);
    if (!operation) {
      console.log('Not found in the schema.');
      process.exitCode = 1;
      continue;
    }
    const { parameters, requestBody, responses, security } = operation;
    console.log(JSON.stringify(resolve({ security: security ?? schema.security, parameters, requestBody, responses }, schema), null, 2));
  }
  console.log('\n=== Security schemes ===');
  console.log(JSON.stringify(schema.components?.securitySchemes ?? {}, null, 2));
} catch (error) {
  console.error(`Could not read the schema from ${source}: ${error.message}`);
  process.exitCode = 1;
}
