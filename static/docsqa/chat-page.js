/* Full-page chat UI. Expects the markup in templates chat/chat.html. */
(function () {
  "use strict";

  var root = document.getElementById("chat-app");
  if (!root) return;

  var messages = document.getElementById("messages");
  var form = document.getElementById("chat-form");
  var input = document.getElementById("chat-input");
  var sendButton = document.getElementById("chat-send");
  var statusDot = document.getElementById("chat-status-dot");
  var statusText = document.getElementById("chat-status-text");
  var resetButton = document.getElementById("chat-reset");
  var emptyState = document.getElementById("chat-empty");

  var current = null; // the answer being streamed
  var busy = false;

  var client = new DocsQA.Client({
    publicKey: root.dataset.publicKey,
    onStatus: setStatus,
    onEvent: handleEvent,
  });
  client.connect();

  function setStatus(status) {
    var labels = { connecting: "Connecting…", open: "Connected", closed: "Reconnecting…", unavailable: "Unavailable" };
    var colors = { connecting: "bg-amber-400", open: "bg-emerald-500", closed: "bg-amber-400", unavailable: "bg-rose-500" };
    statusText.textContent = labels[status] || status;
    statusDot.className = "inline-block h-2 w-2 rounded-full " + (colors[status] || "bg-slate-400");
  }

  function setBusy(value) {
    busy = value;
    sendButton.disabled = value;
    sendButton.classList.toggle("opacity-50", value);
  }

  function scrollToBottom() {
    messages.scrollTop = messages.scrollHeight;
  }

  function addUserMessage(text) {
    if (emptyState) emptyState.remove();
    var wrap = document.createElement("div");
    wrap.className = "flex justify-end";
    wrap.innerHTML =
      '<div class="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-sm whitespace-pre-wrap"></div>';
    wrap.firstChild.textContent = text;
    messages.appendChild(wrap);
    scrollToBottom();
  }

  function addAssistantMessage() {
    var wrap = document.createElement("div");
    wrap.className = "flex gap-3";
    wrap.innerHTML =
      '<div class="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-700">AI</div>' +
      '<div class="min-w-0 flex-1">' +
      '  <div class="answer prose-answer rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 shadow-sm">' +
      '    <span class="typing"><span></span><span></span><span></span></span>' +
      "  </div>" +
      '  <div class="sources mt-2 grid gap-2 sm:grid-cols-2"></div>' +
      "</div>";
    messages.appendChild(wrap);
    scrollToBottom();
    return { el: wrap, answer: wrap.querySelector(".answer"), sources: wrap.querySelector(".sources"), text: "", map: null, frame: 0 };
  }

  function render(entry) {
    entry.frame = 0;
    entry.answer.innerHTML = DocsQA.renderAnswer(entry.text, { sources: entry.map, citeClass: "cite" }) || '<span class="typing"><span></span><span></span><span></span></span>';
    scrollToBottom();
  }

  function scheduleRender(entry) {
    if (!entry.frame) entry.frame = requestAnimationFrame(function () { render(entry); });
  }

  function renderSources(entry, sources) {
    entry.map = {};
    sources.forEach(function (s) { entry.map[s.number] = s; });
    entry.sources.innerHTML = sources
      .map(function (s) {
        var href = s.url ? ' href="' + DocsQA.escapeHtml(s.url) + '" target="_blank" rel="noopener noreferrer"' : "";
        var tag = s.url ? "a" : "div";
        return (
          "<" + tag + href + ' data-source="' + s.number + '" class="source-card group block rounded-xl border border-slate-200 bg-slate-50 p-3 transition hover:border-indigo-300 hover:bg-white">' +
          '<div class="flex items-center gap-2 text-xs font-medium text-slate-900">' +
          '<span class="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-indigo-600 text-[11px] font-semibold text-white">' + s.number + "</span>" +
          '<span class="truncate">' + DocsQA.escapeHtml(s.doc_name) + "</span></div>" +
          (s.location ? '<div class="mt-1 truncate text-[11px] text-indigo-600 group-hover:underline">' + DocsQA.escapeHtml(s.location) + "</div>" : "") +
          '<p class="mt-1.5 line-clamp-3 text-xs leading-relaxed text-slate-600">' + DocsQA.escapeHtml(s.snippet) + "</p>" +
          "</" + tag + ">"
        );
      })
      .join("");
  }

  function showError(message) {
    var wrap = document.createElement("div");
    wrap.className = "rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700";
    wrap.textContent = message;
    messages.appendChild(wrap);
    scrollToBottom();
  }

  function handleEvent(event) {
    switch (event.type) {
      case "start":
        current = addAssistantMessage();
        break;
      case "token":
        if (!current) return;
        current.text += event.text;
        scheduleRender(current);
        break;
      case "sources":
        if (!current) return;
        renderSources(current, event.sources || []);
        break;
      case "end":
        if (current) {
          if (event.answer) current.text = event.answer;
          if (!current.map) current.map = {};
          render(current);
        }
        current = null;
        setBusy(false);
        input.focus();
        break;
      case "error":
        if (current && !current.text) current.el.remove();
        current = null;
        setBusy(false);
        showError(event.message || "Something went wrong.");
        break;
      case "reset":
        messages.innerHTML = "";
        break;
    }
  }

  function ask(question) {
    question = question.trim();
    if (!question || busy) return;
    addUserMessage(question);
    setBusy(true);
    client.ask(question);
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var value = input.value;
    input.value = "";
    autosize();
    ask(value);
  });

  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  function autosize() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
  }
  input.addEventListener("input", autosize);

  document.querySelectorAll("[data-suggestion]").forEach(function (button) {
    button.addEventListener("click", function () { ask(button.dataset.suggestion); });
  });

  if (resetButton) {
    resetButton.addEventListener("click", function () {
      if (busy) return;
      client.reset();
    });
  }

  // Clicking a [n] citation highlights and scrolls to its source card.
  messages.addEventListener("click", function (e) {
    var cite = e.target.closest("[data-cite]");
    if (!cite) return;
    var message = cite.closest(".flex.gap-3");
    var card = message && message.querySelector('[data-source="' + cite.dataset.cite + '"]');
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    card.classList.add("ring-2", "ring-indigo-400");
    setTimeout(function () { card.classList.remove("ring-2", "ring-indigo-400"); }, 1600);
  });
})();
