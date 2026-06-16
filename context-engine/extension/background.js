/**
 * extension/background.js
 *
 * Service worker for the Context Engine browser extension.
 *
 * Two modes:
 *   1. User-triggered: Popup sends PAGE_CONTEXT → background POSTs to Context Engine.
 *   2. Continuous monitoring: chrome.tabs.onUpdated fires on every navigation →
 *      automatically sends title+URL to Context Engine for passive intent extraction.
 *
 * Debouncing prevents duplicate calls for rapid title changes on the same tab.
 */

const API_BASE_URL = "http://localhost:8001";
const EXTRACT_BROWSER_ENDPOINT = `${API_BASE_URL}/extract/browser`;

const DEBOUNCE_MS = 3000;
const _pending = {};

// ── User-triggered extraction (from popup) ──────────────────────────────────

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type !== "PAGE_CONTEXT") return;

  const { title, url, page_text } = message;

  extractIntent({ title, url, page_text })
    .then((intentData) => {
      chrome.storage.local.set({ latestIntent: intentData });
      sendResponse({ success: true, data: intentData });
    })
    .catch((error) => {
      sendResponse({ success: false, error: error.message });
    });

  return true;
});

// ── Continuous monitoring via tab updates ────────────────────────────────────

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete") return;
  if (!tab.url || tab.url.startsWith("chrome://") || tab.url.startsWith("chrome-extension://")) return;
  if (!tab.title) return;

  if (_pending[tabId]) clearTimeout(_pending[tabId]);

  _pending[tabId] = setTimeout(() => {
    delete _pending[tabId];
    autoExtract(tabId, tab.title, tab.url);
  }, DEBOUNCE_MS);
});

async function autoExtract(tabId, title, url) {
  try {
    const intentData = await extractIntent({ title, url });
    chrome.storage.local.set({
      latestIntent: intentData,
      latestPageTitle: title,
      autoDetected: true,
    });
  } catch (err) {
    // Silent fail for auto-monitoring — don't disrupt the user
  }
}

// ── Shared extraction call ──────────────────────────────────────────────────

async function extractIntent(context) {
  const body = { title: context.title };
  if (context.url) body.url = context.url;
  if (context.page_text) body.page_text = context.page_text;

  const response = await fetch(EXTRACT_BROWSER_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    const errorBody = await response.text();
    throw new Error(`Context Engine error ${response.status}: ${errorBody}`);
  }

  return response.json();
}
