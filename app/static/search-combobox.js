(() => {
  function norm(value) {
    return String(value || "")
      .trim()
      .toLowerCase()
      .replace(/\s+/g, " ");
  }

  function readJson(id, fallback) {
    const el = document.getElementById(id);
    if (!el) return fallback;
    try {
      return JSON.parse(el.textContent || "");
    } catch {
      return fallback;
    }
  }

  function tipHost(input) {
    return (
      input.closest(".combobox-field") ||
      input.closest(".input-wrap") ||
      input.parentElement
    );
  }

  function clearFieldTip(input) {
    if (!input) return;
    const tipId = input.getAttribute("aria-describedby");
    if (tipId) document.getElementById(tipId)?.remove();
    tipHost(input)?.querySelector(".field-tip")?.remove();
    input.classList.remove("is-invalid");
    input.removeAttribute("aria-invalid");
    input.removeAttribute("aria-describedby");
  }

  function showFieldTip(input, message) {
    if (!input) return;
    clearFieldTip(input);
    const host = tipHost(input);
    const wrap = input.closest(".input-wrap");
    if (!host) return;

    const tip = document.createElement("div");
    tip.className = "field-tip";
    tip.id = `${input.id || "field"}-tip`;
    tip.setAttribute("role", "alert");

    const mark = document.createElement("span");
    mark.className = "field-tip-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = "!";

    const text = document.createElement("span");
    text.className = "field-tip-text";
    text.textContent = message;

    tip.appendChild(mark);
    tip.appendChild(text);

    // В потоке колонки поля — не перекрывает соседний инпут в сетке.
    if (wrap && wrap.parentElement === host) {
      wrap.insertAdjacentElement("afterend", tip);
    } else {
      host.appendChild(tip);
    }

    input.classList.add("is-invalid");
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", tip.id);
    input.focus();
  }

  function setupCategoryCombobox() {
    const input = document.getElementById("category-input");
    const hidden = document.getElementById("category-value");
    const list = document.getElementById("category-suggestions");
    const form = input?.closest("form");
    if (!input || !hidden || !list || !form) return;

    const options = readJson("category-options", []);

    function renderSuggestions(query) {
      const q = norm(query);
      list.innerHTML = "";
      // Не показываем весь список на пустом поле — только после набора.
      if (!q) {
        list.hidden = true;
        return;
      }
      const matches = options.filter(
        (opt) => norm(opt.label).includes(q) || norm(opt.value).includes(q),
      );
      matches.forEach((opt) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "suggest-item";
        btn.textContent = opt.label;
        btn.addEventListener("mousedown", (event) => {
          event.preventDefault();
          input.value = opt.label;
          hidden.value = opt.value;
          list.hidden = true;
          clearFieldTip(input);
        });
        list.appendChild(btn);
      });
      list.hidden = matches.length === 0;
    }

    function syncFromInput() {
      const q = norm(input.value);
      const hit = options.find(
        (opt) => norm(opt.label) === q || norm(opt.value) === q,
      );
      hidden.value = hit ? hit.value : "";
    }

    input.addEventListener("input", () => {
      clearFieldTip(input);
      syncFromInput();
      renderSuggestions(input.value);
    });
    input.addEventListener("focus", () => {
      if (norm(input.value)) renderSuggestions(input.value);
      else list.hidden = true;
    });
    input.addEventListener("blur", () => {
      setTimeout(() => {
        list.hidden = true;
        syncFromInput();
      }, 150);
    });

    form.addEventListener("submit", (event) => {
      syncFromInput();
      if (!hidden.value) {
        event.preventDefault();
        showFieldTip(
          input,
          "Выберите категорию из подсказок после набора текста.",
        );
        return;
      }
      clearFieldTip(input);
    });
  }

  function setupCityCombobox() {
    const input = document.getElementById("city-input");
    const chips = document.getElementById("city-chips");
    const list = document.getElementById("city-suggestions");
    const form = input?.closest("form");
    if (!input || !chips || !list || !form) return;

    const cities = readJson("city-options", []);

    function selectedCities() {
      return Array.from(chips.querySelectorAll('input[name="cities"]')).map(
        (el) => el.value,
      );
    }

    function addCity(city) {
      if (!cities.includes(city) || selectedCities().includes(city)) {
        input.value = "";
        list.hidden = true;
        return;
      }
      const chip = document.createElement("span");
      chip.className = "city-chip";
      chip.dataset.city = city;

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "chip-remove";
      remove.setAttribute("aria-label", `Убрать ${city}`);
      remove.textContent = "×";
      remove.addEventListener("click", () => chip.remove());

      const label = document.createElement("span");
      label.className = "chip-label";
      label.textContent = city;

      const hidden = document.createElement("input");
      hidden.type = "hidden";
      hidden.name = "cities";
      hidden.value = city;

      chip.appendChild(remove);
      chip.appendChild(label);
      chip.appendChild(hidden);
      chips.appendChild(chip);

      input.value = "";
      list.hidden = true;
      clearFieldTip(input);
    }

    function renderSuggestions(query) {
      const q = norm(query);
      list.innerHTML = "";
      // Без набора — без выпадашки со всеми городами.
      if (!q) {
        list.hidden = true;
        return;
      }
      const picked = new Set(selectedCities());
      const matches = cities.filter(
        (city) => !picked.has(city) && norm(city).includes(q),
      );
      matches.forEach((city) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "suggest-item";
        btn.textContent = city;
        btn.addEventListener("mousedown", (event) => {
          event.preventDefault();
          addCity(city);
        });
        list.appendChild(btn);
      });
      list.hidden = matches.length === 0;
    }

    function tryCommit() {
      const q = norm(input.value);
      if (!q) return true;
      const hit = cities.find((city) => norm(city) === q);
      if (hit) {
        addCity(hit);
        return true;
      }
      const partial = cities.filter(
        (city) => !selectedCities().includes(city) && norm(city).includes(q),
      );
      if (partial.length === 1) {
        addCity(partial[0]);
        return true;
      }
      return false;
    }

    input.addEventListener("input", () => {
      clearFieldTip(input);
      renderSuggestions(input.value);
    });
    input.addEventListener("focus", () => {
      if (norm(input.value)) renderSuggestions(input.value);
      else list.hidden = true;
    });
    input.addEventListener("blur", () => {
      setTimeout(() => {
        list.hidden = true;
      }, 150);
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        if (!input.value.trim()) {
          if (selectedCities().length === 0) {
            showFieldTip(input, "Добавьте хотя бы один город.");
          }
          return;
        }
        if (!tryCommit()) {
          showFieldTip(
            input,
            "Город не найден в покрытии MVP. Наберите название и выберите совпадение.",
          );
        } else {
          clearFieldTip(input);
        }
      }
    });

    form.addEventListener("submit", (event) => {
      if (input.value.trim()) {
        if (!tryCommit()) {
          event.preventDefault();
          showFieldTip(
            input,
            "Город не найден в покрытии MVP. Выберите совпадение или очистите поле.",
          );
          return;
        }
      }
      if (selectedCities().length === 0) {
        event.preventDefault();
        showFieldTip(input, "Добавьте хотя бы один город.");
        return;
      }
      clearFieldTip(input);
    });
  }

  setupCategoryCombobox();
  setupCityCombobox();
})();
