const mk = () => new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => '' : k === 'length' ? 0 : mk(), apply: () => mk(), construct: () => mk(), set: () => true });
globalThis.window = globalThis;
globalThis.document = { addEventListener() {}, querySelector: () => mk(), querySelectorAll: () => [], getElementById: () => mk(), documentElement: {}, body: mk(), createElement: () => mk() };
globalThis.addEventListener = () => {};
globalThis.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
globalThis.sessionStorage = globalThis.localStorage;
globalThis.location = { search: '', hash: '', href: 'http://localhost/', pathname: '/' };
globalThis.navigator = { userAgent: 'node', clipboard: {} };
