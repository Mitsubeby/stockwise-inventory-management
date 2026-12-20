if (window.lucide) lucide.createIcons();

function enableLiveFilters(form) {
  const results = document.getElementById("filter-results");
  const summary = document.getElementById("filter-summary");
  const active = document.getElementById("filter-active");
  const start = form.elements.mula;
  const end = form.elements.akhir;
  let lastStart = start?.value;
  let timer;
  let pending;

  function matchDates(changed) {
    // Pick a day with Dari, then extend the range with Hingga.
    if (changed === start && start.value) {
      if (end.value === lastStart || (end.value && end.value < start.value)) {
        end.value = start.value;
      }
    } else if (changed === end && end.value && start.value > end.value) {
      start.value = end.value;
    }
    lastStart = start.value;
  }

  async function update(signal) {
    const url = new URL(form.action);
    url.search = "";
    for (const [key, value] of new FormData(form)) {
      if (value.trim()) url.searchParams.set(key, value.trim());
    }
    results.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, {signal});
      const html = await response.text();
      if (signal.aborted) return;
      const page = new DOMParser().parseFromString(html, "text/html");
      const next = page.getElementById("filter-results");
      if (!response.ok || !next) {
        window.location.assign(response.url);
        return;
      }

      // Keep the form in place so typing and mobile filter controls stay active.
      const chart = results.querySelector("#movement-chart");
      if (chart && window.Chart) Chart.getChart(chart)?.destroy();
      results.replaceChildren(...next.childNodes);
      if (summary) summary.replaceChildren(...page.getElementById("filter-summary").childNodes);
      if (active) active.hidden = !url.search;
      window.history.replaceState(null, "", url);
      if (window.lucide) lucide.createIcons();
      renderMovementChart();
    } catch (error) {
      if (!signal.aborted) window.location.assign(url);
    } finally {
      if (!signal.aborted) results.removeAttribute("aria-busy");
    }
  }

  function schedule(delay = 0) {
    clearTimeout(timer);
    pending?.abort();
    results.removeAttribute("aria-busy");
    if (!form.checkValidity()) return;
    pending = new AbortController();
    timer = setTimeout(() => update(pending.signal), delay);
  }

  form.addEventListener("input", event => {
    if (event.target.name === "q" && !event.isComposing) schedule(250);
  });
  form.addEventListener("change", event => {
    if (event.target.name === "q") return;
    if (event.target.type === "date" && event.target.validity.valid) matchDates(event.target);
    schedule();
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    schedule();
  });
}

document.querySelectorAll("form.filters").forEach(enableLiveFilters);

const filtersToggle = document.getElementById("toggle-filters");
if (filtersToggle) {
  const filters = document.getElementById("history-filters");
  filters.classList.add("collapsible");
  filtersToggle.addEventListener("click", () => {
    const visible = filters.classList.toggle("expanded");
    filtersToggle.setAttribute("aria-expanded", String(visible));
  });
}

const menu = document.getElementById("menu");
if (menu) {
  const sidebar = document.getElementById("sidebar");
  function openMenu(open) {
    sidebar.classList.toggle("open", open);
    menu.setAttribute("aria-expanded", String(open));
  }
  menu.addEventListener("click", () => openMenu(!sidebar.classList.contains("open")));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") openMenu(false);
  });
}

const reveal = document.getElementById("reveal");
if (reveal) {
  const password = document.getElementById("password");
  reveal.addEventListener("click", () => {
    const visible = password.type === "password";
    password.type = visible ? "text" : "password";
    reveal.setAttribute("aria-pressed", String(visible));
    reveal.setAttribute("aria-label", visible ? "Sembunyikan kata laluan" : "Tunjuk kata laluan");
  });
}

const movementForm = document.getElementById("movement-form");
if (movementForm) {
  const product = document.getElementById("product");
  const quantity = document.getElementById("quantity");
  const incoming = document.querySelector(".balance").dataset.mode === "IN";
  function preview() {
    const item = product.selectedOptions[0].dataset;
    const stock = Number(item.stock);
    const amount = quantity.valueAsNumber;
    const result = incoming ? stock + amount : stock - amount;
    const valid = product.value && Number.isInteger(amount) && amount > 0;
    const limit = Number(quantity.dataset.remaining || 4294967295);
    quantity.max = incoming ? Math.min(limit, 4294967295 - (stock || 0)) : stock || 0;
    document.getElementById("current-sku").textContent = item.sku || "—";
    document.getElementById("available").textContent = item.stock || "—";
    document.getElementById("threshold").textContent = item.level || "—";
    const remaining = result < 0 ? "Stok tidak cukup" :
      amount > limit ? "Melebihi baki pesanan" :
      result > 4294967295 ? "Melebihi had" : result + " unit";
    document.getElementById("after").textContent = valid ? remaining : "—";
    const summary = item.name + " · " + item.stock + " unit";
    document.getElementById("mobile-preview").textContent =
      product.value ? summary + (valid ? " → " + remaining : "") : "";
  }
  movementForm.addEventListener("input", preview);
  window.addEventListener("pageshow", preview);
  preview();
}

function renderMovementChart() {
  const chart = document.getElementById("movement-chart");
  if (!chart || !window.Chart) return;
  const records = JSON.parse(chart.dataset.records);
  Chart.defaults.font.family = '"DM Sans", sans-serif';
  new Chart(chart, {
    type: "bar",
    data: {
      labels: records.map(row => row.month),
      datasets: [
        {label: "Masuk", data: records.map(row => Number(row.incoming)), backgroundColor: "#314d99"},
        {label: "Keluar", data: records.map(row => Number(row.outgoing)), backgroundColor: "#ee783c"}
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      datasets: {bar: {maxBarThickness: 44, borderRadius: 4}},
      plugins: {legend: {display: false}},
      interaction: {mode: "index", intersect: false},
      scales: {
        x: {grid: {display: false}, border: {display: false}},
        y: {beginAtZero: true, ticks: {precision: 0, maxTicksLimit: 5}, border: {display: false}, grid: {color: "#e8eaf0"}}
      }
    }
  });
}

renderMovementChart();
