/**
 * extension/popup.js
 *
 * Popup UI controller for the Context Engine extension.
 *
 * User clicks "Analyze Context" → captures title + URL + page_text
 * → sends to Context Engine → displays extracted intent
 * → "Resolve with Intent Engine" opens the frontend with the intent pre-filled.
 */

document.addEventListener("DOMContentLoaded", () => {
  const statusEl = document.getElementById("status");
  const pageInfoEl = document.getElementById("page-info");
  const pageTitleDisplay = document.getElementById("page-title-display");
  const intentEl = document.getElementById("intent");
  const sourceEl = document.getElementById("source");
  const entitiesEl = document.getElementById("entities");
  const confidenceTextEl = document.getElementById("confidence-text");
  const confidenceBarEl = document.getElementById("confidence-bar");
  const eventTypeEl = document.getElementById("event-type");
  const eventTypeRow = document.getElementById("event-type-row");
  const peopleCountEl = document.getElementById("people-count");
  const peopleCountRow = document.getElementById("people-count-row");
  const analyzeBtn = document.getElementById("analyze-btn");
  const resolveBtn = document.getElementById("resolve-btn");
  const resultContainer = document.getElementById("result-container");

  let lastResult = null;

  // Show last stored result on popup open
  chrome.storage.local.get(["latestIntent", "latestPageTitle"], (data) => {
    if (data.latestIntent) {
      renderIntent(data.latestIntent);
      if (data.latestPageTitle) {
        pageInfoEl.style.display = "block";
        pageTitleDisplay.textContent = data.latestPageTitle;
      }
    }
  });

  // "Analyze Context" button
  analyzeBtn.addEventListener("click", () => {
    setLoading(true);

    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      const activeTab = tabs[0];
      if (!activeTab || !activeTab.id) {
        showStatus("Could not detect active tab.", true);
        setLoading(false);
        return;
      }

      // Skip chrome:// and extension pages
      if (activeTab.url && (activeTab.url.startsWith("chrome://") || activeTab.url.startsWith("chrome-extension://"))) {
        showStatus("Cannot analyze browser internal pages.", true);
        setLoading(false);
        return;
      }

      chrome.scripting
        .executeScript({
          target: { tabId: activeTab.id },
          func: () => {
            function getPageText() {
              const body = document.body;
              if (!body) return "";
              const clone = body.cloneNode(true);
              clone.querySelectorAll("script, style, noscript, iframe, svg, nav, footer, header").forEach(el => el.remove());
              const text = (clone.innerText || clone.textContent || "").replace(/\s+/g, " ").trim();
              return text.slice(0, 2000);
            }
            return {
              title: document.title.trim(),
              url: window.location.href,
              page_text: getPageText(),
            };
          },
        })
        .then((results) => {
          if (!results || !results[0] || !results[0].result) {
            showStatus("Could not read page content.", true);
            setLoading(false);
            return;
          }

          const { title, url, page_text } = results[0].result;

          // Show which page we're analyzing
          pageInfoEl.style.display = "block";
          pageTitleDisplay.textContent = title;
          chrome.storage.local.set({ latestPageTitle: title });

          chrome.runtime.sendMessage(
            { type: "PAGE_CONTEXT", title, url, page_text },
            (response) => {
              setLoading(false);
              if (chrome.runtime.lastError) {
                showStatus("Extension error: " + chrome.runtime.lastError.message, true);
                return;
              }
              if (response && response.success) {
                renderIntent(response.data);
              } else {
                showStatus(response?.error || "Extraction failed. Is the Context Engine running on port 8001?", true);
              }
            }
          );
        })
        .catch((err) => {
          setLoading(false);
          showStatus("Cannot access this page: " + err.message, true);
        });
    });
  });

  // "Resolve with Intent Engine" button
  resolveBtn.addEventListener("click", () => {
    if (!lastResult || lastResult.intent === "unknown") return;

    const parts = [lastResult.intent];
    if (lastResult.entities && lastResult.entities.length > 0) {
      parts.push("with " + lastResult.entities.join(", "));
    }
    if (lastResult.event_type) {
      parts.push("for " + lastResult.event_type.replace("_", " "));
    }
    if (lastResult.people_count) {
      parts.push("for " + lastResult.people_count + " people");
    }
    const query = encodeURIComponent(parts.join(" "));

    // Open the Intent Engine frontend with the intent pre-filled
    chrome.tabs.create({ url: `http://localhost:8000?context_intent=${query}` });
  });

  function renderIntent(data) {
    lastResult = data;
    resultContainer.style.display = "block";
    resolveBtn.style.display = data.intent !== "unknown" ? "block" : "none";
    statusEl.textContent = "";
    statusEl.className = "";

    sourceEl.textContent = data.source || "-";
    intentEl.textContent = data.intent || "-";

    const pct = data.confidence ? Math.round(data.confidence * 100) : 0;
    confidenceTextEl.textContent = pct + "%";
    confidenceBarEl.style.width = pct + "%";

    const colors = {
      recipe: "#10b981", party: "#a855f7", travel: "#3b82f6",
      groceries: "#22c55e", fitness: "#f97316", entertainment: "#ec4899",
      unknown: "#6b7280",
    };
    confidenceBarEl.style.background = colors[data.intent] || "#4f46e5";
    intentEl.style.background = (colors[data.intent] || "#312e81") + "22";
    intentEl.style.color = colors[data.intent] || "#a5b4fc";

    if (data.entities && data.entities.length > 0) {
      entitiesEl.innerHTML = "";
      const list = document.createElement("div");
      list.className = "entities-list";
      data.entities.forEach((e) => {
        const chip = document.createElement("span");
        chip.className = "entity-chip";
        chip.textContent = e;
        list.appendChild(chip);
      });
      entitiesEl.appendChild(list);
    } else {
      entitiesEl.textContent = "none";
    }

    if (data.event_type) {
      eventTypeRow.style.display = "flex";
      eventTypeEl.textContent = data.event_type.replace("_", " ");
    } else {
      eventTypeRow.style.display = "none";
    }

    if (data.people_count) {
      peopleCountRow.style.display = "flex";
      peopleCountEl.textContent = data.people_count;
    } else {
      peopleCountRow.style.display = "none";
    }
  }

  function showStatus(message, isError) {
    statusEl.textContent = message;
    statusEl.className = isError ? "error" : "";
    resultContainer.style.display = "none";
    resolveBtn.style.display = "none";
  }

  function setLoading(isLoading) {
    analyzeBtn.disabled = isLoading;
    analyzeBtn.textContent = isLoading ? "Analyzing..." : "Analyze Context";
    if (isLoading) {
      resultContainer.style.display = "none";
      resolveBtn.style.display = "none";
      statusEl.textContent = "Scanning page and extracting intent...";
      statusEl.className = "";
    }
  }
});
