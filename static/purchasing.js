// Totals are previews. Flask checks every line against the approved request.
(() => {
  function cents(value) {
    const [whole, fraction = ""] = value.split(".");
    return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
  }
  function rm(amount) {
    return "RM" + (amount / 100n).toLocaleString("en-MY") + "." + String(amount % 100n).padStart(2, "0");
  }

  function enableBulk(form) {
    const inputs = Array.from(form.querySelectorAll("[data-sku]"));
    const lookup = new Map(inputs.map(i => [i.dataset.sku.toUpperCase(), i]));
    const prices = inputs.some(i => i.hasAttribute("data-qty"));
    const valid = prices ? /^\d{1,10}(\.\d{1,2})?$/ : /^\d{1,10}$/;
    const search = form.querySelector("[data-find]");
    const feedback = form.querySelector("[data-feedback]");
    const paste = form.querySelector("[data-paste]");
    function refresh() {
      let count = 0, total = 0n;
      for (const input of inputs) {
        const active = valid.test(input.value) && input.validity.valid;
        if (active) count++;
        if (!prices) {
          if (active) total += BigInt(input.value);
          continue;
        }
        const amount = active ? BigInt(input.dataset.qty) * cents(input.value) : 0n;
        input.closest("tr").querySelector("[data-subtotal]").textContent = active ? rm(amount) : "—";
        total += amount;
      }
      form.querySelector("[data-count]").textContent = count + " produk · " +
        (prices ? rm(total) : total.toLocaleString("en-MY") + " unit");
    }
    function findRows() {
      const query = search.value.trim().toLowerCase();
      for (const row of form.querySelectorAll("[data-product]")) {
        row.hidden = !row.dataset.product.toLowerCase().includes(query);
      }
    }
    search?.addEventListener("input", findRows);
    form.addEventListener("input", e => {
      if (e.target.matches("[data-sku]")) refresh();
    });
    function importRows(text) {
      const values = new Map();
      const rows = text.trim().split(/\r?\n/);
      for (const [index, row] of rows.entries()) {
        if (!row.trim()) continue;
        const cells = row.split(/[\t,;]/).map(v => v.trim().replace(/^"([^"]*)"$/, "$1").trim());
        const sku = cells[0].toUpperCase();
        if (index === 0 && sku === "SKU" && cells.length === 2) continue;
        const value = cells[1];
        const input = lookup.get(sku);
        if (cells.length !== 2 || !input || values.has(input) || !valid.test(value) ||
            Number(value) <= 0 || (!prices && Number(value) > Number(input.max))) {
          feedback.textContent = "Semak baris " + (index + 1) +
            ". Guna SKU dalam senarai sekali sahaja dan satu nilai positif. Tiada baris diubah.";
          return;
        }
        values.set(input, value);
      }
      if (!values.size) {
        feedback.textContent = "Isi dua lajur, SKU dan nilai.";
        return;
      }
      for (const [input, value] of values) input.value = value;
      if (search) {
        search.value = "";
        findRows();
      }
      feedback.textContent = values.size + " baris diisi. Semak sebelum hantar.";
      refresh();
    }
    form.querySelector("[data-apply]").addEventListener("click", () => importRows(paste.value));
    form.querySelector("[data-csv]").addEventListener("change", async e => {
      const file = e.target.files[0];
      if (!file) return;
      if (file.size > 1024 * 1024) {
        feedback.textContent = "Pilih fail kecil sehingga 1 MB.";
        return;
      }
      try {
        paste.value = await file.text();
        feedback.textContent = "Semak data dan tekan Isi baris sepadan.";
      } catch {
        feedback.textContent = "Fail tidak dapat dibaca. Cuba tampal dua lajur.";
      }
    });
    refresh();
  }

  function enableComparison(form) {
    const lines = form.querySelectorAll("tbody tr");
    const budget = cents(form.dataset.budget);
    const button = form.querySelector("button[type=submit]");
    function refresh() {
      let total = 0n, count = 0, missing = 0;
      const groups = new Map();
      for (const line of lines) {
        const choice = line.querySelector("input:checked");
        if (!line.querySelector("input")) missing++;
        if (!choice) continue;
        count++;
        const price = cents(choice.dataset.amount);
        const vendor = groups.get(choice.value) || {name: choice.dataset.vendor, value: 0n};
        vendor.value += price;
        groups.set(choice.value, vendor);
        total += price;
      }
      button.disabled = count !== lines.length;
      const status = count + " / " + lines.length + " SKU · " + groups.size + " PO · " + rm(total);
      const delta = total > budget ? "Perlu tambahan bajet " + rm(total - budget) :
        "Baki bajet " + rm(budget - total);
      document.getElementById("proposal-total").textContent = status + " · " + delta;
      const parts = Array.from(groups.values(), v => v.name + " " + rm(v.value));
      if (count === lines.length && form.dataset.single) {
        const bestSingle = cents(form.dataset.single);
        if (bestSingle > total) parts.push("Jimat " + rm(bestSingle - total) + " berbanding satu vendor termurah.");
      }
      if (missing) parts.push(missing + " SKU masih perlu tawaran vendor aktif.");
      document.getElementById("proposal-vendors").textContent = parts.join(" · ");
    }
    for (const button of document.querySelectorAll("[data-pick]")) {
      button.addEventListener("click", () => {
        const id = button.dataset.pick;
        for (const line of lines) {
          const choice = Array.from(line.querySelectorAll("input")).find(i =>
            id === "best" ? i.hasAttribute("data-best") : i.value === id);
          if (choice) choice.checked = true;
        }
        refresh();
      });
    }
    form.addEventListener("change", refresh);
    refresh();
  }

  document.querySelectorAll("[data-bulk-form]").forEach(enableBulk);
  const proposal = document.getElementById("proposal");
  if (proposal) enableComparison(proposal);
  document.querySelector("[data-print]")?.addEventListener("click", () => window.print());
  document.querySelector("[data-fill]")?.addEventListener("click", () => {
    for (const input of document.querySelectorAll("[data-remaining]")) input.value = input.dataset.remaining;
  });
})();
