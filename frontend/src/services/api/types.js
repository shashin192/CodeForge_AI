/**
 * JSDoc contracts. These are FRONTEND view models, not backend schemas: the backend
 * response schemas have not been verified. See repositories.adapter.js.
 */

/**
 * @typedef {Object} RepositoryView
 * @property {string} key             Stable key used for routing and selection.
 * @property {string} title           Display heading derived from returned data.
 * @property {Record<string, unknown>} raw  Returned record, minus credential-like fields.
 * @property {Record<string, unknown>} fields  Values for the mapped display roles only.
 */

/**
 * @typedef {Object} FindingView  Shape the findings UI renders. A future adapter must produce it.
 * @property {string} id
 * @property {string} title
 * @property {string} [severity]
 * @property {string} [category]
 * @property {string} [description]
 * @property {string} [filePath]
 * @property {number} [line]
 * @property {string} [evidence]
 * @property {string|number} [confidence]
 * @property {string} [remediation]
 * @property {string} [agent]
 * @property {string} [commit]
 */

export {};
