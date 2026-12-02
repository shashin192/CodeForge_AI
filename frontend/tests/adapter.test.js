/** Unit tests for pure modules. Records below are synthetic and exist only in tests. */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { extractDetails, redact, toApiError } from '../src/services/api/apiErrors.js';
import { parseRepositoryList, toRepositoryViews } from '../src/services/api/repositories.adapter.js';
import { filterFindings } from '../src/utils/findings.js';
import { safeHttpUrl } from '../src/utils/formatters.js';
import { queryRepositories } from '../src/utils/repositoryQuery.js';

test('accepts an array, and a wrapped array only when the list property is set', () => {
  assert.equal(parseRepositoryList([{ a: 1 }]).records.length, 1);
  assert.equal(parseRepositoryList({ rows: [{ a: 1 }] }, 'rows').records.length, 1);
  assert.throws(() => parseRepositoryList({ rows: [] }), (e) => e.kind === 'shape' && e.details[0].includes('rows'));
  assert.throws(() => parseRepositoryList('<html>'), { kind: 'shape' });
  assert.throws(() => parseRepositoryList(null), { kind: 'shape' });
  assert.throws(() => parseRepositoryList([1, 2]), { kind: 'shape' });
});

test('counts invalid items and strips credential-like keys at any depth', () => {
  const result = parseRepositoryList([{ a: 1, access_token: 'x', owner: { password: 'y', b: 2 } }, null, 5]);
  assert.equal(result.skipped, 2);
  assert.deepEqual(result.records[0], { a: 1, owner: { b: 2 } });
});

test('assumes no field names without a mapping', () => {
  const [view] = toRepositoryViews([{ k1: 7, k2: 'hello' }], {});
  assert.deepEqual(view.fields, {});
  assert.equal(view.title, 'hello');
});

test('applies a mapping, rejects unsafe URLs and keeps keys unique', () => {
  const records = [
    { i: 1, n: 'one', u: 'javascript:alert(1)', private: true },
    { i: 1, n: 'two', u: 'https://example.com/r', private: false },
  ];
  const [a, b] = toRepositoryViews(records, { id: 'i', name: 'n', url: 'u', visibility: 'private' });
  assert.equal(a.fields.url, undefined);
  assert.equal(b.fields.url, 'https://example.com/r');
  assert.equal(a.fields.visibility, 'Private');
  assert.equal(b.fields.visibility, 'Public');
  assert.notEqual(a.key, b.key);
});

test('searches, filters and sorts with blanks last', () => {
  const views = toRepositoryViews(
    [{ n: 'beta', l: 'Go', s: 2 }, { n: 'alpha', l: 'Python', s: 10 }, { n: 'gamma', l: 'Go' }],
    { name: 'n', language: 'l' },
  );
  const titles = (options) => queryRepositories(views, options).map((v) => v.title);
  assert.deepEqual(titles({ query: 'ALP' }), ['alpha']);
  assert.deepEqual(titles({ language: 'Go' }), ['beta', 'gamma']);
  assert.deepEqual(titles({ sortKey: 'raw:s', direction: 'desc' }), ['alpha', 'beta', 'gamma']);
  assert.deepEqual(titles({ sortKey: 'raw:s' }), ['beta', 'alpha', 'gamma']);
  assert.deepEqual(titles({}), ['beta', 'alpha', 'gamma']);
});

test('classifies errors and never leaks the token', () => {
  const token = 'secret-token-123';
  const error = toApiError({ response: { status: 401, data: { detail: `bad ${token}` } } }, token);
  assert.equal(error.kind, 'unauthorized');
  assert.ok(!JSON.stringify(error.details).includes(token));
  assert.equal(redact('Bearer abc.def and ghp_ABC123'), 'Bearer [redacted] and [redacted]');
  assert.deepEqual(
    extractDetails({ detail: [{ loc: ['body', 'x'], msg: 'Field required', input: token }] }, token),
    ['body.x: Field required'],
  );
  assert.equal(toApiError({}, null, false).kind, 'offline');
  assert.equal(toApiError({}, null, true).kind, 'network');
  assert.equal(toApiError({ code: 'ECONNABORTED' }, null).kind, 'timeout');
  assert.equal(toApiError({ response: { status: 503 } }, null).kind, 'server');
});

test('filters findings and ranks by severity', () => {
  const findings = [
    { id: '1', title: 'b', severity: 'low', category: 'x' },
    { id: '2', title: 'a', severity: 'High', category: 'y', filePath: 'src/z.py' },
  ];
  const ids = (f) => filterFindings(findings, { query: '', severity: '', category: '', sort: 'severity', ...f }).map((x) => x.id);
  assert.deepEqual(ids({}), ['2', '1']);
  assert.deepEqual(ids({ severity: 'high' }), ['2']);
  assert.deepEqual(ids({ category: 'x' }), ['1']);
  assert.deepEqual(ids({ query: 'z.py' }), ['2']);
});

test('only allows http and https links', () => {
  assert.equal(safeHttpUrl('data:text/html,x'), null);
  assert.equal(safeHttpUrl('not a url'), null);
});
