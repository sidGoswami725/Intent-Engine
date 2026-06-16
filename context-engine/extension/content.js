/**
 * extension/content.js
 *
 * Injected on-demand by popup.js via chrome.scripting.executeScript.
 * Not auto-injected — the user triggers extraction by clicking "Analyze Context".
 *
 * Extracts page text (first ~2000 chars of visible body text) for richer intent extraction.
 */

(function () {
  "use strict";

  function getPageText() {
    const body = document.body;
    if (!body) return "";
    const clone = body.cloneNode(true);
    clone.querySelectorAll("script, style, noscript, iframe, svg, nav, footer, header").forEach(el => el.remove());
    const text = (clone.innerText || clone.textContent || "")
      .replace(/\s+/g, " ")
      .trim();
    return text.slice(0, 2000);
  }

  return {
    title: document.title.trim(),
    url: window.location.href,
    page_text: getPageText(),
  };
})();
