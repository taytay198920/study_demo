/* Inline result saving: one POST per change, optimistic-lock aware. */
(function () {
  "use strict";

  var stateEl = document.getElementById("save-state");

  function setState(text, kind) {
    if (!stateEl) return;
    stateEl.textContent = text || "";
    stateEl.style.color = kind === "danger" ? "var(--fail)" : (kind === "ok" ? "var(--pass)" : "var(--text-muted)");
  }

  function updateSummary(summary) {
    if (!summary) return;
    document.querySelectorAll("[data-sum]").forEach(function (el) {
      var key = el.getAttribute("data-sum");
      if (summary[key] !== undefined) el.textContent = summary[key];
    });
  }

  function rowOf(select) {
    return select.closest("tr");
  }

  async function save(select) {
    var row = rowOf(select);
    var notesEl = row.querySelector(".js-notes");
    var notes = notesEl ? notesEl.value.trim() : "";
    var result = select.value;

    if (result === "fail" && !notes) {
      setState("Fail requires notes - describe the failure first.", "danger");
      if (notesEl) notesEl.focus();
      return;
    }

    var payload = { result: result, notes: notes, version: Number(select.dataset.version) };
    select.disabled = true;
    setState("Saving…");

    try {
      var resp = await fetch(select.dataset.url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": window.TSM_CSRF || "",
          "X-Requested-With": "fetch"
        },
        body: JSON.stringify(payload)
      });
      var data = await resp.json().catch(function () { return {}; });

      if (!resp.ok || !data.ok) {
        if (resp.status === 409) {
          setState("Conflict: someone else saved this case. Reloading…", "danger");
          setTimeout(function () { window.location.reload(); }, 900);
          return;
        }
        setState(data.error || ("Request failed (HTTP " + resp.status + ")"), "danger");
        return;
      }

      select.dataset.version = data.version;
      var saved = row.querySelector(".js-saved");
      if (saved) saved.textContent = data.executed_at || "—";
      row.classList.remove("saved-flash");
      void row.offsetWidth;
      row.classList.add("saved-flash");
      updateSummary(data.summary);
      setState("Saved at " + (data.executed_at || "now"), "ok");
    } catch (err) {
      setState("Network error: " + err, "danger");
    } finally {
      select.disabled = false;
    }
  }

  document.addEventListener("change", function (event) {
    var select = event.target.closest("select.js-result");
    if (select) { save(select); return; }
    var notes = event.target.closest("input.js-notes");
    if (notes) {
      var row = notes.closest("tr");
      var rowSelect = row.querySelector("select.js-result");
      if (rowSelect && rowSelect.value) save(rowSelect);
    }
  });
})();
