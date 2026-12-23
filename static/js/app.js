// Small progressive-enhancement helpers. No frameworks, no external requests.
(function () {
  "use strict";

  // Confirm dialogs for destructive actions: <form data-confirm="Are you sure?">
  document.addEventListener("submit", function (event) {
    var form = event.target;
    var message = form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
    }
  });

  // CSRF helper for fetch() calls used from Phase 3 onwards.
  window.tmsPost = function (url, payload) {
    var token = document.querySelector('meta[name="csrf-token"]');
    return fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": token ? token.getAttribute("content") : "",
      },
      body: JSON.stringify(payload || {}),
    });
  };

  // Show/hide the custom security question field.
  document.addEventListener("change", function (event) {
    if (event.target.id !== "security_question") return;
    var wrapper = document.getElementById("custom-question-wrapper");
    if (wrapper) wrapper.hidden = event.target.value !== "__custom__";
  });
})();
