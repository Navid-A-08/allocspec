(function () {
  const policyEl = document.getElementById("policy");
  const chipsEl = document.getElementById("chips");
  const compileBtn = document.getElementById("compile");
  const resultEl = document.getElementById("result");
  const technicalEl = document.getElementById("technical");
  const technicalJson = document.getElementById("technical-json");
  const disclaimerEl = document.getElementById("disclaimer");

  let activeSpecId = null;

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function setDisclaimer(text) {
    disclaimerEl.textContent = text;
  }

  function renderUniverse(universe) {
    const lead = document.getElementById("universe-lead");
    const groupsEl = document.getElementById("universe-groups");
    const caption = document.getElementById("universe-caption");
    lead.innerHTML =
      '<span class="universe-id">' + escapeHtml(universe.universe_id) + "</span>" +
      '<span class="universe-count">' +
        escapeHtml(String(universe.equity_count) + " fictional equities plus CASH.") +
      "</span>";
    caption.textContent = universe.caption;
    groupsEl.innerHTML = "";
    universe.groups.forEach(function (group) {
      const block = document.createElement("div");
      const isCash = group.group_id === "cash";
      block.className = "universe-group" + (isCash ? " cash-group" : "");
      const heading = document.createElement("h3");
      heading.textContent = isCash ? "CASH" : group.display_name;
      block.appendChild(heading);
      if (!isCash) {
        const list = document.createElement("ul");
        group.members.forEach(function (member) {
          const item = document.createElement("li");
          item.textContent = member.asset_id;
          list.appendChild(item);
        });
        block.appendChild(list);
      }
      groupsEl.appendChild(block);
    });
  }

  function renderChips(examples) {
    chipsEl.innerHTML = "";
    examples.forEach(function (example) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "chip";
      button.setAttribute("role", "listitem");
      button.dataset.specId = example.spec_id;
      button.dataset.outcome = example.outcome;
      button.dataset.specText = example.spec_text;
      button.title = example.spec_text;
      button.textContent = example.label;
      button.addEventListener("click", function () {
        setActiveChip(example.spec_id);
        policyEl.value = example.spec_text;
        compilePolicy();
      });
      chipsEl.appendChild(button);
    });
  }

  function setActiveChip(specId) {
    activeSpecId = specId;
    Array.prototype.forEach.call(chipsEl.querySelectorAll(".chip"), function (chip) {
      chip.classList.toggle("is-active", chip.dataset.specId === specId);
    });
  }

  function listBlock(title, items) {
    if (!items || !items.length) return "";
    const lis = items.map(function (item) {
      return "<li>" + escapeHtml(item) + "</li>";
    }).join("");
    return (
      '<div class="block">' +
        '<h3 class="block-label">' + escapeHtml(title) + "</h3>" +
        '<ul class="plain-list">' + lis + "</ul>" +
      "</div>"
    );
  }

  function weightsBlock(weights) {
    if (!weights || !weights.length) return "";
    const max = Math.max.apply(null, weights.map(function (row) { return row.weight; }));
    const rows = weights.map(function (row) {
      const width = max > 0 ? (row.weight / max) * 100 : 0;
      return (
        '<li class="weight-row">' +
          '<span class="weight-name">' + escapeHtml(row.asset_id) + "</span>" +
          '<span class="weight-track"><span class="weight-fill" style="width:' + width + '%"></span></span>' +
          '<span class="weight-pct">' + escapeHtml(row.percent_label) + "</span>" +
        "</li>"
      );
    }).join("");
    return (
      '<div class="block">' +
        '<h3 class="block-label">Weights</h3>' +
        '<ul class="weights">' + rows + "</ul>" +
      "</div>"
    );
  }

  function renderResult(payload) {
    const presentation = payload.presentation;
    const outcome = presentation.outcome;
    let html = '<p class="outcome" data-outcome="' + escapeHtml(outcome) + '">' +
      escapeHtml(presentation.outcome_label) + "</p>";
    html += '<div class="copy"><p>' + escapeHtml(presentation.headline) + "</p>";
    html += "<p>" + escapeHtml(presentation.why) + "</p></div>";

    const left = listBlock("Constraints", presentation.constraints);
    const right = outcome === "ok" ? weightsBlock(presentation.weights) : "";
    if (left || right) {
      html += '<div class="panels">' + left + right + "</div>";
    }
    if (outcome === "ok" && presentation.bindings && presentation.bindings.length) {
      html += '<div class="bindings">' + listBlock("Binding constraints", presentation.bindings) + "</div>";
    }

    resultEl.hidden = false;
    resultEl.classList.remove("is-entering", "is-empty");
    resultEl.dataset.outcome = outcome;
    resultEl.innerHTML = html;
    void resultEl.offsetWidth;
    resultEl.classList.add("is-entering");

    technicalEl.hidden = false;
    technicalJson.textContent = JSON.stringify(payload.result, null, 2);

    const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const preview = document.documentElement.classList.contains("preview");
    if (!reduceMotion && !preview) {
      requestAnimationFrame(function () {
        Array.prototype.forEach.call(resultEl.querySelectorAll(".weight-fill"), function (fill) {
          fill.classList.add("is-animating");
        });
      });
    }

  }

  function renderError(message) {
    resultEl.hidden = false;
    resultEl.classList.remove("is-entering", "is-empty");
    delete resultEl.dataset.outcome;
    resultEl.innerHTML = '<p class="error">' + escapeHtml(message) + "</p>";
    technicalEl.hidden = true;
  }

  async function compilePolicy() {
    const text = policyEl.value.trim();
    if (!text) {
      policyEl.focus();
      return;
    }
    const matching = Array.prototype.find.call(chipsEl.querySelectorAll(".chip"), function (chip) {
      return chip.dataset.specText === text;
    });
    setActiveChip(matching ? matching.dataset.specId : null);

    compileBtn.disabled = true;
    try {
      const response = await fetch("/api/compile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ policy: text }),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.detail || "The compiler could not run that policy.");
      }
      renderResult(payload);
    } catch (err) {
      renderError(err && err.message ? err.message : "The compiler could not run that policy.");
    } finally {
      compileBtn.disabled = false;
    }
  }

  compileBtn.addEventListener("click", compilePolicy);
  policyEl.addEventListener("keydown", function (event) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      compilePolicy();
    }
  });
  policyEl.addEventListener("input", function () {
    if (activeSpecId) {
      const chip = chipsEl.querySelector('.chip[data-spec-id="' + activeSpecId + '"]');
      if (!chip || chip.dataset.specText !== policyEl.value.trim()) {
        setActiveChip(null);
      }
    }
  });

  fetch("/api/meta")
    .then(function (response) { return response.json(); })
    .then(function (meta) {
      renderChips(meta.examples);
      renderUniverse(meta.universe);
      setDisclaimer(meta.disclaimer);
      const params = new URLSearchParams(window.location.search);
      const exampleId = params.get("example");
      const preset = params.get("policy");
      if (exampleId) {
        const chip = chipsEl.querySelector('.chip[data-spec-id="' + exampleId + '"]');
        if (chip) {
          setActiveChip(exampleId);
          policyEl.value = chip.dataset.specText;
          compilePolicy();
          return;
        }
      }
      if (preset) {
        policyEl.value = preset;
        compilePolicy();
      }
    })
    .catch(function () {
      setDisclaimer("Not investment advice. The local demo could not load its reference data.");
    });
})();
