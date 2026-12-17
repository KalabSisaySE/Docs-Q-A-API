/*
 * DocsQA browser client: WebSocket protocol + safe answer rendering.
 * Shared by the full chat page and the embeddable widget (served as /widget.js,
 * which is this file followed by widget.js).
 */
(function (global) {
  "use strict";

  var DocsQA = global.DocsQA || {};

  // ---------------------------------------------------------------- rendering

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var CITATION_RE = /\[(\d+(?:\s*[,\u2013-]\s*\d+)*)\]/g;

  function citationNumbers(group) {
    var out = [];
    group.split(/\s*,\s*/).forEach(function (part) {
      var range = part.split(/\s*[\u2013-]\s*/);
      if (range.length === 2) {
        var lo = parseInt(range[0], 10), hi = parseInt(range[1], 10);
        for (var n = lo; n <= hi && n - lo < 20; n++) out.push(n);
      } else {
        out.push(parseInt(part, 10));
      }
    });
    return out;
  }

  function renderInline(text, options) {
    var html = escapeHtml(text);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function (_, label, url) {
      return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + "</a>";
    });
    html = html.replace(CITATION_RE, function (match, group) {
      var known = options.sources;
      return citationNumbers(group)
        .map(function (n) {
          if (known && !known[n]) return "";
          var cls = options.citeClass || "dq-cite";
          return '<button type="button" class="' + cls + '" data-cite="' + n + '" title="Source ' + n + '">' + n + "</button>";
        })
        .join("");
    });
    return html;
  }

  /**
   * Minimal, XSS-safe markdown: paragraphs, line breaks, bullet and numbered
   * lists, headings, bold, inline code, http(s) links and [n] citations.
   * `options.sources` (map of number -> source) limits citations to known ones.
   */
  function renderAnswer(text, options) {
    options = options || {};
    var lines = String(text || "").replace(/\r/g, "").split("\n");
    var html = [];
    var listType = null;
    var paragraph = [];

    function flushParagraph() {
      if (paragraph.length) {
        html.push("<p>" + paragraph.map(function (l) { return renderInline(l, options); }).join("<br>") + "</p>");
        paragraph = [];
      }
    }
    function closeList() {
      if (listType) { html.push("</" + listType + ">"); listType = null; }
    }

    lines.forEach(function (line) {
      var trimmed = line.trim();
      var bullet = /^[-*\u2022]\s+(.*)$/.exec(trimmed);
      var numbered = /^\d+[.)]\s+(.*)$/.exec(trimmed);
      var heading = /^#{1,6}\s+(.*)$/.exec(trimmed);
      if (!trimmed) { flushParagraph(); closeList(); return; }
      if (bullet || numbered) {
        flushParagraph();
        var type = bullet ? "ul" : "ol";
        if (listType !== type) { closeList(); html.push("<" + type + ">"); listType = type; }
        html.push("<li>" + renderInline((bullet || numbered)[1], options) + "</li>");
        return;
      }
      closeList();
      if (heading) { flushParagraph(); html.push("<p><strong>" + renderInline(heading[1], options) + "</strong></p>"); return; }
      paragraph.push(trimmed);
    });
    flushParagraph();
    closeList();
    return html.join("");
  }

  // ---------------------------------------------------------------- transport

  function randomId() {
    if (global.crypto && global.crypto.randomUUID) return global.crypto.randomUUID().replace(/-/g, "");
    return (Date.now().toString(36) + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2)).slice(0, 32);
  }

  function sessionIdFor(publicKey) {
    var key = "docsqa-session-" + publicKey;
    try {
      var existing = global.sessionStorage.getItem(key);
      if (existing) return existing;
      var created = randomId();
      global.sessionStorage.setItem(key, created);
      return created;
    } catch (e) {
      return randomId();
    }
  }

  /**
   * new DocsQA.Client({baseUrl, publicKey, onEvent(event), onStatus(status)})
   * status is one of "connecting" | "open" | "closed" | "unavailable".
   */
  function Client(options) {
    this.baseUrl = (options.baseUrl || global.location.origin).replace(/\/$/, "");
    this.publicKey = options.publicKey;
    this.onEvent = options.onEvent || function () {};
    this.onStatus = options.onStatus || function () {};
    this.sessionId = sessionIdFor(this.publicKey);
    this.queue = [];
    this.attempts = 0;
    this.socket = null;
    this.stopped = false;
  }

  Client.prototype.url = function () {
    return this.baseUrl.replace(/^http/, "ws") + "/ws/chat/" + encodeURIComponent(this.publicKey) + "/";
  };

  Client.prototype.connect = function () {
    var self = this;
    if (self.socket && (self.socket.readyState === 0 || self.socket.readyState === 1)) return;
    self.onStatus("connecting");
    var socket = new WebSocket(self.url());
    self.socket = socket;
    socket.onopen = function () {
      self.attempts = 0;
      self.onStatus("open");
      while (self.queue.length) socket.send(self.queue.shift());
    };
    socket.onmessage = function (message) {
      try { self.onEvent(JSON.parse(message.data)); } catch (e) { /* ignore malformed frames */ }
    };
    socket.onclose = function (event) {
      if (event.code === 4404 || event.code === 4403) {
        self.stopped = true;
        self.onStatus("unavailable");
        return;
      }
      self.onStatus("closed");
      if (self.stopped) return;
      var delay = Math.min(1000 * Math.pow(2, self.attempts++), 15000);
      setTimeout(function () { self.connect(); }, delay);
    };
  };

  Client.prototype.send = function (payload) {
    var data = JSON.stringify(payload);
    if (this.socket && this.socket.readyState === 1) this.socket.send(data);
    else { this.queue.push(data); this.connect(); }
  };

  Client.prototype.ask = function (question) {
    this.send({ type: "question", message: question, session_id: this.sessionId });
  };

  Client.prototype.reset = function () {
    this.send({ type: "reset", session_id: this.sessionId });
  };

  Client.prototype.close = function () {
    this.stopped = true;
    if (this.socket) this.socket.close();
  };

  DocsQA.Client = Client;
  DocsQA.renderAnswer = renderAnswer;
  DocsQA.escapeHtml = escapeHtml;
  global.DocsQA = DocsQA;
})(window);
