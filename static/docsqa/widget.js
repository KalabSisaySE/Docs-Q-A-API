/*
 * DocsQA embeddable widget. Served at /widget.js together with client.js.
 *
 *   <script src="https://YOUR-APP/widget.js" data-kb="PUBLIC_KEY" async></script>
 *
 * Optional attributes: data-title, data-greeting, data-color (hex),
 * data-position ("right" | "left"), data-open ("true" to start open).
 * Everything renders inside a Shadow DOM so host-page CSS cannot leak in or out.
 */
(function () {
  "use strict";

  var script = document.currentScript || document.querySelector("script[data-kb][src*='widget.js']");
  if (!script || !window.DocsQA) return;
  if (window.DocsQAWidget) return; // already loaded once on this page

  var publicKey = script.getAttribute("data-kb");
  if (!publicKey) {
    console.warn("[DocsQA] Missing data-kb attribute on the widget script tag.");
    return;
  }
  var baseUrl = new URL(script.src, window.location.href).origin;
  var color = /^#[0-9a-f]{3,8}$/i.test(script.getAttribute("data-color") || "") ? script.getAttribute("data-color") : "#4f46e5";
  var side = script.getAttribute("data-position") === "left" ? "left" : "right";
  var title = script.getAttribute("data-title") || "Ask our docs";
  var greeting = script.getAttribute("data-greeting") || "Hi! Ask me anything about our documentation. I'll answer with sources.";

  var css =
    ":host{all:initial}" +
    "*{box-sizing:border-box;font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}" +
    ".bubble{position:fixed;bottom:20px;" + side + ":20px;width:56px;height:56px;border-radius:50%;border:0;cursor:pointer;background:" + color + ";color:#fff;box-shadow:0 10px 25px rgba(15,23,42,.25);display:flex;align-items:center;justify-content:center;z-index:2147483000;transition:transform .15s}" +
    ".bubble:hover{transform:scale(1.06)}" +
    ".bubble svg{width:26px;height:26px}" +
    ".panel{position:fixed;bottom:88px;" + side + ":20px;width:min(380px,calc(100vw - 32px));height:min(560px,calc(100vh - 120px));background:#fff;border-radius:16px;box-shadow:0 20px 50px rgba(15,23,42,.28);display:none;flex-direction:column;overflow:hidden;z-index:2147483000;border:1px solid #e2e8f0}" +
    ".panel.open{display:flex}" +
    ".head{background:" + color + ";color:#fff;padding:14px 16px;display:flex;align-items:center;gap:8px}" +
    ".head h2{font-size:15px;font-weight:600;margin:0;flex:1}" +
    ".head small{display:block;font-size:11px;opacity:.85;font-weight:400}" +
    ".icon-btn{background:rgba(255,255,255,.15);border:0;color:#fff;border-radius:8px;width:30px;height:30px;cursor:pointer;font-size:15px;line-height:1}" +
    ".icon-btn:hover{background:rgba(255,255,255,.28)}" +
    ".msgs{flex:1;overflow-y:auto;padding:14px;background:#f8fafc;display:flex;flex-direction:column;gap:10px}" +
    ".msg{max-width:88%;padding:9px 12px;border-radius:14px;font-size:13.5px;line-height:1.5;color:#0f172a;word-wrap:break-word}" +
    ".msg p{margin:0 0 6px}.msg p:last-child{margin:0}.msg ul,.msg ol{margin:4px 0 6px;padding-left:18px}" +
    ".msg code{background:#eef2ff;padding:1px 4px;border-radius:4px;font-size:12px}" +
    ".msg a{color:" + color + "}" +
    ".user{align-self:flex-end;background:" + color + ";color:#fff;border-bottom-right-radius:4px;white-space:pre-wrap}" +
    ".bot{align-self:flex-start;background:#fff;border:1px solid #e2e8f0;border-bottom-left-radius:4px}" +
    ".err{align-self:stretch;background:#fff1f2;color:#be123c;border:1px solid #fecdd3;font-size:12.5px}" +
    ".cite{display:inline-flex;align-items:center;justify-content:center;min-width:17px;height:17px;padding:0 4px;margin:0 1px;border-radius:5px;border:0;background:#e0e7ff;color:#3730a3;font-size:10.5px;font-weight:700;cursor:pointer;vertical-align:1px}" +
    ".srcs{display:flex;flex-direction:column;gap:6px;margin-top:8px}" +
    ".src{display:block;text-decoration:none;border:1px solid #e2e8f0;border-radius:10px;padding:7px 9px;background:#f8fafc;color:#0f172a;transition:border-color .2s,box-shadow .2s}" +
    ".src:hover{border-color:" + color + "}" +
    ".src.flash{box-shadow:0 0 0 2px " + color + "}" +
    ".src b{font-size:12px;display:flex;gap:6px;align-items:center}" +
    ".src b span{background:" + color + ";color:#fff;border-radius:4px;font-size:10px;padding:1px 5px}" +
    ".src i{display:block;font-style:normal;font-size:11px;color:" + color + ";white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}" +
    ".src em{display:block;font-style:normal;font-size:11.5px;color:#475569;margin-top:3px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}" +
    "form{display:flex;gap:8px;padding:10px;border-top:1px solid #e2e8f0;background:#fff}" +
    "textarea{flex:1;resize:none;border:1px solid #cbd5e1;border-radius:10px;padding:9px 10px;font-size:13.5px;max-height:100px;outline:none;color:#0f172a}" +
    "textarea:focus{border-color:" + color + ";box-shadow:0 0 0 3px rgba(79,70,229,.15)}" +
    "button.send{background:" + color + ";color:#fff;border:0;border-radius:10px;padding:0 14px;font-weight:600;cursor:pointer;font-size:13px}" +
    "button.send:disabled{opacity:.5;cursor:default}" +
    ".foot{font-size:10.5px;color:#94a3b8;text-align:center;padding:0 0 8px;background:#fff}" +
    ".foot a{color:#94a3b8}" +
    ".typing{display:inline-flex;gap:3px}.typing span{width:6px;height:6px;border-radius:50%;background:#94a3b8;animation:b 1s infinite}" +
    ".typing span:nth-child(2){animation-delay:.15s}.typing span:nth-child(3){animation-delay:.3s}" +
    "@keyframes b{0%,80%,100%{opacity:.3;transform:translateY(0)}40%{opacity:1;transform:translateY(-3px)}}";

  var host = document.createElement("div");
  host.id = "docsqa-widget";
  var shadow = host.attachShadow({ mode: "open" });
  shadow.innerHTML =
    "<style>" + css + "</style>" +
    '<button class="bubble" aria-label="Open chat" title="' + DocsQA.escapeHtml(title) + '">' +
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>' +
    "</button>" +
    '<section class="panel" role="dialog" aria-label="' + DocsQA.escapeHtml(title) + '">' +
    '<div class="head"><h2>' + DocsQA.escapeHtml(title) + '<small class="status">Connecting…</small></h2>' +
    '<button class="icon-btn reset" title="New conversation" aria-label="New conversation">&#8635;</button>' +
    '<button class="icon-btn close" title="Close" aria-label="Close">&#10005;</button></div>' +
    '<div class="msgs" aria-live="polite"></div>' +
    '<form><textarea rows="1" placeholder="Ask a question…" aria-label="Your question" maxlength="1000"></textarea><button class="send" type="submit">Send</button></form>' +
    '<div class="foot">Answers come from this site\'s documents &middot; <a href="' + baseUrl + '" target="_blank" rel="noopener">DocsQA</a></div>' +
    "</section>";

  var bubble = shadow.querySelector(".bubble");
  var panel = shadow.querySelector(".panel");
  var msgs = shadow.querySelector(".msgs");
  var formEl = shadow.querySelector("form");
  var input = shadow.querySelector("textarea");
  var send = shadow.querySelector(".send");
  var statusEl = shadow.querySelector(".status");
  var client = null;
  var current = null;
  var busy = false;

  function addGreeting() {
    var el = document.createElement("div");
    el.className = "msg bot";
    el.textContent = greeting;
    msgs.appendChild(el);
  }

  function ensureClient() {
    if (client) return;
    client = new DocsQA.Client({
      baseUrl: baseUrl,
      publicKey: publicKey,
      onStatus: function (status) {
        statusEl.textContent = { connecting: "Connecting…", open: "Online · answers cite sources", closed: "Reconnecting…", unavailable: "Unavailable on this site" }[status] || status;
      },
      onEvent: onEvent,
    });
    client.connect();
  }

  function open() {
    panel.classList.add("open");
    bubble.setAttribute("aria-label", "Close chat");
    ensureClient();
    input.focus();
  }
  function close() {
    panel.classList.remove("open");
    bubble.setAttribute("aria-label", "Open chat");
  }

  function scroll() { msgs.scrollTop = msgs.scrollHeight; }

  function setBusy(value) { busy = value; send.disabled = value; }

  function render(entry) {
    entry.frame = 0;
    entry.body.innerHTML = DocsQA.renderAnswer(entry.text, { sources: entry.map, citeClass: "cite" }) || '<span class="typing"><span></span><span></span><span></span></span>';
    scroll();
  }

  function onEvent(event) {
    if (event.type === "start") {
      var el = document.createElement("div");
      el.className = "msg bot";
      el.innerHTML = '<div class="body"><span class="typing"><span></span><span></span><span></span></span></div><div class="srcs"></div>';
      msgs.appendChild(el);
      current = { el: el, body: el.querySelector(".body"), srcs: el.querySelector(".srcs"), text: "", map: null, frame: 0 };
      scroll();
    } else if (event.type === "token" && current) {
      current.text += event.text;
      if (!current.frame) {
        var entry = current;
        current.frame = requestAnimationFrame(function () { render(entry); });
      }
    } else if (event.type === "sources" && current) {
      current.map = {};
      current.srcs.innerHTML = (event.sources || [])
        .map(function (s) {
          current.map[s.number] = s;
          var href = s.url ? (s.url.charAt(0) === "/" ? baseUrl + s.url : s.url) : "";
          var tag = href ? "a" : "div";
          return "<" + tag + ' class="src" data-source="' + s.number + '"' + (href ? ' href="' + DocsQA.escapeHtml(href) + '" target="_blank" rel="noopener noreferrer"' : "") + ">" +
            "<b><span>" + s.number + "</span>" + DocsQA.escapeHtml(s.doc_name) + "</b>" +
            (s.location ? "<i>" + DocsQA.escapeHtml(s.location) + "</i>" : "") +
            "<em>" + DocsQA.escapeHtml(s.snippet) + "</em></" + tag + ">";
        })
        .join("");
    } else if (event.type === "end") {
      if (current) {
        if (event.answer) current.text = event.answer;
        if (!current.map) current.map = {};
        render(current);
      }
      current = null;
      setBusy(false);
    } else if (event.type === "error") {
      if (current && !current.text) current.el.remove();
      current = null;
      setBusy(false);
      var err = document.createElement("div");
      err.className = "msg err";
      err.textContent = event.message || "Something went wrong.";
      msgs.appendChild(err);
      scroll();
    } else if (event.type === "reset") {
      msgs.innerHTML = "";
      addGreeting();
    }
  }

  bubble.addEventListener("click", function () {
    panel.classList.contains("open") ? close() : open();
  });
  shadow.querySelector(".close").addEventListener("click", close);
  shadow.querySelector(".reset").addEventListener("click", function () {
    if (!busy && client) client.reset();
  });

  formEl.addEventListener("submit", function (e) {
    e.preventDefault();
    var question = input.value.trim();
    if (!question || busy) return;
    input.value = "";
    var el = document.createElement("div");
    el.className = "msg user";
    el.textContent = question;
    msgs.appendChild(el);
    scroll();
    setBusy(true);
    ensureClient();
    client.ask(question);
  });
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      formEl.requestSubmit();
    }
  });

  msgs.addEventListener("click", function (e) {
    var cite = e.target.closest("[data-cite]");
    if (!cite) return;
    var card = cite.closest(".msg").querySelector('[data-source="' + cite.getAttribute("data-cite") + '"]');
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    card.classList.add("flash");
    setTimeout(function () { card.classList.remove("flash"); }, 1500);
  });

  addGreeting();

  function mount() {
    document.body.appendChild(host);
    if (script.getAttribute("data-open") === "true") open();
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);

  window.DocsQAWidget = { open: open, close: close };
})();
