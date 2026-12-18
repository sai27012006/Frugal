// STEP 1 - inject BEFORE any page script (Playwright: page.add_init_script / Selenium: CDP addScriptToEvaluateOnNewDocument).
// Closed shadow roots return null from el.shadowRoot, so we capture the root at creation time.
const HOOK = `
(() => {
  const roots = new WeakMap();
  const orig = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (init) {
    const root = orig.call(this, init);
    roots.set(this, root);
    return root;
  };
  window.__getShadowRoot = (el) => roots.get(el) || el.shadowRoot || null;
})();`;

// STEP 2 - walk closed + open shadow roots and same-origin iframes; match by role/text, never by the volatile data-qa uuid.
const FIND = `
(() => {
  const isTarget = (el) =>
    (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button') &&
    (el.textContent || '').trim() === 'Authorize Ledger';
  function search(root, depth = 0) {
    if (depth > 25) return null;
    for (const el of root.querySelectorAll('*')) {
      if (isTarget(el)) return el;
      const sr = window.__getShadowRoot(el);
      if (sr) { const hit = search(sr, depth + 1); if (hit) return hit; }
      if (el.tagName === 'IFRAME') {
        try {                                   // cross-origin frames throw -> use frame_locator in that case
          const doc = el.contentDocument;
          if (doc) { const hit = search(doc, depth + 1); if (hit) return hit; }
        } catch (_) {}
      }
    }
    return null;
  }
  return search(document);
})()`;

module.exports = { HOOK, FIND };
// Playwright (Python): page.add_init_script(HOOK); handle = page.evaluate_handle(FIND); handle.as_element().click()
