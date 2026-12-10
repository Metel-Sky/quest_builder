(() => {
  "use strict";

  /* Nest rails: blue → cyan → turquoise → green → yellow → orange → red */
  const LEVEL_COLORS = [
    "#2F6BFF",
    "#1EB8FF",
    "#1AD4C4",
    "#2FCF4A",
    "#F0D000",
    "#FF8A1A",
    "#FF3B2E",
  ];
  const RAIL_W = 1;
  const RAIL_GAP = 10;
  /** Must match --nest-gutter in editor.css */
  const NEST_GUTTER = 12;

  function nestRailColor(depth) {
    const idx = Math.min(Math.max(0, Number(depth) - 1), LEVEL_COLORS.length - 1);
    return LEVEL_COLORS[idx];
  }

  function hexToRgba(hex, alpha) {
    const raw = String(hex || "").replace("#", "");
    const full =
      raw.length === 3
        ? raw
            .split("")
            .map((c) => c + c)
            .join("")
        : raw;
    const n = parseInt(full, 16);
    if (!Number.isFinite(n)) return `rgba(230, 194, 41, ${alpha})`;
    const r = (n >> 16) & 255;
    const g = (n >> 8) & 255;
    const b = n & 255;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function paintNestRail(col, depth) {
    if (!col) return;
    col.style.setProperty("--nest-rail", hexToRgba(nestRailColor(depth), 0.5));
  }

  /** Align nest branches to each block's real handle (esp. tall media). */
  function layoutNestBranches() {
    const nestPad = 8;
    document.querySelectorAll(".column.nested > .block").forEach((block) => {
      const handle = block.querySelector(":scope > .handle");
      if (!handle) return;
      const y = handle.offsetTop + handle.offsetHeight / 2;
      // Stop at the left edge of the handle — do not cover the six dots.
      const w = Math.max(0, nestPad + handle.offsetLeft);
      block.style.setProperty("--nest-branch-y", `${Math.round(y * 10) / 10}px`);
      block.style.setProperty("--nest-branch-w", `${Math.max(0, Math.round(w))}px`);
    });
  }

  let nestLayoutRaf = 0;
  function scheduleNestLayout() {
    if (nestLayoutRaf) cancelAnimationFrame(nestLayoutRaf);
    nestLayoutRaf = requestAnimationFrame(() => {
      nestLayoutRaf = requestAnimationFrame(() => {
        nestLayoutRaf = 0;
        layoutNestBranches();
      });
    });
  }
  const FG = {
    gray: "#C2C1BE",
    brown: "#A05A32",
    orange: "#FFA344",
    yellow: "#FFDC49",
    green: "#3DCF5A",
    lime: "#B5E04A",
    turquoise: "#2EC4B6",
    blue: "#529CCA",
    purple: "#9A6DD7",
    pink: "#E255A1",
    red: "#FF7369",
  };
  const FG_NAMES = [
    ["gray", "Сірий"],
    ["brown", "Коричневий"],
    ["orange", "Помаранчевий"],
    ["yellow", "Жовтий"],
    ["green", "Зелений"],
    ["lime", "Салатовий"],
    ["turquoise", "Бірюзовий"],
    ["blue", "Синій"],
    ["purple", "Фіолетовий"],
    ["pink", "Рожевий"],
    ["red", "Червоний"],
  ];
  const BG = {
    gray: "#3A3A3A",
    brown: "#4A3228",
    orange: "#5C3B1F",
    yellow: "#564328",
    green: "#1F3D32",
    lime: "#2C3A18",
    turquoise: "#163A38",
    blue: "#1B3448",
    purple: "#3C2D49",
    pink: "#4A2C3A",
    red: "#522E2A",
  };
  const TURN_MENU = [
    ["text", "Текст"],
    ["h1", "Заголовок 1"],
    ["h2", "Заголовок 2"],
    ["h3", "Заголовок 3"],
    ["h4", "Заголовок 4"],
    ["bullets", "Маркований список"],
    ["numbered", "Нумерований список"],
    ["todo", "Список справ"],
    ["toggle", "Випадаючий список"],
    ["code", "Код"],
    ["columns", "2 колонки"],
  ];

  /** @type {{version:number,title:string,blocks:any[],scroll_y?:number}} */
  let doc = { version: 1, title: "", blocks: [] };
  let mediaBase = "";
  /** NPC folder name for this quest file (page header «Owner …»). */
  let pageOwnerNpc = "";
  /** @type {string[]} */
  let selectedIds = [];
  let anchorId = null;
  let bridge = null;
  let suppress = false;
  let dragIds = null;
  let dropTarget = null;
  let scrollTimer = 0;
  let restoreScrollTimer = 0;
  /** @type {Record<string,{url:string,kind:string,playUrl:string,missing:string}>} */
  const mediaCache = Object.create(null);

  const rootEl = () => document.getElementById("root");
  const titleEl = () => document.getElementById("quest-title");
  const ownerEl = () => document.getElementById("quest-owner");
  const railsEl = () => document.getElementById("drop-rails");

  function setOwnerLabel(npcName) {
    const el = ownerEl();
    const name = String(npcName || "").trim();
    pageOwnerNpc = name;
    if (!el) return;
    if (!name) {
      el.textContent = "";
      el.hidden = true;
      el.removeAttribute("title");
      return;
    }
    el.textContent = `Owner ${name}`;
    el.title = `Owner ${name}`;
    el.hidden = false;
  }

  function refreshOwnerFromContext() {
    if (!bridge || typeof bridge.getQuestContext !== "function") {
      setOwnerLabel("");
      return;
    }
    try {
      const raw = bridge.getQuestContext();
      const ctx = typeof raw === "string" ? JSON.parse(raw || "{}") : raw;
      setOwnerLabel(ctx && ctx.npc ? ctx.npc : "");
    } catch (_err) {
      setOwnerLabel("");
    }
  }

  function currentPageOwner() {
    if (pageOwnerNpc) return pageOwnerNpc;
    if (!bridge || typeof bridge.getQuestContext !== "function") return "";
    try {
      const raw = bridge.getQuestContext();
      const ctx = typeof raw === "string" ? JSON.parse(raw || "{}") : raw;
      const name = String((ctx && ctx.npc) || "").trim();
      if (name) pageOwnerNpc = name;
      return name;
    } catch (_err) {
      return "";
    }
  }

  /** Fill empty owner: rows and generic Owner stats labels from this quest file. */
  function applyPageOwnerToDom(root, block) {
    const name = currentPageOwner();
    if (!name || !root) return false;
    let changed = false;

    root.querySelectorAll(".qb-stat-bag-label").forEach((lab) => {
      const text = String(lab.textContent || "").trim();
      if (!text || !/^owner$/i.test(text)) return;
      lab.innerHTML = `<b>${escapeHtmlText(name)}</b>`;
      changed = true;
    });

    const plain = String(root.innerText || "")
      .replace(/\u00a0/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (/^owner:\s*$/i.test(plain)) {
      const bold = [...root.querySelectorAll("b, strong")].find((node) =>
        /^owner:\s*$/i.test(String(node.textContent || "").trim())
      );
      if (bold) {
        let next = bold.nextSibling;
        while (next && next.nodeType === Node.TEXT_NODE && !String(next.nodeValue || "").trim()) {
          const empty = next;
          next = next.nextSibling;
          empty.remove();
        }
        if (!next || next.nodeType === Node.TEXT_NODE) {
          if (next && next.nodeType === Node.TEXT_NODE) {
            next.nodeValue = ` ${name}`;
          } else {
            bold.after(document.createTextNode(` ${name}`));
          }
          changed = true;
        }
      }
    }

    if (changed && block) {
      block.markdown = root.innerHTML;
    }
    return changed;
  }

  function reapplyPageOwnerEverywhere() {
    document.querySelectorAll(".text, .note").forEach((el) => {
      const wrap = el.closest(".block");
      const id = wrap && wrap.dataset ? wrap.dataset.id : "";
      const hit = id ? findBlock(doc.blocks, id) : null;
      applyPageOwnerToDom(el, hit ? hit.block : null);
    });
  }

  function uid() {
    return Math.random().toString(16).slice(2, 14);
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function emitChange() {
    if (suppress || !bridge) return;
    bridge.documentChanged(JSON.stringify(doc));
  }

  function scrollRoot() {
    return document.getElementById("canvas-scroll") || document.scrollingElement || document.documentElement;
  }

  function currentScrollY() {
    const el = scrollRoot();
    return Math.max(
      0,
      Math.round(
        (el && el.scrollTop) ||
          window.scrollY ||
          document.documentElement.scrollTop ||
          document.body.scrollTop ||
          0
      )
    );
  }

  function noteScroll() {
    const y = currentScrollY();
    doc.scroll_y = y;
    if (!bridge || typeof bridge.scrollChanged !== "function") return;
    bridge.scrollChanged(y);
  }

  function scheduleNoteScroll() {
    if (suppress) return;
    if (scrollTimer) clearTimeout(scrollTimer);
    scrollTimer = setTimeout(() => {
      scrollTimer = 0;
      noteScroll();
    }, 80);
  }

  function restoreScroll() {
    const y = Math.max(0, Math.round(Number(doc.scroll_y) || 0));
    if (!y) return;
    const apply = () => {
      const el = scrollRoot();
      if (el && el !== document.documentElement && el !== document.body) {
        el.scrollTop = y;
        return;
      }
      window.scrollTo(0, y);
      if (document.documentElement) document.documentElement.scrollTop = y;
      if (document.body) document.body.scrollTop = y;
    };
    apply();
    requestAnimationFrame(() => {
      apply();
      if (restoreScrollTimer) clearTimeout(restoreScrollTimer);
      restoreScrollTimer = setTimeout(() => {
        apply();
        // One more pass after open dropdowns / media settle.
        restoreScrollTimer = setTimeout(apply, 180);
      }, 40);
    });
  }

  function emitSelection() {
    if (!bridge) return;
    bridge.selectionChanged(JSON.stringify(selectedIds));
  }

  function countBlocks(blocks) {
    let n = 0;
    for (const b of blocks || []) {
      n += 1;
      n += countBlocks(b.children || []);
      if (b.type === "columns") {
        for (const col of b.children || []) n += countBlocks(col.children || []);
      }
      for (const item of b.items || []) {
        n += countBlocks(item.blocks || []);
        n += countListNodes(item.children || []);
      }
    }
    return n;
  }

  function countListNodes(nodes) {
    let n = 0;
    for (const node of nodes || []) {
      n += countBlocks(node.blocks || []);
      n += countListNodes(node.children || []);
    }
    return n;
  }

  function countMedia(blocks) {
    let n = 0;
    for (const b of blocks || []) {
      if ((b.type === "image" || b.type === "video" || b.type === "launch") && b.path) n += 1;
      n += countMedia(b.children || []);
      for (const item of b.items || []) {
        n += countMedia(item.blocks || []);
        n += countMediaInList(item.children || []);
      }
    }
    return n;
  }

  function countMediaInList(nodes) {
    let n = 0;
    for (const node of nodes || []) {
      n += countMedia(node.blocks || []);
      n += countMediaInList(node.children || []);
    }
    return n;
  }

  function findBlock(blocks, id, parent = null) {
    for (let i = 0; i < (blocks || []).length; i++) {
      const b = blocks[i];
      if (b.id === id) return { block: b, parent, index: i, list: blocks };
      const inChildren = findBlock(b.children || [], id, b);
      if (inChildren) return inChildren;
      for (const item of b.items || []) {
        const inItem = findBlock(item.blocks || [], id, b);
        if (inItem) return inItem;
        const nested = findInListNodes(item.children || [], id, b);
        if (nested) return nested;
      }
    }
    return null;
  }

  function findInListNodes(nodes, id, parent) {
    for (const node of nodes || []) {
      const hit = findBlock(node.blocks || [], id, parent);
      if (hit) return hit;
      const deeper = findInListNodes(node.children || [], id, parent);
      if (deeper) return deeper;
    }
    return null;
  }

  function ancestorsOf(id) {
    const path = [];
    function walk(blocks, trail) {
      for (const b of blocks || []) {
        const next = trail.concat(b);
        if (b.id === id) {
          path.push(...next);
          return true;
        }
        if (walk(b.children || [], next)) return true;
        for (const item of b.items || []) {
          if (walk(item.blocks || [], next)) return true;
          if (walkList(item.children || [], next)) return true;
        }
      }
      return false;
    }
    function walkList(nodes, trail) {
      for (const node of nodes || []) {
        if (walk(node.blocks || [], trail)) return true;
        if (walkList(node.children || [], trail)) return true;
      }
      return false;
    }
    walk(doc.blocks, []);
    return path;
  }

  function isDescendant(ancestorId, maybeChildId) {
    return ancestorsOf(maybeChildId).some((b) => b.id === ancestorId);
  }

  function escapeHtml(text) {
    return String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function prepareHtml(raw) {
    let text = String(raw || "");
    text = text.replace(/\u2029/g, "\u2028").replace(/\u2028/g, "<br>");
    if (!text.trim()) return "";
    if (/<(p|span|b|i|u|br|div|a|button|input|select|option)\b/i.test(text)) {
      return paintButtons(text);
    }
    return paintButtons(text.replace(/\n/g, "<br>"));
  }

  const QB_DAYS = [
    { id: "mon", label: "понеділок" },
    { id: "tue", label: "вівторок" },
    { id: "wed", label: "середа" },
    { id: "thu", label: "четвер" },
    { id: "fri", label: "п'ятниця" },
    { id: "sat", label: "субота" },
    { id: "sun", label: "неділя" },
  ];

  function selectedDaySet(host) {
    return new Set(
      String(host.dataset.selected || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
    );
  }

  function writeSelectedDays(host, set) {
    host.dataset.selected = [...set].join(",");
  }

  function notifyWidgetEdit(host) {
    const edit = host.closest(".text, .note, .dd-title");
    if (edit) edit.dispatchEvent(new Event("input", { bubbles: true }));
    // Schedule table «Локація» cells are outside .text — notify them too.
    const tableCell = host.closest("td.qb-table-loc");
    if (tableCell) {
      tableCell.dispatchEvent(new CustomEvent("qb-place-changed", { bubbles: true }));
    }
  }

  function whenRowOf(host) {
    return host.closest(".qb-when-row") || host.parentElement;
  }

  function periodButtonLabel(value) {
    if (value === "weekdays") return "будні";
    if (value === "weekends") return "вихідні";
    if (value === "all_week") return "весь тиждень";
    return "будні / вихідні";
  }

  function periodDayIds(value) {
    if (value === "weekdays") return new Set(["mon", "tue", "wed", "thu", "fri"]);
    if (value === "weekends") return new Set(["sat", "sun"]);
    if (value === "all_week") return new Set(QB_DAYS.map((d) => d.id));
    return new Set();
  }

  /** Light day chips that match будні / вихідні / весь тиждень (visual only). */
  function applyPeriodDayHighlight(row) {
    if (!row) return;
    const period = row.querySelector(".qb-period");
    const lit = periodDayIds(period ? period.dataset.value || "" : "");
    row.querySelectorAll(".qb-days .qb-day-chip").forEach((chip) => {
      chip.classList.toggle("is-period", lit.has(chip.dataset.day));
    });
  }

  function clearPeriodInRow(row) {
    if (!row) return;
    row.querySelectorAll(".qb-period").forEach((period) => {
      period.dataset.value = "";
      const btn = period.querySelector(".qb-period-btn");
      if (btn) {
        btn.textContent = periodButtonLabel("");
        btn.classList.remove("is-set");
      }
    });
    applyPeriodDayHighlight(row);
  }

  function clearDaysInRow(row) {
    if (!row) return;
    row.querySelectorAll(".qb-days").forEach((days) => {
      writeSelectedDays(days, new Set());
      days.querySelectorAll(".qb-day-chip.is-on").forEach((chip) => {
        chip.classList.remove("is-on");
      });
    });
  }

  function hydrateDays(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-days");
    const selected = selectedDaySet(host);
    host.innerHTML = "";
    QB_DAYS.forEach((day) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "qb-day-chip" + (selected.has(day.id) ? " is-on" : "");
      btn.dataset.day = day.id;
      btn.textContent = day.label;
      btn.addEventListener("mousedown", (ev) => ev.preventDefault());
      btn.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        const set = selectedDaySet(host);
        if (set.has(day.id)) set.delete(day.id);
        else set.add(day.id);
        writeSelectedDays(host, set);
        btn.classList.toggle("is-on", set.has(day.id));
        if (set.size) clearPeriodInRow(whenRowOf(host));
        else applyPeriodDayHighlight(whenRowOf(host));
        notifyWidgetEdit(host);
      });
      host.appendChild(btn);
    });
    applyPeriodDayHighlight(whenRowOf(host));
  }

  function closePeriodPopups(except) {
    document.querySelectorAll(".qb-period-pop").forEach((pop) => {
      if (except && pop === except) return;
      pop.remove();
    });
  }

  function hydratePeriod(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-period");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "qb-period-btn";
    const syncLabel = () => {
      const value = host.dataset.value || "";
      btn.textContent = periodButtonLabel(value);
      btn.classList.toggle("is-set", Boolean(value));
    };
    syncLabel();
    btn.addEventListener("mousedown", (ev) => ev.preventDefault());
    btn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const existing = host.querySelector(".qb-period-pop");
      if (existing) {
        existing.remove();
        return;
      }
      closePeriodPopups();
      const pop = document.createElement("div");
      pop.className = "qb-period-pop";
      [
        { id: "weekdays", label: "будні" },
        { id: "weekends", label: "вихідні" },
        { id: "all_week", label: "весь тиждень" },
      ].forEach((opt) => {
        const choice = document.createElement("button");
        choice.type = "button";
        choice.className =
          "qb-period-choice" + (host.dataset.value === opt.id ? " is-on" : "");
        choice.textContent = opt.label;
        choice.addEventListener("mousedown", (e) => e.preventDefault());
        choice.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          const row = whenRowOf(host);
          if (host.dataset.value === opt.id) host.dataset.value = "";
          else {
            host.dataset.value = opt.id;
            clearDaysInRow(row);
          }
          syncLabel();
          applyPeriodDayHighlight(row);
          pop.remove();
          notifyWidgetEdit(host);
        });
        pop.appendChild(choice);
      });
      host.appendChild(pop);
    });
    host.innerHTML = "";
    host.appendChild(btn);
  }

  const CLOCK_HOURS = Array.from({ length: 25 }, (_, i) => String(i).padStart(2, "0"));
  const CLOCK_MINUTES = Array.from({ length: 12 }, (_, i) => String(i * 5).padStart(2, "0"));

  /** DOMStringMap only accepts camelCase keys (data-from-h → dataset.fromH). */
  function clockDatasetValue(host, camelKey) {
    const raw = String(host.dataset[camelKey] || "").replace(/\D/g, "");
    if (!raw) return "";
    if ((camelKey === "fromH" || camelKey === "toH") && Number(raw) === 24) return "24";
    return raw.padStart(2, "0").slice(-2);
  }

  function hydrateClockRange(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-clock-range");
    host.addEventListener("mousedown", (ev) => ev.stopPropagation());

    // Default empty cells to 00 (camelCase only — dashed keys throw in Chromium).
    ["fromH", "fromM", "toH", "toM"].forEach((key) => {
      if (!String(host.dataset[key] || "").trim()) host.dataset[key] = "00";
    });

    const makeSelect = (part, camelKey, options) => {
      const sel = document.createElement("select");
      sel.className = "qb-clock-cell is-set";
      sel.dataset.part = part;
      options.forEach((opt) => {
        const node = document.createElement("option");
        node.value = opt;
        node.textContent = opt;
        sel.appendChild(node);
      });
      const cur = clockDatasetValue(host, camelKey) || "00";
      sel.value = [...sel.options].some((o) => o.value === cur) ? cur : "00";
      host.dataset[camelKey] = sel.value;
      sel.addEventListener("mousedown", (e) => e.stopPropagation());
      sel.addEventListener("click", (e) => e.stopPropagation());
      sel.addEventListener("change", () => {
        host.dataset[camelKey] = sel.value || "00";
        if (!sel.value) {
          sel.value = "00";
          host.dataset[camelKey] = "00";
        }
        sel.classList.add("is-set");
        if ((camelKey === "fromH" || camelKey === "toH") && sel.value === "24") {
          const minKey = camelKey === "fromH" ? "fromM" : "toM";
          host.dataset[minKey] = "00";
          const minSel = host.querySelector(`select[data-part='${minKey}']`);
          if (minSel) {
            minSel.value = "00";
            minSel.classList.add("is-set");
          }
        }
        notifyWidgetEdit(host);
      });
      return sel;
    };

    host.replaceChildren();
    host.appendChild(document.createTextNode("з "));
    host.appendChild(makeSelect("fromH", "fromH", CLOCK_HOURS));
    host.appendChild(document.createTextNode(" : "));
    host.appendChild(makeSelect("fromM", "fromM", CLOCK_MINUTES));
    host.appendChild(document.createTextNode(" до "));
    host.appendChild(makeSelect("toH", "toH", CLOCK_HOURS));
    host.appendChild(document.createTextNode(" : "));
    host.appendChild(makeSelect("toM", "toM", CLOCK_MINUTES));
  }

  function hydrateTime(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-time-ctl");
    const presets = ["10", "20", "30", "40", "50", "60"];
    const options = [...presets, "…"];
    let value = String(host.dataset.value || "").trim();
    let customMode = !!value && !presets.includes(value);

    host.innerHTML = "";
    host.addEventListener("mousedown", (ev) => ev.stopPropagation());

    const field = document.createElement("input");
    field.type = "text";
    field.inputMode = "numeric";
    field.maxLength = 4;
    field.className = "qb-time-btn";
    field.autocomplete = "off";
    field.spellcheck = false;

    const syncField = () => {
      field.readOnly = !customMode;
      field.classList.toggle("is-edit", customMode);
      field.classList.toggle("is-set", !!value);
      if (customMode) {
        field.value = value;
        field.placeholder = "…";
        field.title = "Своє значення (хв)";
      } else {
        field.value = value || "…";
        field.placeholder = "";
        field.title = value ? `${value} хв` : "Оберіть хвилини";
      }
    };
    syncField();

    field.addEventListener("mousedown", (e) => {
      if (customMode) e.stopPropagation();
    });
    field.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (customMode) return;
      ev.preventDefault();
      if (host.querySelector(".qb-time-ribbon")) {
        closeRibbon();
        return;
      }
      openRibbon();
    });
    field.addEventListener("dblclick", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (host.querySelector(".qb-time-ribbon")) {
        closeRibbon();
        return;
      }
      openRibbon();
    });
    field.addEventListener("input", () => {
      if (!customMode) return;
      const raw = field.value.replace(/\D/g, "").slice(0, 4);
      field.value = raw;
      value = raw;
      host.dataset.value = raw;
      notifyWidgetEdit(host);
    });
    field.addEventListener("keydown", (e) => {
      if (!customMode) return;
      if (e.key === "Enter" || e.key === "Escape") {
        e.preventDefault();
        field.blur();
      }
    });

    const closeRibbon = () => {
      host.querySelectorAll(".qb-time-ribbon").forEach((p) => p.remove());
    };

    const applyOpt = (opt, { keepOpen = false } = {}) => {
      if (opt === "…") {
        customMode = true;
        if (!value || presets.includes(value)) value = "";
        host.dataset.value = value;
        syncField();
        notifyWidgetEdit(host);
        if (!keepOpen) {
          closeRibbon();
          setTimeout(() => {
            field.focus();
            field.select();
          }, 0);
        }
        return;
      }
      customMode = false;
      value = opt;
      host.dataset.value = opt;
      syncField();
      notifyWidgetEdit(host);
      if (!keepOpen) closeRibbon();
    };

    const openRibbon = () => {
      closeRibbon();
      const ribbon = document.createElement("div");
      ribbon.className = "qb-time-ribbon";
      ribbon.tabIndex = 0;
      ribbon.addEventListener("mousedown", (e) => e.stopPropagation());

      const markSelected = () => {
        ribbon.querySelectorAll(".qb-time-ribbon-item").forEach((el) => {
          const opt = el.dataset.opt;
          const on =
            opt === "…"
              ? customMode || !value || !presets.includes(value)
              : !customMode && value === opt;
          el.classList.toggle("is-on", on);
        });
      };

      options.forEach((opt) => {
        const item = document.createElement("button");
        item.type = "button";
        item.className = "qb-time-ribbon-item";
        item.dataset.opt = opt;
        item.textContent = opt;
        item.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          applyOpt(opt);
        });
        ribbon.appendChild(item);
      });

      markSelected();
      host.appendChild(ribbon);
      ribbon.focus();

      ribbon.addEventListener("keydown", (e) => {
        const items = [...ribbon.querySelectorAll(".qb-time-ribbon-item")];
        let cur = items.findIndex((el) => el.classList.contains("is-on"));
        if (cur < 0) cur = 0;
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          const next =
            e.key === "ArrowDown"
              ? Math.min(items.length - 1, cur + 1)
              : Math.max(0, cur - 1);
          applyOpt(items[next].dataset.opt, { keepOpen: true });
          markSelected();
        } else if (e.key === "Enter") {
          e.preventDefault();
          closeRibbon();
          if (customMode) {
            setTimeout(() => {
              field.focus();
              field.select();
            }, 0);
          }
        } else if (e.key === "Escape") {
          e.preventDefault();
          closeRibbon();
        }
      });

      const onDoc = (e) => {
        if (host.contains(e.target)) return;
        closeRibbon();
        document.removeEventListener("mousedown", onDoc, true);
      };
      setTimeout(() => document.addEventListener("mousedown", onDoc, true), 0);
    };

    host.appendChild(field);
  }

  function fitStatItemWidth(input) {
    if (!input) return;
    const sample = input.value || input.placeholder || "";
    const len = Math.max(sample.length, 1);
    input.style.width = `${len}ch`;
  }

  function hydrateStat(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-stat-ctl");
    const statKey = (host.dataset.stat || "").toLowerCase();
    host.innerHTML = "";

    // item: pink label outside; gray plaque = text only, grows with content.
    if (statKey === "item" || host.classList.contains("qb-stat-item-ctl")) {
      host.classList.add("qb-stat-item-ctl");
      const cell = document.createElement("span");
      cell.className = "qb-stat-cell qb-stat-item-cell";
      const input = document.createElement("input");
      input.type = "text";
      input.className = "qb-stat-item-text";
      input.spellcheck = false;
      input.value = host.dataset.item || "";
      input.placeholder = "…";
      input.title = "Назва item";
      input.addEventListener("mousedown", (ev) => ev.stopPropagation());
      input.addEventListener("click", (ev) => ev.stopPropagation());
      input.addEventListener("input", () => {
        host.dataset.item = (input.value || "").trim();
        fitStatItemWidth(input);
        notifyWidgetEdit(host);
      });
      fitStatItemWidth(input);
      cell.appendChild(input);
      host.appendChild(cell);
      return;
    }

    let op = host.dataset.op || "+";
    if (op !== "+" && op !== "-") op = "+";
    host.dataset.op = op;
    const a = host.dataset.a || "";
    const maxDigits = statKey === "money" ? 5 : 3;

    const cell = document.createElement("span");
    cell.className = "qb-stat-cell";

    const opWrap = document.createElement("span");
    opWrap.className = "qb-stat-op-wrap";

    const opBtn = document.createElement("button");
    opBtn.type = "button";
    opBtn.className = "qb-stat-op-btn";
    opBtn.textContent = op;
    opBtn.title = "Знак значення";
    opBtn.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
    });

    const closePop = () => {
      opWrap.classList.remove("is-open");
      opWrap.querySelectorAll(".qb-stat-op-menu").forEach((p) => p.remove());
    };

    const openPop = () => {
      closePop();
      // Narrow plaque under the sign column only (mock): other sign + divider.
      const other = op === "+" ? "-" : "+";
      const menu = document.createElement("div");
      menu.className = "qb-stat-op-menu";
      menu.addEventListener("mousedown", (e) => e.stopPropagation());

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "qb-stat-op-opt";
      btn.textContent = other;
      btn.title = other === "-" ? "Мінус" : "Плюс";
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        op = other;
        host.dataset.op = other;
        opBtn.textContent = other;
        closePop();
        notifyWidgetEdit(host);
      });
      menu.appendChild(btn);

      opWrap.classList.add("is-open");
      opWrap.appendChild(menu);
      const onDoc = (e) => {
        if (opWrap.contains(e.target)) return;
        closePop();
        document.removeEventListener("mousedown", onDoc, true);
      };
      setTimeout(() => document.addEventListener("mousedown", onDoc, true), 0);
    };

    opBtn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (opWrap.querySelector(".qb-stat-op-menu")) {
        closePop();
        return;
      }
      openPop();
    });

    // Hide the hanging plaque when the cursor leaves it.
    opWrap.addEventListener("mouseleave", () => {
      closePop();
    });

    opWrap.appendChild(opBtn);

    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = "numeric";
    input.maxLength = maxDigits;
    input.className = "qb-stat-num";
    if (maxDigits > 3) input.classList.add("is-wide");
    input.value = String(a).replace(/\D/g, "").slice(0, maxDigits);
    input.placeholder = "0";
    input.title = `Значення (до ${maxDigits} цифр)`;
    input.addEventListener("mousedown", (ev) => ev.stopPropagation());
    input.addEventListener("click", (ev) => ev.stopPropagation());
    input.addEventListener("input", () => {
      input.value = input.value.replace(/\D/g, "").slice(0, maxDigits);
      host.dataset.a = input.value;
      notifyWidgetEdit(host);
    });

    cell.appendChild(opWrap);
    cell.appendChild(input);
    host.appendChild(cell);
  }

  const STAT_CATALOG = [
    { key: "energy", label: "Енергія" },
    { key: "lust", label: "Хтивість" },
    { key: "relationship", label: "Відносини" },
    { key: "behavior", label: "Поведінка" },
    { key: "arousal", label: "Збудження" },
    { key: "money", label: "Гроші" },
    { key: "item", label: "item" },
  ];

  function makeStatUnitHtml(key, label, bag) {
    const pink = "#e255a1";
    const safeKey = String(key || "").replace(/"/g, "");
    const safeBag = String(bag || "owner").replace(/"/g, "");
    const text = /:$/.test(label) ? label : `${label}:`;
    const name =
      `<span class="qb-stat-label" style="color:${pink};"><b>${text}</b></span>`;
    let ctl;
    if (key === "item") {
      ctl =
        `<span class="qb-stat-ctl qb-stat-item-ctl" contenteditable="false" ` +
        `data-stat="item" data-bag="${safeBag}" data-item=""></span>`;
    } else {
      const sign = key === "energy" ? "-" : "+";
      ctl =
        `<span class="qb-stat-ctl" contenteditable="false" ` +
        `data-stat="${safeKey}" data-bag="${safeBag}" ` +
        `data-op="${sign}" data-a="" data-item=""></span>`;
    }
    return (
      `<span class="qb-stat-unit" contenteditable="false" ` +
      `data-stat-key="${safeKey}">${name}${ctl}</span>`
    );
  }

  function removeStatUnit(unit) {
    if (!unit || !unit.classList?.contains("qb-stat-unit")) return;
    const host =
      unit.closest(".text, .note, .item-text, .dd-title, .heading") || unit.parentElement;
    unit.remove();
    if (host) {
      host.dispatchEvent(new InputEvent("input", { bubbles: true }));
      notifyWidgetEdit(host);
    }
  }

  function bagPresentStatKeys(bagEl) {
    if (!bagEl) return new Set();
    return new Set(
      [...bagEl.querySelectorAll(".qb-stat-unit")].map(
        (u) => u.dataset.statKey || u.querySelector(".qb-stat-ctl")?.dataset.stat || ""
      ).filter(Boolean)
    );
  }

  function findStatBag(root, bag) {
    if (!root) return null;
    return (
      root.querySelector(`.qb-stat-bag[data-bag="${bag}"]`) ||
      root.closest?.(".text, .note")?.querySelector(`.qb-stat-bag[data-bag="${bag}"]`) ||
      null
    );
  }

  function appendStatToBag(root, bag, key, label) {
    const host = root.closest?.(".text, .note, .item-text") || root;
    let bagEl = findStatBag(host, bag);
    if (!bagEl) {
      bagEl = document.createElement("span");
      bagEl.className = "qb-stat-bag";
      bagEl.dataset.bag = bag;
      const addBtn = host.querySelector(`.qb-stat-add[data-bag="${bag}"], .stat-add[data-bag="${bag}"]`);
      if (addBtn) addBtn.after(bagEl);
      else host.appendChild(bagEl);
    }
    if (key !== "item" && bagPresentStatKeys(bagEl).has(key)) return;
    const wrap = document.createElement("span");
    wrap.innerHTML = makeStatUnitHtml(key, label, bag);
    const unit = wrap.firstElementChild;
    if (!unit) return;
    if (bagEl.childNodes.length) {
      bagEl.appendChild(document.createTextNode("\u00a0\u00a0"));
    }
    bagEl.appendChild(unit);
    hydrateWidgets(unit);
    hydrateStatItemFields(host);
    host.dispatchEvent(new InputEvent("input", { bubbles: true }));
    notifyWidgetEdit(host);
  }

  function openStatAddMenu(x, y, root, bag) {
    document.querySelectorAll(".chip-menu, .stat-pick-menu").forEach((m) => m.remove());
    const host = root.closest?.(".text, .note, .item-text") || root;
    const bagEl = findStatBag(host, bag);
    const present = bagPresentStatKeys(bagEl);
    const menu = document.createElement("div");
    menu.className = "chip-menu block-menu stat-pick-menu";
    STAT_CATALOG.forEach(({ key, label }) => {
      if (key !== "item" && present.has(key)) return;
      const row = document.createElement("div");
      row.className = "stat-pick-row";
      const name = document.createElement("span");
      name.className = "stat-pick-name";
      name.textContent = label;
      const plus = document.createElement("button");
      plus.type = "button";
      plus.className = "stat-pick-add";
      plus.textContent = "+";
      plus.title = `Додати «${label}»`;
      plus.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        menu.remove();
        appendStatToBag(host, bag, key, label);
      });
      row.appendChild(name);
      row.appendChild(plus);
      menu.appendChild(row);
    });
    if (!menu.childNodes.length) {
      const empty = document.createElement("div");
      empty.className = "stat-pick-empty";
      empty.textContent = "Усі стати вже додані";
      menu.appendChild(empty);
    }
    document.body.appendChild(menu);
    menu.style.left = `${Math.min(x, window.innerWidth - (menu.offsetWidth || 180) - 8)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - (menu.offsetHeight || 120) - 8)}px`;
    const close = (ev) => {
      if (menu.contains(ev.target)) return;
      menu.remove();
      document.removeEventListener("mousedown", close, true);
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function makeStatAddControl(bag) {
    const add = document.createElement("button");
    add.type = "button";
    add.className = "button-add stat-add";
    add.dataset.bag = bag;
    add.textContent = "+";
    add.title =
      bag === "alex"
        ? "Додати стат для Alex"
        : `Додати стат для ${currentPageOwner() || "Owner"}`;
    add.contentEditable = "false";
    add.tabIndex = -1;
    add.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
    });
    add.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const root = add.closest(".text, .note, .item-text") || add.parentElement;
      openStatAddMenu(ev.clientX, ev.clientY, root, bag);
    });
    return add;
  }

  function placeAfterClosingParen(person, node) {
    // Insert node right after the «)» that follows the person name (never inside).
    // Always leave exactly one space between «)» and the + button.
    let walk = person.nextSibling;
    while (walk && walk.nodeType === Node.TEXT_NODE) {
      const text = walk.nodeValue || "";
      const idx = text.indexOf(")");
      if (idx >= 0) {
        const before = text.slice(0, idx + 1);
        const after = text.slice(idx + 1).replace(/^\s*/, "");
        walk.nodeValue = before + " ";
        if (after) {
          walk.parentNode.insertBefore(document.createTextNode(after), walk.nextSibling);
        }
        walk.after(node);
        return;
      }
      walk = walk.nextSibling;
    }
    person.after(document.createTextNode(") "));
    person.nextSibling.after(node);
  }

  function ensureOneSpaceBeforeStatAdd(btn) {
    if (!btn) return;
    const prev = btn.previousSibling;
    if (prev && prev.nodeType === Node.TEXT_NODE) {
      const text = prev.nodeValue || "";
      const idx = text.lastIndexOf(")");
      if (idx >= 0) {
        const before = text.slice(0, idx + 1);
        const rest = text.slice(idx + 1).replace(/^\s+/, "");
        prev.nodeValue = before + " ";
        if (rest) {
          btn.before(document.createTextNode(rest));
        }
        return;
      }
      if (!/\s$/.test(text)) prev.nodeValue = `${text} `;
      else prev.nodeValue = text.replace(/\s+$/, " ");
      return;
    }
    btn.before(document.createTextNode(" "));
  }

  function ensureStatAdders(root) {
    if (!root) return;
    root.querySelectorAll(".qb-stat-add").forEach((slot) => {
      const bag = slot.dataset.bag || "owner";
      if (slot.matches("button.stat-add")) return;
      const add = makeStatAddControl(bag);
      slot.replaceWith(add);
      ensureOneSpaceBeforeStatAdd(add);
    });
    // Restore missing + after save that stripped them (bags still present).
    root.querySelectorAll(".qb-stat-bag[data-bag]").forEach((bagEl) => {
      const bag = bagEl.dataset.bag || "owner";
      if (root.querySelector(`.stat-add[data-bag="${bag}"], .qb-stat-add[data-bag="${bag}"]`)) {
        const existing = root.querySelector(
          `.stat-add[data-bag="${bag}"], .qb-stat-add[data-bag="${bag}"]`
        );
        ensureOneSpaceBeforeStatAdd(existing);
        return;
      }
      const add = makeStatAddControl(bag);
      if (bag === "alex") {
        const person = root.querySelector(".qb-person-name");
        if (person) placeAfterClosingParen(person, add);
        else bagEl.before(add);
        ensureOneSpaceBeforeStatAdd(add);
      } else {
        const label = root.querySelector(".qb-stat-bag-label");
        if (label) {
          // Prefer right after «(Owner)» closing paren / label.
          let walk = label.nextSibling;
          let placed = false;
          while (walk && walk.nodeType === Node.TEXT_NODE) {
            const text = walk.nodeValue || "";
            const idx = text.indexOf(")");
            if (idx >= 0) {
              const before = text.slice(0, idx + 1);
              const after = text.slice(idx + 1).replace(/^\s*/, "");
              walk.nodeValue = before + " ";
              if (after) {
                walk.parentNode.insertBefore(
                  document.createTextNode(after),
                  walk.nextSibling
                );
              }
              walk.after(add);
              placed = true;
              break;
            }
            walk = walk.nextSibling;
          }
          if (!placed) label.after(add);
          ensureOneSpaceBeforeStatAdd(add);
        } else {
          bagEl.before(add);
          ensureOneSpaceBeforeStatAdd(add);
        }
      }
    });
    // Legacy single-group blocks: one + after «)» if bags missing.
    if (!root.querySelector(".qb-stat-bag, .stat-add, .qb-stat-add")) {
      if (!root.querySelector(".qb-stat-unit, .qb-stat-ctl")) return;
      if (root.querySelector(".stat-add")) return;
      const person = root.querySelector(".qb-person-name");
      if (!person) return;
      const add = makeStatAddControl("alex");
      const bagEl = document.createElement("span");
      bagEl.className = "qb-stat-bag";
      bagEl.dataset.bag = "alex";
      const units = [...root.querySelectorAll(".qb-stat-unit")];
      units.forEach((u) => {
        const ctl = u.querySelector(".qb-stat-ctl");
        if (ctl && !ctl.dataset.bag) ctl.dataset.bag = "alex";
        bagEl.appendChild(u);
      });
      placeAfterClosingParen(person, add);
      add.after(bagEl);
    }
  }

  function hydrateStatItemFields(root) {
    // Legacy pink name inputs → migrate text into ctl and drop the old field.
    if (!root) return;
    root.querySelectorAll(".qb-stat-item-name").forEach((input) => {
      const unit = input.closest(".qb-stat-unit");
      const ctl = unit?.querySelector(".qb-stat-ctl");
      const val = (input.value || "").trim();
      if (ctl && val && !ctl.dataset.item) ctl.dataset.item = val;
      const wrap = input.closest(".qb-stat-item-wrap");
      if (wrap) {
        const pink = "#e255a1";
        const label = document.createElement("span");
        label.className = "qb-stat-label";
        label.style.color = pink;
        label.innerHTML = "<b>item:</b>";
        wrap.replaceWith(label);
      } else {
        input.remove();
      }
      if (ctl) {
        ctl.classList.add("qb-stat-item-ctl");
        ctl.dataset.stat = "item";
        delete ctl.dataset.wired;
      }
    });
  }

  function openStatUnitMenu(x, y, unit) {
    document.querySelectorAll(".chip-menu").forEach((el) => el.remove());
    const menu = document.createElement("div");
    menu.className = "chip-menu block-menu";
    const item = document.createElement("button");
    item.type = "button";
    item.className = "block-menu-item";
    item.textContent = "Видалити параметр";
    item.addEventListener("click", () => {
      menu.remove();
      removeStatUnit(unit);
    });
    menu.appendChild(item);
    document.body.appendChild(menu);
    menu.style.left = `${Math.min(x, window.innerWidth - (menu.offsetWidth || 140) - 8)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - (menu.offsetHeight || 40) - 8)}px`;
    const close = (ev) => {
      if (menu.contains(ev.target)) return;
      menu.remove();
      document.removeEventListener("mousedown", close, true);
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function statUnitBeforeCaret(el) {
    const sel = window.getSelection();
    if (!sel || !sel.isCollapsed || !sel.rangeCount) return null;
    const range = sel.getRangeAt(0);
    const node = range.startContainer;
    if (node.nodeType === Node.TEXT_NODE && range.startOffset === 0) {
      let prev = node.previousSibling;
      while (prev && prev.nodeType === Node.TEXT_NODE && !(prev.nodeValue || "").replace(/\u00a0/g, "").trim()) {
        prev = prev.previousSibling;
      }
      if (prev && prev.classList?.contains("qb-stat-unit")) return prev;
    }
    if (node.nodeType === Node.ELEMENT_NODE && range.startOffset > 0) {
      const prev = node.childNodes[range.startOffset - 1];
      if (prev && prev.classList?.contains("qb-stat-unit")) return prev;
    }
    if (node.nodeType === Node.TEXT_NODE && range.startOffset > 0) return null;
    let walk = node.nodeType === Node.TEXT_NODE ? node : node.childNodes[range.startOffset];
    if (!walk) walk = node;
    let prev = walk.previousSibling;
    while (prev && prev.nodeType === Node.TEXT_NODE && !(prev.nodeValue || "").replace(/\u00a0/g, "").trim()) {
      prev = prev.previousSibling;
    }
    if (prev && prev.classList?.contains("qb-stat-unit") && el.contains(prev)) return prev;
    return null;
  }

  function hydrateStatUnits(root) {
    root.querySelectorAll(".qb-stat-unit").forEach((unit) => {
      unit.contentEditable = "false";
      const label = unit.querySelector(".qb-stat-label");
      if (label && label.getAttribute("contenteditable") === "true") {
        label.addEventListener("mousedown", (ev) => ev.stopPropagation());
        label.addEventListener("input", () => notifyWidgetEdit(unit));
      }
    });
  }

  let locationsTree = [];
  let locationsById = {};

  function setLocationsData(payload) {
    const data = payload && typeof payload === "object" ? payload : {};
    locationsTree = Array.isArray(data.tree) ? data.tree : [];
    locationsById =
      data.byId && typeof data.byId === "object" && !Array.isArray(data.byId) ? data.byId : {};
    document.querySelectorAll(".qb-place-ctl").forEach((host) => {
      const id = host.dataset.placeId || "";
      if (!id) return;
      const hit = locationsById[id];
      if (hit && (hit.path || hit.label)) {
        host.dataset.placeLabel = hit.path || hit.label || "";
        syncPlaceDisplay(host);
      }
    });
  }

  function closePlacePopups(except) {
    document.querySelectorAll(".qb-place-pop").forEach((pop) => {
      if (except && pop === except) return;
      pop.remove();
    });
  }

  const TELEPORT_UP_ID = "up";
  const TELEPORT_UP_LABEL = "на рівень вище";

  function isTeleportPlaceHost(host) {
    if (!host) return false;
    if (String(host.dataset.placeKind || "").trim() === "teleport") return true;
    const root = host.closest(".text, .note");
    if (!root) return false;
    const plain = (root.textContent || "").replace(/\s+/g, " ").trim();
    return /^Телепорт\s*:/i.test(plain);
  }

  function placeDisplayLabel(host) {
    const id = String(host.dataset.placeId || "").trim();
    if (id === TELEPORT_UP_ID) return TELEPORT_UP_LABEL;
    let label = String(host.dataset.placeLabel || "").trim();
    if (!label && id && locationsById[id]) {
      label = locationsById[id].path || locationsById[id].label || "";
    }
    if (!label) label = id;
    return label;
  }

  function syncPlaceDisplay(host) {
    const value = host.querySelector(".qb-place-value");
    if (!value) return;
    const text = placeDisplayLabel(host);
    const empty = !String(host.dataset.placeId || "").trim();
    value.textContent = text || "Не обрано";
    value.classList.toggle("is-empty", empty);
    value.title = String(host.dataset.placeId || "");
  }

  function filterLocationNodes(nodes, query) {
    const q = String(query || "")
      .trim()
      .toLowerCase();
    if (!q) return nodes || [];
    const out = [];
    (nodes || []).forEach((node) => {
      const kids = filterLocationNodes(node.children || [], q);
      const hay = `${node.label || ""} ${node.id || ""} ${node.path || ""}`.toLowerCase();
      if (hay.includes(q) || kids.length) {
        out.push({ ...node, children: kids, _forceOpen: true });
      }
    });
    return out;
  }

  function buildPlaceTree(nodes, state, depth) {
    const list = document.createElement("div");
    list.className = "qb-place-tree";
    (nodes || []).forEach((node) => {
      const row = document.createElement("div");
      row.className = "qb-place-row";
      row.style.paddingLeft = `${8 + depth * 14}px`;
      const hasKids = Array.isArray(node.children) && node.children.length > 0;
      const canPick = !!(node.id && String(node.id).trim());
      const nodeId = String(node.id || "").trim();

      const twist = document.createElement("button");
      twist.type = "button";
      twist.className = "qb-place-twist";
      twist.textContent = hasKids ? "▸" : "";
      twist.disabled = !hasKids;
      row.appendChild(twist);

      const label = document.createElement("button");
      label.type = "button";
      label.className =
        "qb-place-node" +
        (canPick ? " is-pickable" : "") +
        (canPick && nodeId === state.pendingId ? " is-selected" : "");
      label.textContent = node.label || node.id || "—";
      if (node.id) label.title = node.id;
      else if (hasKids) label.title = "Відкрити";
      if (canPick) label.dataset.placeId = nodeId;
      row.appendChild(label);

      list.appendChild(row);

      let childWrap = null;
      if (hasKids) {
        childWrap = buildPlaceTree(node.children, state, depth + 1);
        // Use a class — QWebEngine's flex styles override the [hidden] attribute.
        const startOpen = !!node._forceOpen;
        childWrap.classList.toggle("is-collapsed", !startOpen);
        if (startOpen) twist.textContent = "▾";
        list.appendChild(childWrap);
        twist.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          const willOpen = childWrap.classList.contains("is-collapsed");
          childWrap.classList.toggle("is-collapsed", !willOpen);
          twist.textContent = willOpen ? "▾" : "▸";
        });
      }

      if (canPick) {
        label.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          state.pendingId = nodeId;
          state.pendingLabel = String(node.path || node.label || "").trim();
          state.pop.querySelectorAll(".qb-place-node.is-selected").forEach((el) => {
            el.classList.remove("is-selected");
          });
          label.classList.add("is-selected");
          if (state.okBtn) state.okBtn.disabled = !state.pendingId;
          if (state.preview) {
            state.preview.textContent = state.pendingLabel || state.pendingId || "—";
          }
        });
      } else if (hasKids) {
        label.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          twist.click();
        });
      }
    });
    return list;
  }

  function openPlacePopup(host, anchor) {
    closePlacePopups();
    const pop = document.createElement("div");
    pop.className = "qb-place-pop";
    pop.contentEditable = "false";

    const state = {
      pop,
      pendingId: String(host.dataset.placeId || "").trim(),
      pendingLabel: String(host.dataset.placeLabel || placeDisplayLabel(host) || "").trim(),
      okBtn: null,
      preview: null,
    };

    const search = document.createElement("input");
    search.type = "search";
    search.className = "qb-place-search";
    search.placeholder = "Пошук локації…";
    pop.appendChild(search);

    const preview = document.createElement("div");
    preview.className = "qb-place-preview";
    preview.textContent = state.pendingLabel || state.pendingId || "Оберіть локацію в дереві";
    state.preview = preview;
    pop.appendChild(preview);

    const body = document.createElement("div");
    body.className = "qb-place-body";
    pop.appendChild(body);

    const footer = document.createElement("div");
    footer.className = "qb-place-footer";
    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "qb-place-cancel";
    cancelBtn.textContent = "Скасувати";
    const okBtn = document.createElement("button");
    okBtn.type = "button";
    okBtn.className = "qb-place-ok";
    okBtn.textContent = "OK";
    okBtn.disabled = !state.pendingId;
    state.okBtn = okBtn;
    footer.appendChild(cancelBtn);
    footer.appendChild(okBtn);
    pop.appendChild(footer);

    const isTeleport = isTeleportPlaceHost(host);
    const rebuild = () => {
      body.replaceChildren();
      let nodes = locationsTree.slice();
      if (isTeleport) {
        nodes = [
          {
            id: TELEPORT_UP_ID,
            label: TELEPORT_UP_LABEL,
            path: TELEPORT_UP_LABEL,
            children: [],
          },
          ...nodes,
        ];
      }
      if (!nodes.length) {
        const empty = document.createElement("div");
        empty.className = "qb-place-hint";
        empty.textContent = "Немає docs/locations.json у корені проєкту";
        body.appendChild(empty);
        return;
      }
      const filtered = filterLocationNodes(nodes, search.value);
      if (!filtered.length) {
        const empty = document.createElement("div");
        empty.className = "qb-place-hint";
        empty.textContent = "Нічого не знайдено";
        body.appendChild(empty);
        return;
      }
      body.appendChild(buildPlaceTree(filtered, state, 0));
    };
    rebuild();
    search.addEventListener("input", rebuild);

    cancelBtn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      closePlacePopups();
    });
    okBtn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (!state.pendingId) return;
      host.dataset.placeId = state.pendingId;
      host.dataset.placeLabel = state.pendingLabel || state.pendingId;
      syncPlaceDisplay(host);
      closePlacePopups();
      notifyWidgetEdit(host);
    });

    document.body.appendChild(pop);
    const rect = anchor.getBoundingClientRect();
    const width = Math.min(380, Math.max(280, window.innerWidth - 24));
    let left = rect.left;
    if (left + width > window.innerWidth - 8) left = Math.max(8, window.innerWidth - width - 8);
    let top = rect.bottom + 6;
    pop.style.width = `${width}px`;
    pop.style.left = `${left}px`;
    pop.style.top = `${top}px`;
    requestAnimationFrame(() => {
      const h = pop.getBoundingClientRect().height;
      if (top + h > window.innerHeight - 8) {
        pop.style.top = `${Math.max(8, rect.top - h - 6)}px`;
      }
    });
    search.focus();

    const onDoc = (ev) => {
      if (pop.contains(ev.target) || host.contains(ev.target)) return;
      closePlacePopups();
      document.removeEventListener("mousedown", onDoc, true);
    };
    document.addEventListener("mousedown", onDoc, true);
  }

  function hydratePlace(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-place-ctl");
    if (isTeleportPlaceHost(host)) host.dataset.placeKind = "teleport";
    let id = String(host.dataset.placeId || "").trim();
    if (!id) id = String(host.textContent || "").trim();
    if (id) host.dataset.placeId = id;
    if (id === TELEPORT_UP_ID) {
      host.dataset.placeLabel = TELEPORT_UP_LABEL;
    } else if (!host.dataset.placeLabel && id && locationsById[id]) {
      host.dataset.placeLabel = locationsById[id].path || locationsById[id].label || "";
    }
    host.replaceChildren();

    const value = document.createElement("span");
    value.className = "qb-place-value" + (id ? "" : " is-empty");
    value.textContent = placeDisplayLabel(host) || "Не обрано";
    value.title = id || "";
    host.appendChild(value);

    const add = document.createElement("button");
    add.type = "button";
    add.className = "button-add qb-place-add";
    add.textContent = "+";
    add.title = "Обрати локацію";
    add.addEventListener("mousedown", (ev) => ev.preventDefault());
    add.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      openPlacePopup(host, add);
    });
    host.appendChild(add);
  }

  let projectNpcNames = [];

  function setNpcNamesData(names) {
    projectNpcNames = Array.isArray(names)
      ? names.map((n) => String(n || "").trim()).filter(Boolean)
      : [];
    document.querySelectorAll(".qb-npc-pick").forEach((host) => {
      if (host.dataset.wired === "1") {
        delete host.dataset.wired;
        hydrateNpcPick(host);
      }
    });
  }

  function selectedNpcSet(host) {
    return new Set(
      String(host.dataset.selected || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
    );
  }

  function hydrateNpcPick(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-npc-pick");
    const selected = selectedNpcSet(host);
    host.replaceChildren();

    const wrap = document.createElement("span");
    wrap.className = "qb-npc-pick-chips";
    const names = projectNpcNames.length
      ? projectNpcNames
      : [...selected].sort((a, b) => a.localeCompare(b, "uk"));
    if (!names.length) {
      const empty = document.createElement("span");
      empty.className = "qb-npc-pick-empty";
      empty.textContent = "немає інших NPC у проєкті";
      wrap.appendChild(empty);
    } else {
      names.forEach((name) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "qb-npc-chip" + (selected.has(name) ? " is-on" : "");
        btn.textContent = name;
        btn.dataset.npc = name;
        btn.addEventListener("mousedown", (ev) => ev.preventDefault());
        btn.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          const set = selectedNpcSet(host);
          if (set.has(name)) set.delete(name);
          else set.add(name);
          host.dataset.selected = [...set].join(",");
          btn.classList.toggle("is-on", set.has(name));
          notifyWidgetEdit(host);
        });
        wrap.appendChild(btn);
      });
    }
    host.appendChild(wrap);
  }

  function hydrateQuestLink(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-quest-link");
    const label = (host.textContent || "").trim() || host.dataset.questId || "Квест";
    host.textContent = label;
    host.title = host.dataset.questPath || "";
    host.addEventListener("mousedown", (ev) => ev.preventDefault());
    host.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const rel = String(host.dataset.questPath || "").trim();
      if (!rel || !bridge || typeof bridge.openNpcQuest !== "function") return;
      bridge.openNpcQuest(rel);
    });
  }

  function hydrateLaunchHours(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-launch-hours");
    host.addEventListener("mousedown", (ev) => ev.stopPropagation());

    const digits = (raw, maxLen) => String(raw || "").replace(/\D/g, "").slice(0, maxLen);

    const makeCell = (key, max, placeholder) => {
      const field = document.createElement("input");
      field.type = "text";
      field.inputMode = "numeric";
      field.maxLength = max;
      field.className = "qb-launch-hours-cell";
      field.autocomplete = "off";
      field.spellcheck = false;
      field.placeholder = placeholder;
      field.value = digits(host.dataset[key], max);
      field.title = key === "h" ? "Години" : "Хвилини";
      field.addEventListener("mousedown", (e) => e.stopPropagation());
      field.addEventListener("click", (e) => e.stopPropagation());
      field.addEventListener("input", () => {
        const raw = digits(field.value, max);
        field.value = raw;
        host.dataset[key] = raw;
        field.classList.toggle("is-set", !!raw);
        notifyWidgetEdit(host);
        if (key === "h" && raw.length >= max) {
          const mins = host.querySelector(".qb-launch-hours-cell[data-part='m']");
          if (mins) {
            mins.focus();
            mins.select();
          }
        }
      });
      field.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          field.blur();
          return;
        }
        if (e.key === ":" || e.key === ";") {
          e.preventDefault();
          if (key === "h") {
            const mins = host.querySelector(".qb-launch-hours-cell[data-part='m']");
            if (mins) {
              mins.focus();
              mins.select();
            }
          }
          return;
        }
        if (e.key === "Backspace" && !field.value && key === "m") {
          e.preventDefault();
          const hours = host.querySelector(".qb-launch-hours-cell[data-part='h']");
          if (hours) {
            hours.focus();
            hours.select();
          }
        }
      });
      field.addEventListener("blur", () => {
        let raw = digits(field.value, max);
        if (raw === "") {
          host.dataset[key] = "";
          field.classList.remove("is-set");
          return;
        }
        let n = Number(raw);
        if (!Number.isFinite(n)) n = 0;
        if (key === "h") n = Math.max(0, Math.min(23, n));
        else n = Math.max(0, Math.min(59, n));
        raw = String(n).padStart(2, "0");
        field.value = raw;
        host.dataset[key] = raw;
        field.classList.add("is-set");
        notifyWidgetEdit(host);
      });
      field.dataset.part = key;
      field.classList.toggle("is-set", !!field.value);
      return field;
    };

    host.innerHTML = "";
    const hours = makeCell("h", 2, "00");
    const colon = document.createElement("span");
    colon.className = "qb-launch-hours-colon";
    colon.textContent = ":";
    colon.setAttribute("aria-hidden", "true");
    const mins = makeCell("m", 2, "00");
    host.appendChild(hours);
    host.appendChild(colon);
    host.appendChild(mins);
  }

  function hydrateWidgets(root) {
    if (!root) return;
    root.querySelectorAll(".qb-days").forEach(hydrateDays);
    root.querySelectorAll(".qb-period").forEach(hydratePeriod);
    root.querySelectorAll(".qb-when-row").forEach(applyPeriodDayHighlight);
    root.querySelectorAll(".qb-clock-range").forEach(hydrateClockRange);
    root.querySelectorAll(".qb-time-ctl").forEach(hydrateTime);
    root.querySelectorAll(".qb-launch-hours").forEach(hydrateLaunchHours);
    root.querySelectorAll(".qb-stat-ctl").forEach(hydrateStat);
    root.querySelectorAll(".qb-place-ctl").forEach(hydratePlace);
    root.querySelectorAll(".qb-npc-pick").forEach(hydrateNpcPick);
    root.querySelectorAll(".qb-quest-link").forEach(hydrateQuestLink);
    hydrateStatUnits(root);
    hydrateStatItemFields(root);
    ensureStatAdders(root);
  }

  /** Pull live control values into data-* before cloneNode (select/input values do not clone). */
  function syncLiveWidgets(root) {
    if (!root) return;
    root.querySelectorAll(".qb-days").forEach((host) => {
      const row = whenRowOf(host);
      const period = row && row.querySelector(".qb-period");
      const periodVal = period ? String(period.dataset.value || "").trim() : "";
      // Period highlight uses .is-period — do not fold those into data-selected.
      if (periodVal) {
        host.dataset.selected = "";
        return;
      }
      const on = [...host.querySelectorAll(".qb-day-chip.is-on")].map((b) => b.dataset.day);
      host.dataset.selected = on.join(",");
    });
    root.querySelectorAll(".qb-period").forEach((host) => {
      if (host.dataset.value == null) host.dataset.value = "";
    });
    root.querySelectorAll(".qb-clock-range").forEach((host) => {
      ["fromH", "fromM", "toH", "toM"].forEach((part) => {
        const sel = host.querySelector(`select[data-part='${part}']`);
        if (!sel) return;
        const val = sel.value || "00";
        host.dataset[part] = val;
        // Persist selection into attributes so a clone keeps the chosen option.
        [...sel.options].forEach((opt) => {
          if (opt.value === val) opt.setAttribute("selected", "selected");
          else opt.removeAttribute("selected");
        });
      });
    });
    root.querySelectorAll(".qb-time-ctl").forEach((host) => {
      const field = host.querySelector(".qb-time-btn");
      if (!field) return;
      const raw = String(field.value || "").replace(/\D/g, "").slice(0, 4);
      if (raw) host.dataset.value = raw;
      else if (field.classList.contains("is-edit")) host.dataset.value = "";
    });
    root.querySelectorAll(".qb-launch-hours").forEach((host) => {
      const hours = host.querySelector(".qb-launch-hours-cell[data-part='h']");
      const mins = host.querySelector(".qb-launch-hours-cell[data-part='m']");
      if (hours) host.dataset.h = String(hours.value || "").replace(/\D/g, "").slice(0, 2);
      if (mins) host.dataset.m = String(mins.value || "").replace(/\D/g, "").slice(0, 2);
    });
    root.querySelectorAll(".qb-stat-ctl").forEach((host) => {
      const opBtn = host.querySelector(".qb-stat-op-btn");
      const num = host.querySelector(".qb-stat-num");
      const itemText = host.querySelector(".qb-stat-item-text");
      if (opBtn && (opBtn.textContent === "+" || opBtn.textContent === "-")) {
        host.dataset.op = opBtn.textContent;
      } else if (!host.dataset.op && !host.classList.contains("qb-stat-item-ctl")) {
        host.dataset.op = "+";
      }
      if (num) host.dataset.a = num.value || "";
      if (itemText) host.dataset.item = (itemText.value || "").trim();
      delete host.dataset.b;
    });
    root.querySelectorAll(".qb-place-ctl").forEach((host) => {
      const id = String(host.dataset.placeId || "").trim();
      const label = String(host.dataset.placeLabel || "").trim();
      host.dataset.placeId = id;
      if (label) host.dataset.placeLabel = label;
    });
    root.querySelectorAll(".qb-npc-pick").forEach((host) => {
      const on = [...host.querySelectorAll(".qb-npc-chip.is-on")].map((b) => b.dataset.npc);
      if (on.length) host.dataset.selected = on.join(",");
      else if (host.dataset.selected == null) host.dataset.selected = "";
    });
  }

  function freezeWidgets(root) {
    if (!root) return;
    // Trust data-* (synced on the live DOM before clone). Do not read cloned form controls.
    root.querySelectorAll(".qb-period-pop").forEach((pop) => pop.remove());
    root.querySelectorAll(".qb-place-pop").forEach((pop) => pop.remove());
    root.querySelectorAll(".qb-stat-op-pop, .qb-stat-op-menu").forEach((pop) => pop.remove());
    root.querySelectorAll(".qb-stat-op-wrap.is-open").forEach((el) => el.classList.remove("is-open"));
    root.querySelectorAll(".qb-time-ribbon").forEach((pop) => pop.remove());
    root.querySelectorAll(".qb-place-ctl").forEach((host) => {
      const id = String(host.dataset.placeId || "").trim();
      host.replaceChildren();
      host.textContent = id;
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-days").forEach((host) => {
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-period").forEach((host) => {
      const value = host.dataset.value || "";
      host.replaceChildren();
      host.removeAttribute("data-wired");
      host.dataset.value = value;
    });
    root.querySelectorAll(".qb-clock-range").forEach((host) => {
      ["fromH", "fromM", "toH", "toM"].forEach((part) => {
        if (!String(host.dataset[part] || "").trim()) host.dataset[part] = "00";
      });
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-time-ctl").forEach((host) => {
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-launch-hours").forEach((host) => {
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-npc-pick").forEach((host) => {
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-quest-link").forEach((host) => {
      const label = (host.textContent || "").trim() || host.dataset.questId || "Квест";
      host.replaceChildren();
      host.textContent = label;
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-stat-ctl").forEach((host) => {
      if (!host.dataset.op && !host.classList.contains("qb-stat-item-ctl")) {
        host.dataset.op = "+";
      }
      delete host.dataset.b;
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    // Turn live + buttons back into placeholders so markdown stays stable.
    root.querySelectorAll("button.stat-add").forEach((btn) => {
      const slot = document.createElement("span");
      slot.className = "qb-stat-add";
      slot.contentEditable = "false";
      slot.dataset.bag = btn.dataset.bag || "owner";
      btn.replaceWith(slot);
    });
  }

  function extractStatUnitsHtml(html) {
    const tmp = document.createElement("div");
    tmp.innerHTML = String(html || "");
    freezeWidgets(tmp);
    const units = [...tmp.querySelectorAll(".qb-stat-unit")];
    if (!units.length) return "";
    return units.map((u) => u.outerHTML).join("");
  }

  function insertHtmlAtCaret(html) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return false;
    const range = sel.getRangeAt(0);
    range.deleteContents();
    const tip = document.createElement("div");
    tip.innerHTML = html;
    const frag = document.createDocumentFragment();
    let node;
    let last = null;
    while ((node = tip.firstChild)) last = frag.appendChild(node);
    range.insertNode(frag);
    if (last) {
      range.setStartAfter(last);
      range.collapse(true);
      sel.removeAllRanges();
      sel.addRange(range);
    }
    return true;
  }

  function extractClipboardFragment(html) {
    if (!html) return "";
    const frag = html.match(/<!--StartFragment-->([\s\S]*?)<!--EndFragment-->/i);
    if (frag) return frag[1];
    const tmp = document.createElement("template");
    tmp.innerHTML = html;
    const body = tmp.content.querySelector("body");
    return body ? body.innerHTML : tmp.innerHTML;
  }

  function isBackgroundStyleProp(prop) {
    const p = String(prop || "").trim().toLowerCase();
    return (
      p === "background" ||
      p.startsWith("background-") ||
      p === "mso-highlight" ||
      p === "mso-shading"
    );
  }

  function stripNodeBackground(node) {
    if (!node || node.nodeType !== 1) return;
    if (
      node.classList?.contains("quest-button") ||
      node.classList?.contains("quest-if") ||
      node.classList?.contains("qb-stat-unit") ||
      node.classList?.contains("qb-stat-ctl") ||
      node.classList?.contains("qb-stat-values") ||
      node.classList?.contains("qb-time-ctl") ||
      node.classList?.contains("qb-time-unit") ||
      node.classList?.contains("qb-clock-range") ||
      node.classList?.contains("qb-clock-cell") ||
      node.classList?.contains("qb-launch-hours") ||
      node.classList?.contains("qb-launch-hours-cell") ||
      node.classList?.contains("qb-launch-hours-colon") ||
      node.classList?.contains("button-add")
    ) {
      return;
    }
    node.removeAttribute("bgcolor");
    const styleAttr = node.getAttribute("style");
    if (styleAttr) {
      const cleaned = styleAttr
        .split(";")
        .map((part) => part.trim())
        .filter((part) => {
          if (!part) return false;
          const prop = part.split(":")[0];
          return !isBackgroundStyleProp(prop);
        })
        .join("; ");
      if (cleaned) node.setAttribute("style", cleaned);
      else node.removeAttribute("style");
    }
    if (node.style) {
      node.style.removeProperty("background");
      node.style.removeProperty("background-color");
      node.style.removeProperty("background-image");
    }
  }

  function stripPasteBackground(html) {
    const tip = document.createElement("div");
    tip.innerHTML = extractClipboardFragment(html);
    tip.querySelectorAll("*").forEach(stripNodeBackground);
    tip.querySelectorAll("mark").forEach((mark) => {
      stripNodeBackground(mark);
      const style = (mark.getAttribute("style") || "").trim();
      if (!style && !mark.className) {
        mark.replaceWith(...Array.from(mark.childNodes));
      }
    });
    return tip.innerHTML;
  }

  function clearSelectionFill() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return;
    document.execCommand("styleWithCSS", false, true);
    try {
      document.execCommand("hiliteColor", false, "transparent");
    } catch (_err) {
      /* ignore */
    }
    try {
      document.execCommand("backColor", false, "transparent");
    } catch (_err) {
      /* ignore */
    }
    const range = sel.getRangeAt(0);
    const root = range.commonAncestorContainer;
    const el = root.nodeType === 1 ? root : root.parentElement;
    if (!el) return;
    const nodes = [el, ...el.querySelectorAll("*")];
    nodes.forEach((node) => {
      try {
        if (!sel.containsNode(node, true)) return;
      } catch (_err) {
        return;
      }
      stripNodeBackground(node);
    });
    syncActiveEditable();
  }

  document.addEventListener(
    "mousedown",
    (ev) => {
      if (ev.target.closest(".qb-period-pop") || ev.target.closest(".qb-period-btn")) return;
      closePeriodPopups();
    },
    true
  );

  document.addEventListener("copy", (ev) => {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return;
    const anchor = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (!anchor || !anchor.closest?.(".text, .note")) return;
    const range = sel.getRangeAt(0);
    const box = document.createElement("div");
    box.appendChild(range.cloneContents());
    if (!box.querySelector(".qb-stat-unit, .qb-stat-ctl")) return;
    const html = extractStatUnitsHtml(box.innerHTML) || box.innerHTML;
    const plain = box.textContent.replace(/\s+/g, " ").trim();
    ev.preventDefault();
    ev.clipboardData.setData("text/html", html);
    ev.clipboardData.setData("text/plain", plain);
  });

  function paintButtons(html) {
    let out = String(html || "");
    // Condition operators before **buttons** so stars inside conditions stay plain.
    // Optional leading #hex sets the condition text color: ⟨if #FFDC49 Хтивість ≥ 50⟩
    out = out.replace(/⟨if\s*([^⟩]*?)⟩/gi, (full, body) => {
      let raw = String(body).replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();
      let color = "";
      const colored = raw.match(/^(#[0-9A-Fa-f]{3,8})\s+(.+)$/);
      if (colored) {
        color = colored[1];
        raw = colored[2].trim();
      }
      if (!raw) raw = "умова";
      const style = color ? ` style="color:${color}"` : "";
      const data = color ? ` data-color="${color}"` : "";
      return (
        `<span class="quest-if" contenteditable="false"${data}>` +
        `<span class="quest-if-op">if</span>` +
        `<span class="quest-if-cond"${style}>${escapeHtml(raw)}</span>` +
        `</span>`
      );
    });
    out = out.replace(/\*\*([^*\n]+?)\*\*/g, (full, label) => {
      const clean = String(label).replace(/<[^>]+>/g, "").trim();
      if (!clean) return full;
      return `<span class="quest-button" contenteditable="false">${escapeHtml(clean)}</span>`;
    });
    return out;
  }

  function cssColorToHex(css) {
    const value = String(css || "").trim();
    if (!value) return "";
    if (value.startsWith("#")) {
      if (value.length === 4) {
        return `#${value[1]}${value[1]}${value[2]}${value[2]}${value[3]}${value[3]}`.toUpperCase();
      }
      return value.toUpperCase();
    }
    const m = value.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
    if (!m) return "";
    const hex = (n) => Number(n).toString(16).padStart(2, "0");
    return `#${hex(m[1])}${hex(m[2])}${hex(m[3])}`.toUpperCase();
  }

  function ifConditionText(chip) {
    if (!chip) return "";
    const cond = chip.querySelector?.(".quest-if-cond");
    let text = (cond ? cond.textContent : chip.textContent || "")
      .replace(/^if\s+/i, "")
      .replace(/\s+/g, " ")
      .trim();
    // Never treat a stored color token as part of the condition label.
    text = text.replace(/^#[0-9A-Fa-f]{3,8}\s+/, "");
    return text;
  }

  function ifChipColor(chip) {
    if (!chip) return "";
    if (chip.dataset && chip.dataset.color) return chip.dataset.color;
    const cond = chip.querySelector?.(".quest-if-cond");
    return cond ? cssColorToHex(cond.style.color) : "";
  }

  function applyIfColor(chip, hex) {
    const cond = chip.querySelector(".quest-if-cond");
    if (hex) {
      chip.dataset.color = hex;
      if (cond) cond.style.color = hex;
    } else {
      delete chip.dataset.color;
      if (cond) cond.style.color = "";
    }
    syncButtonHost(chip);
  }

  function serializeIfChip(chip) {
    const text = ifConditionText(chip) || chip.dataset?.prevLabel || "умова";
    const color = ifChipColor(chip);
    if (color) return `⟨if ${color} ${text}⟩`;
    return `⟨if ${text}⟩`;
  }

  function markLitButtons(el) {
    if (!el) return;
    el.querySelectorAll(".quest-button").forEach((btn) => btn.classList.remove("quest-button-lit"));
    el.querySelectorAll(".quest-if").forEach((iff) => {
      let node = iff.nextSibling;
      while (node) {
        if (node.nodeType === 1) {
          if (node.classList.contains("quest-button")) {
            node.classList.add("quest-button-lit");
            break;
          }
          if (
            node.classList.contains("quest-if") ||
            node.classList.contains("button-add")
          ) {
            break;
          }
        } else if (node.nodeType === 3 && (node.nodeValue || "").replace(/\u00a0/g, " ").trim()) {
          break;
        }
        node = node.nextSibling;
      }
    });
  }

  function wireButtonRow(el) {
    if (!el) return;
    el.querySelectorAll(".quest-button").forEach(wireQuestButton);
    el.querySelectorAll(".quest-if").forEach(wireQuestIf);
    markLitButtons(el);
  }

  function syncButtonHost(chip) {
    const host =
      (chip.parentElement &&
        chip.parentElement.closest(".text, .dd-title, .item-text, .heading, .note")) ||
      chip.parentElement;
    if (!host) return;
    host.dispatchEvent(new InputEvent("input", { bubbles: true }));
  }

  function chipLabelText(chip) {
    return (chip && chip.textContent ? chip.textContent : "").replace(/\s+/g, " ").trim();
  }

  function commitChipLabel(chip, label) {
    const clean = String(label || "").replace(/\s+/g, " ").trim() || "Кнопка";
    chip.textContent = clean;
    chip.dataset.prevLabel = clean;
    syncButtonHost(chip);
    return clean;
  }

  function finishButtonEdit(chip) {
    if (!chip || chip.dataset.editing !== "1") return;
    chip.dataset.editing = "0";
    chip.contentEditable = "false";
    let label = chipLabelText(chip);
    if (!label) label = chip.dataset.prevLabel || "Кнопка";
    // Keep a single text node inside — never unwrap the chip.
    commitChipLabel(chip, label);
    delete chip.dataset.prevLabel;
  }

  function flushEditingChips() {
    document.querySelectorAll('.quest-button[data-editing="1"]').forEach((chip) => {
      finishButtonEdit(chip);
    });
    document.querySelectorAll('.quest-if[data-editing="1"]').forEach((chip) => {
      finishIfEdit(chip);
    });
  }

  function commitIfCondition(chip, label) {
    const clean = String(label || "").replace(/\s+/g, " ").trim() || "умова";
    let cond = chip.querySelector(".quest-if-cond");
    if (!cond) {
      cond = document.createElement("span");
      cond.className = "quest-if-cond";
      chip.appendChild(cond);
    }
    cond.textContent = clean;
    chip.dataset.prevLabel = clean;
    syncButtonHost(chip);
    return clean;
  }

  function finishIfEdit(chip) {
    if (!chip || chip.dataset.editing !== "1") return;
    chip.dataset.editing = "0";
    const cond = chip.querySelector(".quest-if-cond");
    if (cond) cond.contentEditable = "false";
    let label = ifConditionText(chip);
    if (!label) label = chip.dataset.prevLabel || "умова";
    commitIfCondition(chip, label);
    delete chip.dataset.prevLabel;
  }

  function wireQuestIf(chip) {
    if (!chip || chip.dataset.wired) return;
    chip.dataset.wired = "1";
    chip.contentEditable = "false";
    chip.title = "Подвійний клік — умова. ПКМ — колір тексту";
    if (!chip.querySelector(".quest-if-op")) {
      const op = document.createElement("span");
      op.className = "quest-if-op";
      op.textContent = "if";
      chip.insertBefore(op, chip.firstChild);
    }
    let cond = chip.querySelector(".quest-if-cond");
    if (!cond) {
      cond = document.createElement("span");
      cond.className = "quest-if-cond";
      const leftover = (chip.textContent || "").replace(/^if\s*/i, "").trim() || "умова";
      Array.from(chip.childNodes).forEach((n) => {
        if (!(n.nodeType === 1 && n.classList.contains("quest-if-op"))) n.remove();
      });
      cond.textContent = leftover;
      chip.appendChild(cond);
    }
    cond.contentEditable = "false";
    chip.addEventListener("dblclick", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const field = chip.querySelector(".quest-if-cond") || chip;
      chip.dataset.prevLabel = ifConditionText(chip) || "умова";
      chip.dataset.editing = "1";
      field.contentEditable = "true";
      field.focus();
      const range = document.createRange();
      range.selectNodeContents(field);
      const sel = window.getSelection();
      if (!sel) return;
      sel.removeAllRanges();
      sel.addRange(range);
    });
    chip.addEventListener("focusout", (ev) => {
      if (chip.contains(ev.relatedTarget)) return;
      finishIfEdit(chip);
    });
    chip.addEventListener("keydown", (ev) => {
      if (chip.dataset.editing !== "1") return;
      if (ev.key === "Enter") {
        ev.preventDefault();
        ev.stopPropagation();
        finishIfEdit(chip);
        return;
      }
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        commitIfCondition(chip, chip.dataset.prevLabel || "умова");
        chip.dataset.editing = "0";
        const field = chip.querySelector(".quest-if-cond");
        if (field) field.contentEditable = "false";
        delete chip.dataset.prevLabel;
        syncButtonHost(chip);
        return;
      }
      ev.stopPropagation();
    });
    chip.addEventListener("input", () => {
      if (chip.dataset.editing !== "1") return;
      const label = ifConditionText(chip);
      if (label) chip.dataset.prevLabel = label;
      syncButtonHost(chip);
    });
    chip.addEventListener("mousedown", (ev) => {
      if (ev.detail > 1) ev.preventDefault();
    });
    chip.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      openIfChipMenu(ev.clientX, ev.clientY, chip);
    });
  }

  function makeQuestIf(condition) {
    const chip = document.createElement("span");
    chip.className = "quest-if";
    const op = document.createElement("span");
    op.className = "quest-if-op";
    op.textContent = "if";
    const cond = document.createElement("span");
    cond.className = "quest-if-cond";
    cond.textContent = String(condition || "").trim() || "Хтивість ≥ 50";
    chip.appendChild(op);
    chip.appendChild(cond);
    wireQuestIf(chip);
    return chip;
  }

  function placeCaretInChip(chip, atEnd) {
    const sel = window.getSelection();
    if (!sel) return;
    const end = document.createRange();
    end.selectNodeContents(chip);
    end.collapse(!!atEnd);
    sel.removeAllRanges();
    sel.addRange(end);
  }

  function wireQuestButton(chip) {
    if (!chip || chip.dataset.wired) return;
    chip.dataset.wired = "1";
    chip.contentEditable = "false";
    chip.title = "Подвійний клік — змінити назву";
    chip.addEventListener("dblclick", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      chip.dataset.prevLabel = chipLabelText(chip) || "Кнопка";
      chip.dataset.editing = "1";
      chip.contentEditable = "true";
      chip.focus();
      const range = document.createRange();
      range.selectNodeContents(chip);
      const sel = window.getSelection();
      if (!sel) return;
      sel.removeAllRanges();
      sel.addRange(range);
    });
    chip.addEventListener("blur", () => finishButtonEdit(chip));
    chip.addEventListener("copy", (ev) => {
      // Never put chip HTML on the clipboard — only the label.
      const sel = window.getSelection();
      const text = (sel && !sel.isCollapsed ? String(sel) : chip.textContent || "")
        .replace(/\s+/g, " ")
        .trim();
      if (!text) return;
      ev.preventDefault();
      ev.stopPropagation();
      ev.clipboardData.setData("text/plain", text);
    });
    chip.addEventListener("cut", (ev) => {
      if (chip.dataset.editing !== "1") {
        ev.preventDefault();
        return;
      }
      const sel = window.getSelection();
      const text = (sel && !sel.isCollapsed ? String(sel) : "").replace(/\s+/g, " ").trim();
      ev.preventDefault();
      ev.stopPropagation();
      if (text) ev.clipboardData.setData("text/plain", text);
      if (sel && !sel.isCollapsed && chip.contains(sel.anchorNode)) {
        sel.deleteFromDocument();
      }
    });
    chip.addEventListener("paste", (ev) => {
      if (chip.dataset.editing !== "1") return;
      ev.preventDefault();
      ev.stopPropagation();
      const text = clipboardPlainLabel(ev);
      if (!text) return;
      // One-shot replace — avoid deleteContents() empty intermediate that
      // used to sync **Кнопка**/**** into the document before the new label.
      commitChipLabel(chip, text);
      placeCaretInChip(chip, true);
    });
    chip.addEventListener("input", () => {
      if (chip.dataset.editing !== "1") return;
      // Keep the document model in sync while typing so a later re-render
      // cannot resurrect the default «Кнопка» label.
      const label = chipLabelText(chip);
      if (label) chip.dataset.prevLabel = label;
      syncButtonHost(chip);
    });
    chip.addEventListener("beforeinput", (ev) => {
      if (chip.dataset.editing !== "1") return;
      // Block actions that would split/remove the chip element.
      if (
        ev.inputType === "insertParagraph" ||
        ev.inputType === "insertLineBreak" ||
        ev.inputType === "insertFromDrop" ||
        ev.inputType === "insertFromPaste"
      ) {
        // paste handled above; block browser HTML paste fallback
        ev.preventDefault();
      }
    });
    chip.addEventListener("keydown", (ev) => {
      if (chip.dataset.editing !== "1") return;
      if (ev.key === "Enter") {
        ev.preventDefault();
        ev.stopPropagation();
        chip.blur();
        return;
      }
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        chip.textContent = chip.dataset.prevLabel || chip.textContent;
        chip.blur();
        return;
      }
      if (ev.key === "Backspace" || ev.key === "Delete") {
        const text = chip.textContent || "";
        const sel = window.getSelection();
        const allSelected =
          sel &&
          !sel.isCollapsed &&
          chip.contains(sel.anchorNode) &&
          chip.contains(sel.focusNode) &&
          String(sel).length >= text.trim().length;
        // Empty chip or full-select delete must not remove the chip from the row.
        if (!text.trim() || allSelected) {
          ev.preventDefault();
          ev.stopPropagation();
          if (allSelected) chip.textContent = "";
          return;
        }
        // Last character: clear text but keep the span.
        if (text.length === 1 && sel && sel.isCollapsed) {
          const atStart = sel.anchorOffset === 0 && ev.key === "Delete";
          const atEnd = sel.anchorOffset >= 1 && ev.key === "Backspace";
          if (atStart || atEnd) {
            ev.preventDefault();
            ev.stopPropagation();
            chip.textContent = "";
            return;
          }
        }
      }
      // Keep host handlers (Enter split, etc.) from seeing in-chip typing.
      ev.stopPropagation();
    });
    chip.addEventListener("mousedown", (ev) => {
      // Keep focus in the editable host on a single click; dblclick still edits.
      if (ev.detail > 1) ev.preventDefault();
    });
    chip.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      openChipMenu(ev.clientX, ev.clientY, chip);
    });
  }

  function makeQuestButton(label, { lit = false } = {}) {
    const chip = document.createElement("span");
    chip.className = lit ? "quest-button quest-button-lit" : "quest-button";
    chip.textContent = String(label || "").trim() || "Кнопка";
    wireQuestButton(chip);
    return chip;
  }

  function insertButtonAfter(el, afterNode, label) {
    const chip = makeQuestButton(label || "Кнопка");
    const spacer = document.createTextNode("\u00a0");
    if (afterNode) {
      afterNode.after(spacer, chip);
    } else {
      el.appendChild(spacer);
      el.appendChild(chip);
    }
    ensureTrailingCommentSlot(el);
    markLitButtons(el);
    el.dispatchEvent(new InputEvent("input", { bubbles: true }));
    chip.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    return chip;
  }

  function insertIfButtonAfter(el, afterNode) {
    const iff = makeQuestIf("Хтивість ≥ 50");
    const btn = makeQuestButton("Кнопка", { lit: true });
    const nodes = [document.createTextNode("\u00a0"), iff, document.createTextNode("\u00a0"), btn];
    if (afterNode) {
      let ref = afterNode;
      nodes.forEach((n) => {
        ref.after(n);
        ref = n;
      });
    } else {
      nodes.forEach((n) => el.appendChild(n));
    }
    ensureTrailingCommentSlot(el);
    markLitButtons(el);
    el.dispatchEvent(new InputEvent("input", { bubbles: true }));
    iff.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    return { iff, btn };
  }

  function lastButtonRowChip(el) {
    const nodes = el.querySelectorAll(".quest-button, .quest-if");
    return nodes.length ? nodes[nodes.length - 1] : null;
  }

  function clipboardPlainLabel(ev) {
    const data = ev.clipboardData || window.clipboardData;
    let text = (data && data.getData("text/plain")) || "";
    text = text.replace(/\s+/g, " ").trim();
    // Strip accidental button markup from Copy.
    text = text.replace(/^\*\*\s*/, "").replace(/\s*\*\*$/, "").trim();
    return text;
  }

  function chipFromSelection(el) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return null;
    const range = sel.getRangeAt(0);
    const nodeOf = (n) => (n && n.nodeType === 1 ? n : n && n.parentElement);
    const startChip = nodeOf(range.startContainer)?.closest?.(".quest-button");
    const endChip = nodeOf(range.endContainer)?.closest?.(".quest-button");
    if (startChip && startChip === endChip && el.contains(startChip)) return startChip;
    if (
      !sel.isCollapsed &&
      range.commonAncestorContainer.nodeType === 1 &&
      range.commonAncestorContainer.classList?.contains("quest-button") &&
      el.contains(range.commonAncestorContainer)
    ) {
      return range.commonAncestorContainer;
    }
    return null;
  }

  function isButtonsField(el) {
    if (!el) return false;
    const text = (el.textContent || "").replace(/\s+/g, " ").trim();
    if (/^Кнопки:/i.test(text) || /^Кнопка:/i.test(text)) return true;
    // Action preset title: «Дія: tap on-> …»
    if (el.classList.contains("dd-title") && /tap\s*on/i.test(text)) return true;
    return false;
  }

  function isLockedStructureBlock(block) {
    if (!block || block.type !== "dropdown") return false;
    const title = String(block.title || "").replace(/\s+/g, " ").trim();
    // Quest step chrome + fixed NPC home strips (Картка / Розклад|фічі / Квести / Івенти / item info).
    return /^(Дія\b|Кінець кроку\b|Картка NPC\b|Розклад\b|Дрібні фічі світу Have It All\b|Квести\b|Івенти\b|item info\b)/i.test(
      title
    );
  }

  function selectionTouchesLockedChrome(el) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return false;
    if (!el.contains(sel.anchorNode) && !el.contains(sel.focusNode)) return false;
    const range = sel.getRangeAt(0);
    const nodes = el.querySelectorAll(".quest-button, .quest-if, .button-add, .stat-add, .qb-stat-unit, .qb-stat-add");
    for (const node of nodes) {
      try {
        if (range.intersectsNode(node)) return true;
      } catch (_err) {
        /* ignore */
      }
    }
    return false;
  }

  function selectionClearsWholeEditable(el) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed || !el) return false;
    const range = sel.getRangeAt(0);
    if (!el.contains(range.commonAncestorContainer) && range.commonAncestorContainer !== el) {
      return false;
    }
    const full = document.createRange();
    full.selectNodeContents(el);
    return (
      range.compareBoundaryPoints(Range.START_TO_START, full) <= 0 &&
      range.compareBoundaryPoints(Range.END_TO_END, full) >= 0
    );
  }

  function guardProtectedEditable(el, ev) {
    if (!el || !ev) return false;
    const deleting =
      ev.key === "Backspace" ||
      ev.key === "Delete" ||
      (ev.inputType && String(ev.inputType).startsWith("delete"));
    if (!deleting) return false;
    if (ev.target?.closest?.(".quest-button")?.dataset?.editing === "1") return false;
    if (selectionTouchesLockedChrome(el)) {
      ev.preventDefault();
      ev.stopPropagation?.();
      return true;
    }
    if (el.classList.contains("dd-title") && selectionClearsWholeEditable(el)) {
      ev.preventDefault();
      ev.stopPropagation?.();
      return true;
    }
    return false;
  }

  function isFormattingOnlySpan(span) {
    // Color/size marks on button-row comments must stay text — not become chips.
    if (!span || span.tagName !== "SPAN") return false;
    if (span.className) return false;
    const style = (span.getAttribute("style") || "").trim();
    if (!style) return true;
    const props = style
      .split(";")
      .map((part) => part.split(":")[0].trim().toLowerCase())
      .filter(Boolean);
    if (!props.length) return true;
    const formatOnly = new Set([
      "color",
      "font-size",
      "font-family",
      "font-weight",
      "font-style",
      "font-variant",
      "text-decoration",
      "text-decoration-line",
      "text-decoration-color",
      "text-decoration-style",
      "letter-spacing",
      "line-height",
      "opacity",
      "-webkit-text-fill-color",
      "-webkit-text-stroke",
      "-webkit-text-stroke-width",
      "-webkit-text-stroke-color",
    ]);
    return props.every((prop) => formatOnly.has(prop));
  }

  function scrubBrokenButtonSpans(el) {
    // Pasted HTML sometimes leaves bare <span style="…"> instead of .quest-button.
    // Do NOT treat foreColor/font spans on comments as chips.
    if (!el || !isButtonsField(el)) return;
    Array.from(el.querySelectorAll("span")).forEach((span) => {
      if (
        span.classList.contains("quest-button") ||
        span.classList.contains("quest-if") ||
        span.classList.contains("quest-if-op") ||
        span.classList.contains("quest-if-cond") ||
        span.classList.contains("button-add")
      ) {
        return;
      }
      if (span.querySelector?.(".quest-button, .quest-if, .button-add")) return;
      if (isFormattingOnlySpan(span)) return;
      const label = (span.textContent || "").replace(/\s+/g, " ").trim();
      if (!label) {
        span.remove();
        return;
      }
      // Only lift spans that look like a single pasted chip (no nested blocks).
      if (span.children.length) return;
      // Chip paste usually carries background/padding/border — require that chrome.
      const style = (span.getAttribute("style") || "").toLowerCase();
      const looksLikeChip =
        /background(-color)?\s*:/.test(style) ||
        /border(-radius)?\s*:/.test(style) ||
        /padding\s*:/.test(style);
      if (!looksLikeChip) return;
      const chip = makeQuestButton(label);
      span.replaceWith(chip);
    });
  }

  function ensureTrailingCommentSlot(el) {
    // Keep a text node after chips so comments can be typed past the buttons.
    if (!el) return;
    const last = el.lastChild;
    if (!last) {
      el.appendChild(document.createTextNode("\u00a0"));
      return;
    }
    if (last.nodeType === 1) {
      el.appendChild(document.createTextNode("\u00a0"));
      return;
    }
    if (last.nodeType === 3 && !(last.nodeValue || "").length) {
      last.nodeValue = "\u00a0";
    }
  }

  function findButtonAddAnchor(el) {
    // Place + right after the «Кнопки:» / «tap on->» label, never after chips/comments.
    let acc = "";
    for (const node of Array.from(el.childNodes)) {
      if (node.nodeType === 1 && node.classList && node.classList.contains("button-add")) {
        continue;
      }
      if (
        node.nodeType === 1 &&
        node.classList &&
        (node.classList.contains("quest-button") || node.classList.contains("quest-if"))
      ) {
        break;
      }
      acc += node.textContent || "";
      const norm = acc.replace(/\s+/g, " ");
      if (
        /Кнопки:\s*$/i.test(norm) ||
        /Кнопка:\s*$/i.test(norm) ||
        /tap\s*on\s*->\s*$/i.test(norm)
      ) {
        return node;
      }
    }
    return null;
  }

  function openButtonAddMenu(x, y, el, afterNode) {
    document.querySelectorAll(".chip-menu").forEach((m) => m.remove());
    const menu = document.createElement("div");
    menu.className = "chip-menu block-menu";
    const addItem = (label, onClick) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "block-menu-item";
      item.textContent = label;
      item.addEventListener("click", () => {
        menu.remove();
        onClick();
      });
      menu.appendChild(item);
    };
    addItem("Кнопка", () => {
      insertButtonAfter(el, afterNode || lastButtonRowChip(el) || el.querySelector(".button-add"), "Кнопка");
    });
    addItem("if → кнопка", () => {
      insertIfButtonAfter(el, afterNode || lastButtonRowChip(el) || el.querySelector(".button-add"));
    });
    document.body.appendChild(menu);
    menu.style.left = `${Math.min(x, window.innerWidth - (menu.offsetWidth || 140) - 8)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - (menu.offsetHeight || 80) - 8)}px`;
    const close = (ev) => {
      if (menu.contains(ev.target)) return;
      menu.remove();
      document.removeEventListener("mousedown", close, true);
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function makeButtonAddControl(el) {
    const add = document.createElement("button");
    add.type = "button";
    add.className = "button-add";
    add.textContent = "+";
    add.title = "Додати кнопку або if → кнопку";
    add.contentEditable = "false";
    add.tabIndex = -1;
    add.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
    });
    add.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      openButtonAddMenu(ev.clientX, ev.clientY, el, lastButtonRowChip(el) || add);
    });
    return add;
  }

  function ensureButtonAdder(el) {
    if (!el || !isButtonsField(el)) return;
    let add = null;
    el.querySelectorAll(".button-add").forEach((node, index) => {
      if (index === 0) add = node;
      else node.remove();
    });
    if (!add) add = makeButtonAddControl(el);
    const anchor = findButtonAddAnchor(el);
    const firstChip = el.querySelector(".quest-button, .quest-if");
    if (anchor) {
      anchor.after(add);
    } else if (firstChip) {
      firstChip.before(add);
    } else if (!el.contains(add)) {
      el.appendChild(add);
    }
    ensureTrailingCommentSlot(el);
    markLitButtons(el);
  }

  function serializeTitleNodes(el) {
    if (!el) return "";
    const clone = el.cloneNode(true);
    clone.querySelectorAll(".button-add").forEach((node) => node.remove());
    clone.querySelectorAll(".quest-if").forEach((chip) => {
      chip.replaceWith(document.createTextNode(serializeIfChip(chip)));
    });
    clone.querySelectorAll(".quest-button").forEach((chip) => {
      let label = (chip.textContent || "").replace(/\s+/g, " ").trim();
      if (!label) label = (chip.dataset.prevLabel || "").trim();
      if (!label) label = "Кнопка";
      chip.replaceWith(document.createTextNode(`**${label}**`));
    });
    // Keep selection colors: <font color> / rgb() → <span style="color:#HEX">.
    clone.querySelectorAll("font[color], [style*='color']").forEach((node) => {
      if (node.classList?.contains("quest-button") || node.classList?.contains("quest-if")) return;
      const raw = node.getAttribute("color") || node.style?.color || "";
      const hex = cssColorToHex(raw);
      if (!hex) return;
      if (node.tagName === "FONT") {
        const span = document.createElement("span");
        span.style.color = hex;
        while (node.firstChild) span.appendChild(node.firstChild);
        node.replaceWith(span);
      } else {
        node.style.color = hex;
      }
    });
    let html = clone.innerHTML.replace(/\u2028|\u2029/g, "");
    if (
      !/<(?:span|b|i|u|font)\b/i.test(html) &&
      !html.includes("**") &&
      !html.includes("⟨if")
    ) {
      return (clone.textContent || "").replace(/\s+/g, " ").trim();
    }
    return html;
  }

  function titleHasSelection(titleEl) {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount || !titleEl) return false;
    const anchor = sel.anchorNode;
    const focus = sel.focusNode;
    return !!(
      anchor &&
      focus &&
      titleEl.contains(anchor) &&
      titleEl.contains(focus)
    );
  }

  function applyTitleColor(block, titleEl, hex) {
    if (!titleEl) return;
    titleEl.focus();
    if (titleHasSelection(titleEl)) {
      document.execCommand("styleWithCSS", false, true);
      document.execCommand("foreColor", false, hex || "#ececec");
      block.title = serializeTitleNodes(titleEl);
      return;
    }
    applyBlockColor(block, titleEl, hex);
    block.title = serializeTitleNodes(titleEl);
  }

  function stripInlineTextColors(el) {
    if (!el) return;
    el.querySelectorAll("[style*='color'], font[color]").forEach((node) => {
      if (node.classList?.contains("quest-button") || node.classList?.contains("quest-if")) return;
      if (node.classList?.contains("quest-if-cond") || node.classList?.contains("quest-if-op")) return;
      if (node.classList?.contains("button-add")) return;
      node.style.removeProperty("color");
      if (node.tagName === "FONT") node.removeAttribute("color");
      if (
        node.tagName === "SPAN" &&
        !node.className &&
        !(node.getAttribute("style") || "").trim() &&
        !node.querySelector?.(".quest-button, .quest-if, .button-add")
      ) {
        node.replaceWith(...Array.from(node.childNodes));
      }
    });
  }

  function applyBlockColor(block, el, hex) {
    block.color = hex || "";
    if (el) {
      stripInlineTextColors(el);
      if (hex) el.style.color = hex;
      else el.style.color = "";
    }
  }

  function editableBlockContext() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return null;
    const node =
      sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (!node) return null;
    const edit = node.closest?.("[contenteditable='true']");
    if (!edit) return null;
    const blockEl = edit.closest?.(".block");
    if (!blockEl) return null;
    const hit = findBlock(doc.blocks, blockEl.dataset.id);
    if (!hit) return null;
    return { edit, block: hit.block };
  }

  function openChipMenu(x, y, chip) {
    document.querySelectorAll(".chip-menu").forEach((el) => el.remove());
    const menu = document.createElement("div");
    menu.className = "chip-menu block-menu";
    const hostOf = () =>
      (chip.parentElement &&
        chip.parentElement.closest(".text, .dd-title, .item-text, .heading, .note")) ||
      chip.parentElement;

    const addItem = (label, onClick) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "block-menu-item";
      item.textContent = label;
      item.addEventListener("click", () => {
        menu.remove();
        onClick();
      });
      menu.appendChild(item);
    };

    addItem("Copy", () => {
      const label = (chip.textContent || "").replace(/\s+/g, " ").trim() || "Кнопка";
      const markup = `**${label}**`;
      shareBlockClipboard([]);
      try {
        navigator.clipboard.writeText(markup);
      } catch (_err) {
        /* WebEngine may deny clipboard */
      }
      const host = hostOf();
      if (host) {
        const copy = makeQuestButton(label);
        chip.after(document.createTextNode("\u00a0"), copy);
        ensureTrailingCommentSlot(host);
        markLitButtons(host);
        host.dispatchEvent(new InputEvent("input", { bubbles: true }));
      }
    });

    addItem("if → кнопка", () => {
      const host = hostOf();
      if (host) insertIfButtonAfter(host, chip);
    });

    document.body.appendChild(menu);
    const w = menu.offsetWidth;
    const h = menu.offsetHeight;
    menu.style.left = `${Math.min(x, window.innerWidth - w - 8)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - h - 8)}px`;
    const close = (ev) => {
      if (menu.contains(ev.target)) return;
      menu.remove();
      document.removeEventListener("mousedown", close, true);
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function openIfChipMenu(x, y, chip) {
    document.querySelectorAll(".chip-menu").forEach((el) => el.remove());
    const menu = document.createElement("div");
    menu.className = "chip-menu block-menu";
    const hostOf = () =>
      (chip.parentElement &&
        chip.parentElement.closest(".text, .dd-title, .item-text, .heading, .note")) ||
      chip.parentElement;
    const addItem = (label, onClick) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "block-menu-item";
      item.textContent = label;
      item.addEventListener("click", () => {
        menu.remove();
        onClick();
      });
      menu.appendChild(item);
    };
    addItem("Колір", () => {
      openColorMenu(chip, (hex) => applyIfColor(chip, hex));
    });
    document.body.appendChild(menu);
    menu.style.left = `${Math.min(x, window.innerWidth - (menu.offsetWidth || 120) - 8)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - (menu.offsetHeight || 60) - 8)}px`;
    const close = (ev) => {
      if (menu.contains(ev.target)) return;
      menu.remove();
      document.removeEventListener("mousedown", close, true);
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function realizeButtonsLive(el) {
    if (!el) return false;
    wireButtonRow(el);
    const serialized = serializeEditable(el);
    const pairs = serialized.match(/\*\*[^*\n]+?\*\*/g) || [];
    const ifMarks = serialized.match(/⟨if\s*[^⟩]*⟩/gi) || [];
    const chips = el.querySelectorAll(".quest-button").length;
    const ifs = el.querySelectorAll(".quest-if").length;
    // Rebuild when new **…** or ⟨if …⟩ markup appears as plain text.
    if (pairs.length > chips || ifMarks.length > ifs) {
      el.innerHTML = prepareHtml(serialized);
      hydrateWidgets(el);
      wireButtonRow(el);
      ensureButtonAdder(el);
      return true;
    }
    // Do not re-seat the + on every keystroke — that made it jump while typing comments.
    return false;
  }

  function chipBeforeCaret(el) {
    const sel = window.getSelection();
    if (!sel || !sel.isCollapsed || !sel.rangeCount) return null;
    const range = sel.getRangeAt(0);
    let node = range.startContainer;
    let offset = range.startOffset;
    if (node === el && offset > 0) {
      const prev = node.childNodes[offset - 1];
      if (prev && prev.classList && prev.classList.contains("quest-button")) return prev;
    }
    if (node.nodeType === 3 && offset === 0) {
      let prev = node.previousSibling;
      while (prev && prev.nodeType === 3 && !(prev.nodeValue || "").length) prev = prev.previousSibling;
      if (prev && prev.classList && prev.classList.contains("quest-button")) return prev;
    }
    if (node.nodeType === 1 && offset > 0) {
      const prev = node.childNodes[offset - 1];
      if (prev && prev.classList && prev.classList.contains("quest-button")) return prev;
    }
    return null;
  }

  function unwrapButtonLosingStar(chip) {
    const label = chip.textContent || "";
    const text = document.createTextNode(`**${label}*`);
    const parent = chip.parentNode;
    chip.replaceWith(text);
    const sel = window.getSelection();
    if (sel && parent) {
      const range = document.createRange();
      range.setStart(text, text.nodeValue.length);
      range.collapse(true);
      sel.removeAllRanges();
      sel.addRange(range);
    }
  }

  function serializeEditable(el) {
    if (!el) return "";
    // Write live select/input values into data-* first — cloneNode loses them.
    syncLiveWidgets(el);
    const cloneEl = el.cloneNode(true);
    // Keep .stat-add — freezeWidgets turns them into .qb-stat-add placeholders.
    cloneEl.querySelectorAll(".button-add:not(.stat-add)").forEach((node) => node.remove());
    freezeWidgets(cloneEl);
    // If chips first so nested spans aren't mistaken for buttons.
    cloneEl.querySelectorAll(".quest-if").forEach((chip) => {
      chip.replaceWith(document.createTextNode(serializeIfChip(chip)));
    });
    cloneEl.querySelectorAll(".quest-button").forEach((chip) => {
      let label = (chip.textContent || "").replace(/\s+/g, " ").trim();
      if (!label) label = (chip.dataset.prevLabel || "").trim();
      if (!label) label = "Кнопка";
      chip.replaceWith(document.createTextNode(`**${label}**`));
    });
    let html = cloneEl.innerHTML
      .replace(/<div><br><\/div>/gi, "<br>")
      .replace(/<div>/gi, "<br>")
      .replace(/<\/div>/gi, "")
      .replace(/\u2028|\u2029/g, "<br>");
    const hasWidget =
      html.includes("qb-days") ||
      html.includes("qb-period") ||
      html.includes("qb-stat-ctl") ||
      html.includes("qb-time-ctl") ||
      html.includes("qb-clock-range") ||
      html.includes("qb-launch-hours") ||
      html.includes("qb-place-ctl") ||
      html.includes("qb-npc-pick") ||
      html.includes("qb-quest-link");
    if (
      !hasWidget &&
      !/<(?:p|span|b|i|u|br|a)\b/i.test(html) &&
      !html.includes("**") &&
      !html.includes("⟨if")
    ) {
      return html.replace(/<br\s*\/?>/gi, "\n").replace(/&nbsp;/g, " ").trim();
    }
    if (!/^<p[\s>]/i.test(html)) html = `<p>${html}</p>`;
    return html;
  }

  function escapeAttr(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/"/g, "&quot;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function escapeHtmlText(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function migrateLocationMarkdown(md, kind) {
    const isTeleport = kind === "teleport";
    const tmp = document.createElement("div");
    tmp.innerHTML = prepareHtml(md);
    const plain = (tmp.textContent || "").replace(/\s+/g, " ").trim();
    const match = isTeleport
      ? plain.match(/^Телепорт:\s*(.*)$/i)
      : plain.match(/^Місце:\s*(.*)$/i);
    const value = match ? String(match[1] || "").trim() : "";
    const hit = value && locationsById[value] ? locationsById[value] : null;
    const label = hit ? hit.path || hit.label || "" : "";
    const head = isTeleport
      ? `<b>Телепорт:</b> `
      : `<span style="color:${FG.yellow};"><b>Місце:</b></span> `;
    const kindAttr = isTeleport ? ` data-place-kind="teleport"` : "";
    const shown =
      isTeleport && value === TELEPORT_UP_ID ? TELEPORT_UP_LABEL : label || value;
    return (
      `<p>${head}` +
      `<span class="qb-place-ctl" contenteditable="false"${kindAttr} ` +
      `data-place-id="${escapeAttr(value)}" data-place-label="${escapeAttr(shown)}">` +
      `${escapeHtmlText(value)}</span></p>`
    );
  }

  function migratePlaceMarkdown(md) {
    return migrateLocationMarkdown(md, "place");
  }

  function migrateTeleportMarkdown(md) {
    return migrateLocationMarkdown(md, "teleport");
  }

  function render() {
    suppress = true;
    try {
      titleEl().value = doc.title || "";
      const root = rootEl();
      root.innerHTML = "";
      if (!doc.blocks.length) {
        const hint = document.createElement("div");
        hint.className = "empty-hint";
        hint.textContent = "Enter у назві починає текст. Або перетягніть блок зліва чи файл справа";
        root.appendChild(hint);
      } else {
        doc.blocks.forEach((block) => root.appendChild(renderBlock(block, 0)));
      }
      applySelectionClasses();
    } finally {
      // Always clear — a throw used to leave suppress=true and freeze all inserts.
      suppress = false;
    }
    requestMediaSoon();
    scheduleNestLayout();
  }

  function renderBlock(block, depth) {
    const wrap = document.createElement("div");
    wrap.className = "block";
    wrap.dataset.id = block.id;
    wrap.dataset.type = block.type;
    wrap.dataset.depth = String(depth);

    const handle = document.createElement("div");
    handle.className = "handle";
    handle.draggable = true;
    handle.tabIndex = 0;
    handle.title = "Клік — виділити. Shift — кілька блоків. Ctrl+C — копіювати. ПКМ — меню";
    for (let i = 0; i < 6; i++) handle.appendChild(document.createElement("span"));
    wrap.appendChild(handle);

    const body = document.createElement("div");
    body.className = "body";
    wrap.appendChild(body);

    if (block.type === "heading") {
      const el = document.createElement("div");
      el.className = `heading level-${block.level || 2}`;
      el.contentEditable = "true";
      el.spellcheck = false;
      if (block.color) el.style.color = block.color;
      el.textContent = block.text || "";
      el.addEventListener("input", () => {
        block.text = el.textContent || "";
        changed();
      });
      el.addEventListener("keydown", (ev) => {
        // Do not early-return on every key — only sync after markdown convert.
        if (convertDoubleHyphenAtCaret(ev)) {
          block.text = el.textContent || "";
          changed();
        }
      });
      el.addEventListener("focus", () => {
        clearBlockSelectionOutline();
        if (bridge && typeof bridge.checkpointCoalesce === "function") {
          bridge.checkpointCoalesce(`${block.id}:heading`);
        }
      });
      body.appendChild(el);
    } else if (block.type === "text") {
      const el = document.createElement("div");
      el.className = "text";
      el.contentEditable = "true";
      el.spellcheck = false;
      let md = String(block.markdown || "");
      if (/Місце\s*:/i.test(md) && !/qb-place-ctl/i.test(md)) {
        md = migratePlaceMarkdown(md);
        block.markdown = md;
      } else if (/Телепорт\s*:/i.test(md) && !/qb-place-ctl/i.test(md)) {
        md = migrateTeleportMarkdown(md);
        block.markdown = md;
      }
      el.innerHTML = prepareHtml(md);
      const plainMd = md;
      const plainLabel = plainMd.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
      if (/Діалог\s*:/i.test(plainMd)) wrap.classList.add("qb-dialog-block");
      if (/Кнопки\s*:/i.test(plainMd) || /Кнопка\s*:/i.test(plainMd)) {
        wrap.classList.add("qb-buttons-block");
      }
      if (/Стати/i.test(plainLabel) || plainMd.includes("qb-stat")) {
        wrap.classList.add("qb-stats-block");
      }
      if (
        /^(owner|id|місце|де|локація|дні|дія|хто\s+ще|інформація|передумова|параметри|коли(?:,\s*(?:день|час))?|час|години\s+запуска|телепорт|сейв|прапор|змінн|доп\.?\s*інфо|ім['’']?я|активність|хтивість|відносини|поведінка|збудження|діяльність|вік|стать|адреса|наявні\s+предмети|статус(\s+у\s+грі)?|у\s+грі|телефон|vip)/i.test(
          plainLabel
        ) ||
        plainMd.includes("qb-days") ||
        plainMd.includes("qb-when-row") ||
        plainMd.includes("qb-clock-range") ||
        plainMd.includes("qb-place-ctl") ||
        plainMd.includes("qb-launch-hours")
      ) {
        wrap.classList.add("qb-field-row");
      }
      hydrateWidgets(el);
      applyPageOwnerToDom(el, block);
      wireButtonRow(el);
      ensureButtonAdder(el);
      wireTextEdit(el, block);
      body.appendChild(el);
    } else if (block.type === "code") {
      const el = document.createElement("div");
      el.className = "code";
      el.contentEditable = "true";
      el.spellcheck = false;
      el.textContent = block.text || "";
      el.addEventListener("input", () => {
        block.text = el.textContent || "";
        changed();
      });
      el.addEventListener("focus", () => {
        if (bridge && typeof bridge.checkpointCoalesce === "function") {
          bridge.checkpointCoalesce(`${block.id}:code`);
        }
      });
      body.appendChild(el);
    } else if (block.type === "divider") {
      body.appendChild(document.createElement("hr")).className = "divider";
    } else if (block.type === "dropdown") {
      body.appendChild(renderDropdown(block, depth));
      if (block.open) wrap.classList.add("has-nested");
    } else if (block.type === "list" || block.type === "todo") {
      body.appendChild(renderList(block, depth));
      wrap.classList.add("has-nested");
    } else if (block.type === "columns") {
      body.appendChild(renderColumns(block, depth));
      wrap.classList.add("has-nested");
    } else if (block.type === "banner") {
      body.appendChild(renderBanner(block, depth));
      wrap.classList.add("has-nested", "qb-banner-block");
    } else if (block.type === "table") {
      body.appendChild(renderTable(block));
      wrap.classList.add("qb-table-block");
    } else if (block.type === "image" || block.type === "video" || block.type === "launch") {
      body.appendChild(renderMedia(block));
    } else if (block.type === "mirror") {
      wrap.classList.add("qb-mirror-block");
      body.appendChild(renderMirror(block, depth));
      if (block.resolved) wrap.classList.add("has-nested");
    } else {
      const el = document.createElement("div");
      el.className = "text";
      el.textContent = `[${block.type}]`;
      body.appendChild(el);
    }

    wrap.addEventListener("mousedown", (ev) => {
      if (ev.button !== 0) return;
      if (ev.target.closest(".handle")) return;
      const modify = ev.shiftKey || ev.ctrlKey || ev.metaKey;
      // Shift/Ctrl+click anywhere on the block selects it (range / toggle).
      if (modify) {
        ev.preventDefault();
        selectBlock(block.id, { extend: ev.shiftKey, toggle: ev.ctrlKey || ev.metaKey });
        handle.focus();
        return;
      }
      if (ev.target.closest("[contenteditable],button,input,video,img")) return;
      selectBlock(block.id);
    });

    handle.addEventListener("mousedown", (ev) => {
      if (ev.button !== 0) return;
      selectBlock(block.id, { extend: ev.shiftKey, toggle: ev.ctrlKey || ev.metaKey });
      handle.focus();
    });
    handle.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      if (!selectedIds.includes(block.id)) selectBlock(block.id);
      handle.focus();
      openBlockMenu(ev.clientX, ev.clientY, block);
    });
    handle.addEventListener("keydown", (ev) => {
      if (ev.key === "Delete" || ev.key === "Backspace") {
        ev.preventDefault();
        const ids = selectedIds.includes(block.id) && selectedIds.length
          ? selectedIds.slice()
          : [block.id];
        deleteBlocks(ids);
      }
    });
    if (isLockedStructureBlock(block)) {
      wrap.classList.add("qb-locked-block");
      wrap.title = wrap.title || "Цей блок не можна видалити";
    } else {
      if (block.type === "mirror") {
        const go = document.createElement("button");
        go.type = "button";
        go.className = "block-open-owner";
        go.title = "Відкрити в картці owner";
        go.setAttribute("aria-label", "Відкрити в картці owner");
        go.addEventListener("mousedown", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
        });
        go.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          if (bridge && typeof bridge.openMirrorOwner === "function") {
            bridge.openMirrorOwner(block.refDoc || "", block.refBlockId || "");
          }
        });
        wrap.appendChild(go);
      }
      const del = document.createElement("button");
      del.type = "button";
      del.className = "block-delete";
      del.title = "Видалити блок";
      del.setAttribute("aria-label", "Видалити блок");
      del.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
      });
      del.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        deleteBlocks([block.id]);
      });
      wrap.appendChild(del);
    }
    handle.addEventListener("dragstart", (ev) => {
      onDragStart(ev, block);
    });
    handle.addEventListener("dragend", onDragEnd);

    return wrap;
  }

  function dropdownNeedsNote(block) {
    // Only show the note row when there is real markdown — empty notes
    // left a huge gap under titles like «Кінець кроку».
    const md = String(block.markdown || "").trim();
    if (md) return true;
    // Bare empty shell with no children still needs a place to type.
    return Boolean(block.bare) && !(block.children || []).length;
  }

  function renderDropdown(block, depth) {
    const box = document.createElement("div");
    const head = document.createElement("div");
    head.className = "dd-head";

    if (block.foldable !== false) {
      const arrow = document.createElement("button");
      arrow.type = "button";
      arrow.className = "dd-arrow";
      arrow.textContent = block.open ? "▼" : "▶";
      arrow.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleDropdown(block, box, arrow, depth);
      });
      head.appendChild(arrow);
    } else {
      const spacer = document.createElement("span");
      spacer.style.width = "18px";
      head.appendChild(spacer);
    }

    const title = document.createElement("div");
    title.className = "dd-title";
    title.contentEditable = "true";
    title.spellcheck = false;
    if (block.color) title.style.color = block.color;
    if (
      /\*\*[^*\n]+?\*\*/.test(block.title || "") ||
      /⟨if\s*[^⟩]*⟩/i.test(block.title || "") ||
      /<(?:span|b|p)\b/i.test(block.title || "")
    ) {
      title.innerHTML = prepareHtml(block.title || "");
      wireButtonRow(title);
      ensureButtonAdder(title);
    } else {
      title.textContent = block.title || "";
      ensureButtonAdder(title);
    }
    wireTextEdit(title, block, "title");
    head.appendChild(title);
    box.appendChild(head);

    if (block.open) {
      if (dropdownNeedsNote(block)) {
        const note = document.createElement("div");
        note.className = "note";
        note.contentEditable = "true";
        note.spellcheck = false;
        note.innerHTML = prepareHtml(block.markdown);
        hydrateWidgets(note);
        applyPageOwnerToDom(note, block);
        wireButtonRow(note);
        ensureButtonAdder(note);
        wireTextEdit(note, block, "markdown");
        box.appendChild(note);
      }
      const col = document.createElement("div");
      col.className = "column nested";
      col.dataset.path = `block:${block.id}`;
      col.dataset.depth = String(depth + 1);
      col.dataset.parentId = block.id;
      paintNestRail(col, depth + 1);
      (block.children || []).forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      box.appendChild(col);
    }
    return box;
  }

  function renderList(block, depth) {
    const list = document.createElement("div");
    list.className = "list";
    const items = block.items || [];
    items.forEach((item, index) => {
      list.appendChild(renderListItem(block, item, index, depth));
    });
    return list;
  }

  function renderListItem(block, item, index, depth) {
    const row = document.createElement("div");
    row.className = "list-row";
    const line = document.createElement("div");
    line.className = "list-line";
    const mark = document.createElement("div");
    mark.className = "list-mark";
    if (block.type === "todo") {
      const check = document.createElement("input");
      check.type = "checkbox";
      check.checked = !!item.checked;
      check.addEventListener("change", () => {
        item.checked = check.checked;
        changed();
      });
      mark.appendChild(check);
    } else {
      mark.textContent = block.ordered ? `${index + 1}.` : "•";
    }
    const text = document.createElement("div");
    text.className = "item-text";
    text.contentEditable = "true";
    text.spellcheck = false;
    text.innerHTML = prepareHtml(item.text);
    wireButtonRow(text);
    ensureButtonAdder(text);
    text.addEventListener("focus", () => {
      clearBlockSelectionOutline();
      if (bridge && typeof bridge.checkpointCoalesce === "function") {
        bridge.checkpointCoalesce(`${block.id}:item:${index}`);
      }
    });
    text.addEventListener("input", () => {
      if (realizeButtonsLive(text)) {
        const sel = window.getSelection();
        if (sel) {
          sel.selectAllChildren(text);
          sel.collapseToEnd();
        }
      }
      item.text = serializeEditable(text);
      changed();
    });
    text.addEventListener("blur", () => {
      if (realizeButtonsLive(text)) {
        item.text = serializeEditable(text);
        changed();
      }
    });
    text.addEventListener("beforeinput", (ev) => {
      if (guardProtectedEditable(text, ev)) return;
    });
    text.addEventListener("keydown", (ev) => {
      if (convertDoubleHyphenAtCaret(ev)) {
        item.text = serializeEditable(text);
        changed();
        return;
      }
      if (guardProtectedEditable(text, ev)) return;
      if (ev.key === "Backspace" && !ev.altKey && !ev.metaKey && !ev.ctrlKey) {
        const chip = chipBeforeCaret(text);
        if (chip) {
          // Keep the chip — do not unwrap/delete buttons.
          ev.preventDefault();
        }
      }
    });
    text.addEventListener("input", () => {
      if (isButtonsField(text)) ensureButtonAdder(text);
    });
    line.appendChild(mark);
    line.appendChild(text);
    row.appendChild(line);

    if ((item.children || []).length) {
      const nested = document.createElement("div");
      nested.className = "list";
      nested.style.marginLeft = "12px";
      item.children.forEach((child, i) => nested.appendChild(renderListItem(block, child, i, depth)));
      row.appendChild(nested);
    }

    if ((item.blocks || []).length) {
      const col = document.createElement("div");
      col.className = "column nested";
      col.dataset.path = `list:${block.id}:${index}`;
      col.dataset.depth = String(depth + 1);
      col.dataset.parentId = block.id;
      paintNestRail(col, depth + 1);
      item.blocks.forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      row.appendChild(col);
    }
    return row;
  }

  function dropColumnFromParent(colId) {
    const hit = findBlock(doc.blocks, colId);
    if (!hit || hit.block.type !== "column") return false;
    hit.list.splice(hit.index, 1);
    const parent = hit.parent;
    if (parent && parent.type === "columns") {
      const left = (parent.children || []).filter((c) => c && c.type === "column");
      parent.children = left;
      if (!left.length) {
        const ph = findBlock(doc.blocks, parent.id);
        if (ph) ph.list.splice(ph.index, 1);
      }
    }
    return true;
  }

  function removeColumn(colId) {
    if (bridge) bridge.checkpoint();
    if (!dropColumnFromParent(colId)) return;
    selectedIds = selectedIds.filter((id) => findBlock(doc.blocks, id));
    if (!selectedIds.length) anchorId = null;
    changed(true);
    emitSelection();
  }

  function columnFrWeights(cols) {
    const raw = (cols || []).map((c) => Math.max(0, Number(c.media_width) || 0));
    if (!raw.length) return [1];
    if (raw.every((w) => w <= 0)) return raw.map(() => 1);
    return raw.map((w) => (w > 0 ? w : 1));
  }

  function applyColumnsTemplate(grid, cols) {
    const weights = columnFrWeights(cols);
    grid.style.gridTemplateColumns = weights
      .map((w) => `minmax(48px, ${w}fr)`)
      .join(" ");
  }

  function snapshotColumnPercents(cols, grid) {
    const nodes = [...grid.querySelectorAll(":scope > .column")];
    const widths = nodes.map((n) => Math.max(1, n.getBoundingClientRect().width));
    const sum = widths.reduce((a, b) => a + b, 0) || 1;
    let acc = 0;
    cols.forEach((c, i) => {
      if (i === cols.length - 1) {
        c.media_width = Math.max(1, 100 - acc);
      } else {
        const p = Math.max(1, Math.round((widths[i] / sum) * 100));
        c.media_width = p;
        acc += p;
      }
    });
  }

  function wireColumnResize(grid, cols, leftIndex) {
    if (leftIndex < 0 || leftIndex >= cols.length - 1) return;
    const grip = document.createElement("div");
    grip.className = "column-resize";
    grip.title = "Змінити ширину";
    let startX = 0;
    let startLeft = 0;
    let startRight = 0;
    let pair = 0;
    const onMove = (ev) => {
      const dx = ev.clientX - startX;
      const minPx = Math.max(48, pair * 0.08);
      let nextLeft = startLeft + dx;
      nextLeft = Math.max(minPx, Math.min(pair - minPx, nextLeft));
      const share = Math.max(
        2,
        (Number(cols[leftIndex].media_width) || 0) + (Number(cols[leftIndex + 1].media_width) || 0)
      );
      cols[leftIndex].media_width = Math.max(1, Math.round((nextLeft / pair) * share));
      cols[leftIndex + 1].media_width = Math.max(1, share - cols[leftIndex].media_width);
      applyColumnsTemplate(grid, cols);
    };
    const onUp = () => {
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseup", onUp);
      document.body.classList.remove("qb-col-resizing");
      // Renormalize all columns to ~100% from current pixel layout.
      snapshotColumnPercents(cols, grid);
      applyColumnsTemplate(grid, cols);
      emitChange();
    };
    grip.addEventListener("mousedown", (ev) => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      ev.stopPropagation();
      snapshotColumnPercents(cols, grid);
      applyColumnsTemplate(grid, cols);
      const nodes = [...grid.querySelectorAll(":scope > .column")];
      const leftEl = nodes[leftIndex];
      const rightEl = nodes[leftIndex + 1];
      if (!leftEl || !rightEl) return;
      startX = ev.clientX;
      startLeft = leftEl.getBoundingClientRect().width;
      startRight = rightEl.getBoundingClientRect().width;
      pair = startLeft + startRight;
      if (pair < 2) return;
      if (bridge) bridge.checkpoint();
      document.body.classList.add("qb-col-resizing");
      document.addEventListener("mousemove", onMove);
      document.addEventListener("mouseup", onUp);
    });
    return grip;
  }

  function renderColumns(block, depth) {
    const grid = document.createElement("div");
    grid.className = "columns";
    let cols = (block.children || []).filter((c) => c && c.type === "column");
    // Keep whatever columns remain (1–N). Do not re-pad to 2 after a removal.
    if (!cols.length) {
      const neu = emptyBlock("column");
      neu.children = [emptyBlock("text")];
      cols = [neu];
    }
    block.children = cols;
    applyColumnsTemplate(grid, cols);
    cols.forEach((colBlock, index) => {
      if (!Array.isArray(colBlock.children)) colBlock.children = [];
      if (!colBlock.children.length) colBlock.children.push(emptyBlock("text"));
      const col = document.createElement("div");
      col.className = "column";
      col.dataset.path = `block:${colBlock.id}`;
      col.dataset.depth = String(depth + 1);
      col.dataset.parentId = colBlock.id;
      col.dataset.columnId = colBlock.id;
      const del = document.createElement("button");
      del.type = "button";
      del.className = "column-delete";
      del.title = "Прибрати колонку";
      del.setAttribute("aria-label", "Прибрати колонку");
      del.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
      });
      del.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        removeColumn(colBlock.id);
      });
      col.appendChild(del);
      colBlock.children.forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      if (index < cols.length - 1) {
        const grip = wireColumnResize(grid, cols, index);
        if (grip) col.appendChild(grip);
      }
      grid.appendChild(col);
    });
    return grid;
  }

  const TABLE_FIXED_COLS = 5;
  const TABLE_MAX_ROWS = 50;
  const TABLE_DEFAULT_HEADERS = ["Час", "Дні", "Локація", "Дія", "Хто ще є в локації"];
  const TABLE_LOC_COL = 2; // «Локація» values — red addresses (header stays normal)
  const TABLE_MIN_COL_PCT = 8;

  function defaultTableWidths() {
    const w = Array(TABLE_FIXED_COLS).fill(Number((100 / TABLE_FIXED_COLS).toFixed(2)));
    w[w.length - 1] = Number((100 - w.slice(0, -1).reduce((a, b) => a + b, 0)).toFixed(2));
    return w;
  }

  function normalizeTableWidths(raw) {
    const widths = Array.isArray(raw)
      ? raw.map((v) => Math.max(TABLE_MIN_COL_PCT, Number(v) || 0))
      : defaultTableWidths();
    while (widths.length < TABLE_FIXED_COLS) widths.push(100 / TABLE_FIXED_COLS);
    widths.length = TABLE_FIXED_COLS;
    const sum = widths.reduce((a, b) => a + b, 0) || 1;
    const scaled = widths.map((v) => Number(((v / sum) * 100).toFixed(2)));
    scaled[scaled.length - 1] = Number(
      (100 - scaled.slice(0, -1).reduce((a, b) => a + b, 0)).toFixed(2)
    );
    return scaled;
  }

  function parseTablePayload(block) {
    let data = null;
    try {
      data = JSON.parse(String(block.markdown || "") || "{}");
    } catch (_err) {
      data = null;
    }
    const headers = Array.isArray(data?.headers)
      ? data.headers.map((h) => String(h || ""))
      : TABLE_DEFAULT_HEADERS.slice();
    while (headers.length < TABLE_FIXED_COLS) headers.push(TABLE_DEFAULT_HEADERS[headers.length] || "");
    headers.length = TABLE_FIXED_COLS;
    // Migrate old short label → fixed schedule header.
    if (String(headers[4] || "").trim() === "Хто ще") {
      headers[4] = TABLE_DEFAULT_HEADERS[4];
    }
    let rows = Array.isArray(data?.rows) ? data.rows : [];
    rows = rows.slice(0, TABLE_MAX_ROWS).map((raw) => {
      const row = Array.isArray(raw) ? raw.map((c) => String(c || "")) : [];
      while (row.length < TABLE_FIXED_COLS) row.push("");
      row.length = TABLE_FIXED_COLS;
      return row;
    });
    if (!rows.length) rows = [Array(TABLE_FIXED_COLS).fill("")];
    return {
      headers,
      rows,
      widths: normalizeTableWidths(data?.widths),
      maxRows: TABLE_MAX_ROWS,
    };
  }

  function serializeTablePayload(headers, rows, widths) {
    return JSON.stringify({
      headers: headers.slice(0, TABLE_FIXED_COLS),
      rows: rows.slice(0, TABLE_MAX_ROWS).map((r) => {
        const row = (r || []).slice(0, TABLE_FIXED_COLS).map((c) => String(c || ""));
        while (row.length < TABLE_FIXED_COLS) row.push("");
        return row;
      }),
      widths: normalizeTableWidths(widths),
      maxRows: TABLE_MAX_ROWS,
      fixedCols: TABLE_FIXED_COLS,
    });
  }

  function syncTableFromDom(block, blockEl) {
    const root = blockEl.querySelector?.(".qb-table-wrap") || blockEl;
    if (!root || !root.querySelector) return;
    const payload = parseTablePayload(block);
    const headers = [...root.querySelectorAll("thead th[data-col]")].map((th) =>
      String(th.childNodes[0]?.textContent || th.textContent || "").trim()
    );
    while (headers.length < TABLE_FIXED_COLS) headers.push("");
    headers.length = TABLE_FIXED_COLS;
    const rows = [...root.querySelectorAll("tbody tr")].map((tr) => {
      const cells = [...tr.querySelectorAll("td[data-cell]")].map((td) => {
        const place = td.querySelector(".qb-place-ctl");
        if (place) return String(place.dataset.placeId || "").trim();
        return String(td.innerText || "").replace(/\u00a0/g, " ").trimEnd();
      });
      while (cells.length < TABLE_FIXED_COLS) cells.push("");
      cells.length = TABLE_FIXED_COLS;
      return cells;
    });
    const widthAttr = root.dataset.widths;
    let widths = payload.widths;
    if (widthAttr) {
      try {
        widths = normalizeTableWidths(JSON.parse(widthAttr));
      } catch (_err) {
        /* keep */
      }
    }
    block.markdown = serializeTablePayload(
      headers.length ? headers : TABLE_DEFAULT_HEADERS.slice(),
      rows.length ? rows : [Array(TABLE_FIXED_COLS).fill("")],
      widths
    );
  }

  function openSimpleMenu(x, y, items) {
    document.querySelectorAll(".block-menu").forEach((el) => el.remove());
    const menu = document.createElement("div");
    menu.className = "block-menu";
    items.forEach(({ label, onClick, disabled }) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "block-menu-item";
      item.textContent = label;
      item.disabled = Boolean(disabled);
      item.addEventListener("click", () => {
        menu.remove();
        onClick();
      });
      menu.appendChild(item);
    });
    document.body.appendChild(menu);
    const w = menu.offsetWidth || 180;
    const h = menu.offsetHeight || 80;
    menu.style.left = `${Math.max(8, Math.min(x, window.innerWidth - w - 8))}px`;
    menu.style.top = `${Math.max(8, Math.min(y, window.innerHeight - h - 8))}px`;
    const close = (ev) => {
      if (!menu.contains(ev.target)) {
        menu.remove();
        document.removeEventListener("mousedown", close, true);
      }
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function renderTable(block) {
    const payload = parseTablePayload(block);
    block.markdown = serializeTablePayload(payload.headers, payload.rows, payload.widths);

    const wrap = document.createElement("div");
    wrap.className = "qb-table-wrap";
    wrap.dataset.widths = JSON.stringify(payload.widths);

    const scroller = document.createElement("div");
    scroller.className = "qb-table-scroll";

    const table = document.createElement("table");
    table.className = "qb-table";
    table.style.tableLayout = "fixed";

    const colgroup = document.createElement("colgroup");
    const applyWidths = () => {
      const cols = [...colgroup.querySelectorAll("col")];
      payload.widths = normalizeTableWidths(payload.widths);
      cols.forEach((col, i) => {
        col.style.width = `${payload.widths[i]}%`;
      });
      wrap.dataset.widths = JSON.stringify(payload.widths);
      block.markdown = serializeTablePayload(payload.headers, payload.rows, payload.widths);
    };
    for (let i = 0; i < TABLE_FIXED_COLS; i++) {
      const col = document.createElement("col");
      col.className = "qb-table-data-col";
      colgroup.appendChild(col);
    }
    table.appendChild(colgroup);
    applyWidths();

    const writePayload = () => {
      block.markdown = serializeTablePayload(payload.headers, payload.rows, payload.widths);
    };

    const persistCells = () => {
      syncTableFromDom(block, wrap.closest(".block") || wrap);
      emitChange();
    };

    const rebuildFromDom = (mutator) => {
      // Pull live cell text first, then mutate structure, then re-render
      // without flushLiveMarkdown clobbering the new markdown from stale DOM.
      if (bridge) bridge.checkpoint();
      syncTableFromDom(block, wrap.closest(".block") || wrap);
      const fresh = parseTablePayload(block);
      payload.headers = fresh.headers;
      payload.rows = fresh.rows;
      payload.widths = fresh.widths;
      mutator(payload);
      writePayload();
      flushEditingChips();
      render();
      emitChange();
      if (bridge) bridge.statsChanged(countBlocks(doc.blocks), countMedia(doc.blocks));
    };

    const addRowBelow = (index) => {
      rebuildFromDom((p) => {
        if (p.rows.length >= TABLE_MAX_ROWS) return;
        p.rows.splice(index + 1, 0, Array(TABLE_FIXED_COLS).fill(""));
      });
    };

    const removeRowAt = (index) => {
      rebuildFromDom((p) => {
        if (p.rows.length <= 1) {
          p.rows[0] = Array(TABLE_FIXED_COLS).fill("");
        } else {
          p.rows.splice(index, 1);
        }
      });
    };

    const removeTable = () => {
      deleteBlocks([block.id]);
    };

    const thead = document.createElement("thead");
    const headRow = document.createElement("tr");
    headRow.className = "qb-table-head-row";
    payload.headers.forEach((label, colIndex) => {
      const th = document.createElement("th");
      th.dataset.col = String(colIndex);
      th.contentEditable = "false";
      th.appendChild(document.createTextNode(label));
      if (colIndex < TABLE_FIXED_COLS - 1) {
        const grip = document.createElement("div");
        grip.className = "qb-table-col-resize";
        grip.title = "Змінити ширину";
        grip.addEventListener("mousedown", (ev) => {
          if (ev.button !== 0) return;
          ev.preventDefault();
          ev.stopPropagation();
          const startX = ev.clientX;
          const leftPct = payload.widths[colIndex];
          const rightPct = payload.widths[colIndex + 1];
          const pair = leftPct + rightPct;
          const tableW = Math.max(1, table.getBoundingClientRect().width);
          if (bridge) bridge.checkpoint();
          document.body.classList.add("qb-col-resizing");
          const onMove = (moveEv) => {
            const dxPct = ((moveEv.clientX - startX) / tableW) * 100;
            let nextLeft = leftPct + dxPct;
            nextLeft = Math.max(TABLE_MIN_COL_PCT, Math.min(pair - TABLE_MIN_COL_PCT, nextLeft));
            payload.widths[colIndex] = Number(nextLeft.toFixed(2));
            payload.widths[colIndex + 1] = Number((pair - nextLeft).toFixed(2));
            applyWidths();
          };
          const onUp = () => {
            document.removeEventListener("mousemove", onMove);
            document.removeEventListener("mouseup", onUp);
            document.body.classList.remove("qb-col-resizing");
            applyWidths();
            emitChange();
          };
          document.addEventListener("mousemove", onMove);
          document.addEventListener("mouseup", onUp);
        });
        th.appendChild(grip);
      }
      headRow.appendChild(th);
    });
    headRow.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      openSimpleMenu(ev.clientX, ev.clientY, [
        { label: "Видалити таблицю", onClick: removeTable },
      ]);
    });
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    payload.rows.forEach((row, rowIndex) => {
      const tr = document.createElement("tr");
      tr.dataset.row = String(rowIndex);
      row.forEach((cell, colIndex) => {
        const td = document.createElement("td");
        td.dataset.cell = "1";
        td.dataset.row = String(rowIndex);
        td.dataset.col = String(colIndex);
        td.spellcheck = false;
        if (colIndex === TABLE_LOC_COL) {
          td.contentEditable = "false";
          td.classList.add("qb-table-loc");
          const placeId = String(cell || "").trim();
          const host = document.createElement("span");
          host.className = "qb-place-ctl";
          host.contentEditable = "false";
          if (placeId) {
            host.dataset.placeId = placeId;
            const hit = locationsById[placeId];
            host.dataset.placeLabel = hit
              ? hit.path || hit.label || placeId
              : placeId;
            host.textContent = placeId;
          }
          td.appendChild(host);
          hydratePlace(host);
          td.addEventListener("qb-place-changed", () => {
            payload.rows[rowIndex][colIndex] = String(host.dataset.placeId || "").trim();
            persistCells();
          });
        } else {
          td.contentEditable = "true";
          td.textContent = cell;
          td.addEventListener("input", () => {
            payload.rows[rowIndex][colIndex] = String(td.innerText || "")
              .replace(/\u00a0/g, " ");
            persistCells();
          });
        }
        tr.appendChild(td);
      });
      tr.addEventListener("contextmenu", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        openSimpleMenu(ev.clientX, ev.clientY, [
          {
            label: "Додати рядок",
            disabled: payload.rows.length >= TABLE_MAX_ROWS,
            onClick: () => addRowBelow(rowIndex),
          },
          { label: "Видалити", onClick: () => removeRowAt(rowIndex) },
        ]);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    scroller.appendChild(table);
    wrap.appendChild(scroller);
    return wrap;
  }

  function renderBanner(block, depth) {
    const shell = document.createElement("div");
    shell.className = "qb-banner";
    if (!Array.isArray(block.children)) block.children = [];
    while (block.children.length < 2) {
      block.children.push(emptyBlock("text"));
    }
    // Keep exactly two slots: text + button (extras still render after).
    const col = document.createElement("div");
    col.className = "column nested qb-banner-slots";
    col.dataset.path = `block:${block.id}`;
    col.dataset.depth = String(depth + 1);
    col.dataset.parentId = block.id;
    paintNestRail(col, depth + 1);
    block.children.forEach((child, i) => {
      const view = renderBlock(child, depth + 1);
      if (i === 0) view.classList.add("qb-banner-text");
      if (i === 1) view.classList.add("qb-banner-btn");
      col.appendChild(view);
    });
    shell.appendChild(col);
    return shell;
  }

  function toggleDropdown(block, box, arrow, depth) {
    const wrap = box.closest(".block");
    let col = box.querySelector(":scope > .column.nested");
    // Collapse: flush nested text/tables/widgets BEFORE removing DOM, otherwise
    // NPC card / schedule edits never reach doc and are lost on save.
    if (block.open) {
      // Commit IME / focused field before reading DOM.
      if (document.activeElement && document.activeElement.blur) {
        document.activeElement.blur();
      }
      flushEditingChips();
      flushLiveMarkdown();
      block.open = false;
      arrow.textContent = "▶";
      if (col) col.remove();
      if (wrap) wrap.classList.remove("has-nested");
      const note = box.querySelector(":scope > .note");
      if (note) note.remove();
      emitChange();
      scheduleNestLayout();
      return;
    }
    block.open = true;
    arrow.textContent = "▼";
    if (wrap) wrap.classList.add("has-nested");
    if (dropdownNeedsNote(block) && !box.querySelector(":scope > .note")) {
      const note = document.createElement("div");
      note.className = "note";
      note.contentEditable = "true";
      note.spellcheck = false;
      note.innerHTML = prepareHtml(block.markdown);
      hydrateWidgets(note);
      applyPageOwnerToDom(note, block);
      wireButtonRow(note);
      ensureButtonAdder(note);
      wireTextEdit(note, block, "markdown");
      box.appendChild(note);
    }
    if (!col) {
      col = document.createElement("div");
      col.className = "column nested";
      col.dataset.path = `block:${block.id}`;
      col.dataset.depth = String(depth + 1);
      col.dataset.parentId = block.id;
      paintNestRail(col, depth + 1);
      (block.children || []).forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      box.appendChild(col);
      // Restore cached media without a network round-trip.
      col.querySelectorAll(".media-frame[data-media-id]").forEach((frame) => {
        applyMediaToFrame(frame.dataset.mediaId);
      });
      requestMedia();
    }
    emitChange();
    scheduleNestLayout();
  }

  const DEFAULT_MEDIA_HEIGHT = 300;
  const MEDIA_WIDTH_MIN = 100;
  const MEDIA_WIDTH_MAX = 1100;

  function clampMediaWidth(w) {
    return Math.max(MEDIA_WIDTH_MIN, Math.min(MEDIA_WIDTH_MAX, Math.round(Number(w) || 0)));
  }

  /** Width so the media is ~targetH px tall (keeps aspect). */
  function widthFromMediaHeight(natW, natH, targetH = DEFAULT_MEDIA_HEIGHT) {
    const nw = Number(natW) || 0;
    const nh = Number(natH) || 0;
    if (nw <= 0 || nh <= 0) return 0;
    return clampMediaWidth((nw / nh) * targetH);
  }

  function applyInitialMediaSize(block, frame, natW, natH) {
    if (!block) return 0;
    if (block.media_width > 0) {
      const w = clampMediaWidth(block.media_width);
      if (frame) {
        frame.style.width = `${w}px`;
        frame.classList.remove("is-auto-height");
      }
      return w;
    }
    const w = widthFromMediaHeight(natW, natH);
    if (!w) {
      if (frame) frame.classList.add("is-auto-height");
      return 0;
    }
    block.media_width = w;
    if (frame) {
      frame.style.width = `${w}px`;
      frame.classList.remove("is-auto-height");
    }
    return w;
  }

  function renderMedia(block) {
    const box = document.createElement("div");
    box.className = "media";
    const width = block.media_width > 0 ? clampMediaWidth(block.media_width) : 0;
    if (block.type === "launch" && !block.path) {
      const label = document.createElement("div");
      label.className = "launch-label";
      label.textContent = "Запуск медіа";
      box.appendChild(label);
      return box;
    }
    if (!block.path) {
      const well = document.createElement("div");
      well.className = "media-well";
      well.style.width = `${width || 420}px`;
      const hint = (block.caption || "").trim();
      well.textContent =
        hint ||
        (block.type === "video"
          ? "Перетягніть відео"
          : block.type === "image"
            ? "Перетягніть зображення"
            : "Перетягніть фото або відео");
      box.appendChild(well);
    } else {
      if (block.type === "launch") {
        const label = document.createElement("div");
        label.className = "launch-label";
        label.textContent = "Запуск медіа";
        box.appendChild(label);
      }
      const frame = document.createElement("div");
      frame.className = "media-frame";
      if (width) frame.style.width = `${width}px`;
      else frame.classList.add("is-auto-height");
      frame.dataset.mediaId = block.id;
      const grip = document.createElement("div");
      grip.className = "media-resize";
      if (mediaCache[block.id]) {
        frame.dataset.ready = "1";
        frame.appendChild(grip);
        box.appendChild(frame);
        applyMediaToFrame(block.id);
      } else {
        const placeholder = document.createElement("div");
        placeholder.className = "media-well";
        placeholder.style.width = "100%";
        placeholder.textContent = "…";
        frame.appendChild(placeholder);
        frame.appendChild(grip);
        box.appendChild(frame);
      }
      wireMediaResize(frame, block, grip);

      const path = document.createElement("div");
      path.className = "media-path";
      path.textContent = block.path;
      box.appendChild(path);
    }
    return box;
  }

  function wireMediaResize(frame, block, grip) {
    let startX = 0;
    let startW = 0;
    let layoutRaf = 0;
    const syncPlayingOverlay = () => {
      const id = frame.dataset.mediaId || "";
      if (!playingVideoId || id !== playingVideoId) return;
      if (layoutRaf) return;
      layoutRaf = requestAnimationFrame(() => {
        layoutRaf = 0;
        pushPlayingVideoLayout(playingVideoId);
      });
    };
    const onMove = (ev) => {
      const next = clampMediaWidth(startW + (ev.clientX - startX));
      frame.classList.remove("is-auto-height");
      frame.style.width = `${next}px`;
      block.media_width = next;
      // Keep the Qt video overlay sized with the HTML frame (otherwise the
      // black well grows and the video stays stuck in the top-left corner).
      syncPlayingOverlay();
    };
    const onUp = () => {
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseup", onUp);
      if (layoutRaf) {
        cancelAnimationFrame(layoutRaf);
        layoutRaf = 0;
      }
      const id = frame.dataset.mediaId || "";
      if (playingVideoId && id === playingVideoId) {
        pushPlayingVideoLayout(playingVideoId);
      }
      emitChange();
    };
    grip.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      startX = ev.clientX;
      startW = frame.getBoundingClientRect().width;
      document.addEventListener("mousemove", onMove);
      document.addEventListener("mouseup", onUp);
    });
  }

  function clearBlockSelectionOutline() {
    selectedIds = [];
    anchorId = null;
    applySelectionClasses();
    emitSelection();
  }

  /**
   * Typographic shortcuts at the caret:
   *   -- → — ;  >= → ≥ ;  <= → ≤
   * Returns true if a replacement ran.
   */
  function convertTypographicAtCaret(ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return false;
    if (ev.target?.closest?.(".quest-button")?.dataset?.editing === "1") return false;
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || !sel.isCollapsed) return false;
    const range = sel.getRangeAt(0);
    const node = range.startContainer;
    if (!node || node.nodeType !== Node.TEXT_NODE) return false;
    const offset = range.startOffset;
    if (offset < 1) return false;
    const text = node.textContent || "";
    const prev = text.charAt(offset - 1);
    let replacement = "";
    if (ev.key === "-" && prev === "-") replacement = "—";
    else if (ev.key === "=" && prev === ">") replacement = "≥";
    else if (ev.key === "=" && prev === "<") replacement = "≤";
    else return false;
    ev.preventDefault();
    node.textContent = `${text.slice(0, offset - 1)}${replacement}${text.slice(offset)}`;
    const next = document.createRange();
    next.setStart(node, offset);
    next.collapse(true);
    sel.removeAllRanges();
    sel.addRange(next);
    return true;
  }

  function convertDoubleHyphenAtCaret(ev) {
    return convertTypographicAtCaret(ev);
  }

  function wireTextEdit(el, block, field = "markdown") {
    el.addEventListener("focus", () => {
      clearBlockSelectionOutline();
      // One undo step for this field while typing (before first keystroke).
      if (bridge && typeof bridge.checkpointCoalesce === "function") {
        bridge.checkpointCoalesce(`${block.id}:${field}`);
      }
      if (field === "title") {
        el.dataset.prevTitle = serializeTitleNodes(el) || block.title || "";
      }
    });
    el.addEventListener("paste", (ev) => {
      const clip = ev.clipboardData || window.clipboardData;
      const html = clip ? clip.getData("text/html") || "" : "";
      if (html.includes("qb-stat-unit") || html.includes("qb-stat-ctl")) {
        ev.preventDefault();
        ev.stopPropagation();
        let units = extractStatUnitsHtml(html);
        if (!units && html.includes("qb-stat-ctl")) {
          // Fallback: wrap bare controls so they stay inline.
          const tmp = document.createElement("div");
          tmp.innerHTML = html;
          freezeWidgets(tmp);
          units = [...tmp.querySelectorAll(".qb-stat-ctl")]
            .map((ctl) => `<span class="qb-stat-unit" contenteditable="false">${ctl.outerHTML}</span>`)
            .join("");
        }
        if (!units) return;
        insertHtmlAtCaret(units);
        // Flatten accidental block wrappers between units.
        el.querySelectorAll("div, p").forEach((node) => {
          if (node === el) return;
          if (!node.querySelector?.(".qb-stat-unit, .qb-stat-ctl")) return;
          while (node.firstChild) node.parentNode.insertBefore(node.firstChild, node);
          node.remove();
        });
        el.querySelectorAll("br").forEach((br) => {
          const prev = br.previousSibling;
          const next = br.nextSibling;
          const nearUnit =
            (prev && prev.classList && prev.classList.contains("qb-stat-unit")) ||
            (next && next.classList && next.classList.contains("qb-stat-unit"));
          if (nearUnit) br.remove();
        });
        hydrateWidgets(el);
        if (field === "markdown") block.markdown = serializeEditable(el);
        else if (field === "title") block.title = serializeTitleNodes(el);
        changed();
        return;
      }
      if (isButtonsField(el)) {
        // Chip handles its own paste while editing.
        const editing = ev.target.closest?.(".quest-button");
        if (editing && editing.dataset.editing === "1") return;
        ev.preventDefault();
        ev.stopPropagation();
        const text = clipboardPlainLabel(ev);
        if (!text) return;
        const targetChip = chipFromSelection(el);
        if (targetChip) {
          targetChip.contentEditable = "false";
          targetChip.dataset.editing = "0";
          delete targetChip.dataset.prevLabel;
          commitChipLabel(targetChip, text);
          ensureButtonAdder(el);
          if (field === "markdown") block.markdown = serializeEditable(el);
          else if (field === "title") block.title = serializeTitleNodes(el);
          changed();
          return;
        }
        // Free comment text after/between chips — plain only, no HTML chrome.
        document.execCommand("insertText", false, text);
        scrubBrokenButtonSpans(el);
        ensureButtonAdder(el);
        if (field === "markdown") block.markdown = serializeEditable(el);
        else if (field === "title") block.title = serializeTitleNodes(el);
        changed();
        return;
      }
      // External HTML paste: keep marks, drop highlight/fill from Word/Docs/etc.
      if (!html) return;
      ev.preventDefault();
      ev.stopPropagation();
      const cleaned = stripPasteBackground(html);
      const plain = clip ? clip.getData("text/plain") || "" : "";
      if (cleaned && cleaned.replace(/<[^>]*>/g, "").trim()) {
        document.execCommand("insertHTML", false, cleaned);
      } else if (plain) {
        document.execCommand("insertText", false, plain);
      }
    });
    el.addEventListener("beforeinput", (ev) => {
      if (guardProtectedEditable(el, ev)) return;
    });
    el.addEventListener("input", () => {
      if (isButtonsField(el)) {
        scrubBrokenButtonSpans(el);
        ensureButtonAdder(el);
      }
      if (realizeButtonsLive(el)) {
        const sel = window.getSelection();
        if (sel) {
          sel.selectAllChildren(el);
          sel.collapseToEnd();
        }
      }
      if (field === "title") {
        const nextTitle = serializeTitleNodes(el);
        if (!String(nextTitle || "").replace(/\s+/g, " ").trim()) {
          // Block titles cannot be wiped.
          const prev = el.dataset.prevTitle || block.title || "";
          if (/\*\*|⟨if|<(?:span|b|p)\b/i.test(prev)) {
            el.innerHTML = prepareHtml(prev);
            wireButtonRow(el);
            ensureButtonAdder(el);
          } else {
            el.textContent = prev;
            ensureButtonAdder(el);
          }
          return;
        }
        block.title = nextTitle;
        changed();
        return;
      }
      if (field === "markdown") block.markdown = serializeEditable(el);
      else if (field === "text") block.text = el.textContent || "";
      changed();
    });
    el.addEventListener("blur", () => {
      if (isButtonsField(el)) {
        scrubBrokenButtonSpans(el);
        ensureButtonAdder(el);
      }
      if (field === "title") {
        const nextTitle = serializeTitleNodes(el);
        if (!String(nextTitle || "").replace(/\s+/g, " ").trim()) {
          const prev = el.dataset.prevTitle || block.title || "";
          if (/\*\*|⟨if|<(?:span|b|p)\b/i.test(prev)) {
            el.innerHTML = prepareHtml(prev);
            wireButtonRow(el);
            ensureButtonAdder(el);
          } else {
            el.textContent = prev;
            ensureButtonAdder(el);
          }
          block.title = serializeTitleNodes(el) || prev;
          changed();
          return;
        }
      }
      if (realizeButtonsLive(el)) {
        if (field === "markdown") block.markdown = serializeEditable(el);
        else if (field === "title") block.title = serializeTitleNodes(el);
        changed();
      }
    });
    el.addEventListener("keydown", (ev) => {
      if (convertDoubleHyphenAtCaret(ev)) {
        if (field === "markdown") block.markdown = serializeEditable(el);
        else if (field === "text") block.text = el.textContent || "";
        else if (field === "title") block.title = serializeTitleNodes(el);
        changed();
        return;
      }
      if (guardProtectedEditable(el, ev)) return;
      if ((ev.key === "Backspace" || ev.key === "Delete") && !ev.altKey && !ev.metaKey && !ev.ctrlKey) {
        const chip = chipBeforeCaret(el);
        if (chip && ev.key === "Backspace") {
          // Keep the chip — do not unwrap/delete buttons.
          ev.preventDefault();
          return;
        }
      }
      if (ev.key !== "Enter" || ev.shiftKey) return;
      if (block.soft_enter) return;
      if (field !== "markdown") return;
      ev.preventDefault();
      splitTextBlock(block, el);
    });
  }

  function splitTextBlock(block, el) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    const range = sel.getRangeAt(0);
    const after = range.cloneRange();
    after.selectNodeContents(el);
    after.setStart(range.endContainer, range.endOffset);
    const frag = after.extractContents();
    const tail = document.createElement("div");
    tail.appendChild(frag);
    block.markdown = serializeEditable(el);
    const hit = findBlock(doc.blocks, block.id);
    if (!hit) return;
    const next = {
      id: uid(),
      type: "text",
      level: 2,
      text: "",
      markdown: serializeEditable(tail),
      ordered: false,
      items: [],
      title: "",
      open: true,
      path: "",
      caption: "",
      color: "",
      media_width: 0,
      soft_enter: !!block.soft_enter,
      bare: false,
      focus_title: false,
      foldable: true,
      children: [],
    };
    hit.list.splice(hit.index + 1, 0, next);
    changed(true);
    selectedIds = [next.id];
    emitSelection();
  }

  function flushLiveMarkdown() {
    document.querySelectorAll(".block .text, .block .note").forEach((el) => {
      const blockEl = el.closest(".block");
      if (!blockEl) return;
      const hit = findBlock(doc.blocks, blockEl.dataset.id);
      if (!hit) return;
      hit.block.markdown = serializeEditable(el);
    });
    document.querySelectorAll(".block .heading").forEach((el) => {
      const blockEl = el.closest(".block");
      if (!blockEl) return;
      const hit = findBlock(doc.blocks, blockEl.dataset.id);
      if (!hit || hit.block.type !== "heading") return;
      hit.block.text = el.textContent || "";
    });
    document.querySelectorAll(".block .dd-title").forEach((el) => {
      const blockEl = el.closest(".block");
      if (!blockEl) return;
      const hit = findBlock(doc.blocks, blockEl.dataset.id);
      if (!hit) return;
      hit.block.title = serializeTitleNodes(el);
    });
    document.querySelectorAll(".block.qb-table-block").forEach((blockEl) => {
      const hit = findBlock(doc.blocks, blockEl.dataset.id);
      if (!hit || hit.block.type !== "table") return;
      syncTableFromDom(hit.block, blockEl);
    });
  }

  function changed(rerender = false) {
    if (suppress) return;
    if (rerender) {
      flushEditingChips();
      // Keep clock/period/etc. before DOM rebuild (e.g. insert media).
      flushLiveMarkdown();
      render();
    }
    emitChange();
    if (bridge) {
      bridge.statsChanged(countBlocks(doc.blocks), countMedia(doc.blocks));
    }
  }

  function applySelectionClasses() {
    document.querySelectorAll(".block").forEach((el) => {
      const id = el.dataset.id;
      const on = selectedIds.includes(id);
      el.classList.toggle("selected", on && selectedIds.length === 1);
      el.classList.toggle("grouped", on && selectedIds.length > 1);
    });
  }

  function selectBlock(id, { extend = false, toggle = false } = {}) {
    if (toggle) {
      if (selectedIds.includes(id)) selectedIds = selectedIds.filter((x) => x !== id);
      else selectedIds = selectedIds.concat(id);
      anchorId = id;
    } else if (extend && anchorId) {
      const a = findBlock(doc.blocks, anchorId);
      const b = findBlock(doc.blocks, id);
      if (a && b && a.list === b.list) {
        const lo = Math.min(a.index, b.index);
        const hi = Math.max(a.index, b.index);
        selectedIds = a.list.slice(lo, hi + 1).map((x) => x.id);
      } else {
        selectedIds = [id];
        anchorId = id;
      }
    } else {
      selectedIds = [id];
      anchorId = id;
    }
    applySelectionClasses();
    emitSelection();
  }

  function requestMedia() {
    if (!bridge) return;
    document.querySelectorAll(".media-frame[data-media-id]").forEach((frame) => {
      const id = frame.dataset.mediaId;
      if (mediaCache[id]) {
        applyMediaToFrame(id);
        return;
      }
      const hit = findBlock(doc.blocks, id);
      if (!hit || !hit.block.path) return;
      bridge.requestThumb(id, hit.block.path, hit.block.type || "image");
    });
  }

  function requestMediaSoon() {
    requestMedia();
    setTimeout(requestMedia, 300);
    setTimeout(requestMedia, 1200);
  }

  function applyMediaToFrame(id) {
    const cached = mediaCache[id];
    if (!cached) return;
    // Don't tear down a live HTML5 <video> while it is the active player.
    if (playingVideoId === id) {
      const live = mediaFrameById(id);
      if (live && live.querySelector("video[src]")) return;
    }
    const safe = String(id).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    const frame = document.querySelector(`.media-frame[data-media-id="${safe}"]`);
    if (!frame) return;
    frame.classList.remove("media-playing");
    const playing = frame.querySelector("video[src]");
    // Keep playback mounted; still attach a late poster when the thumb arrives.
    if (playing && !cached.missing) {
      if (cached.url && playing.getAttribute("poster") !== cached.url) {
        playing.poster = cached.url;
      }
      frame.dataset.ready = "1";
      return;
    }
    const hit = findBlock(doc.blocks, id);
    const block = hit?.block;

    // Already showing this poster — avoid flicker on re-apply.
    const existingPoster = frame.querySelector("img.media-poster");
    if (
      existingPoster
      && cached.url
      && existingPoster.getAttribute("src") === cached.url
      && !frame.querySelector("video")
      && !!frame.querySelector(".media-play") === !!cached.playUrl
    ) {
      frame.dataset.ready = "1";
      if (block && existingPoster.naturalWidth) {
        applyInitialMediaSize(
          block,
          frame,
          existingPoster.naturalWidth,
          existingPoster.naturalHeight
        );
      }
      return;
    }
    let width =
      block && block.media_width > 0
        ? clampMediaWidth(block.media_width)
        : clampMediaWidth(parseInt(frame.style.width, 10) || 0);
    const grip = frame.querySelector(".media-resize");
    frame.innerHTML = "";
    if (cached.missing && !cached.url && !cached.playUrl) {
      const well = document.createElement("div");
      well.className = "media-well";
      well.style.width = "100%";
      well.textContent = `Немає файлу: ${cached.missing}`;
      frame.appendChild(well);
    } else if (cached.url) {
      const img = document.createElement("img");
      img.className = "media-poster";
      img.src = cached.url;
      img.alt = "";
      img.draggable = false;
      const onSized = () => {
        if (block) {
          width = applyInitialMediaSize(
            block,
            frame,
            img.naturalWidth,
            img.naturalHeight
          ) || width;
        }
        scheduleNestLayout();
      };
      img.addEventListener("load", onSized);
      frame.appendChild(img);
      if (img.complete && img.naturalWidth) onSized();
    } else if (cached.playUrl) {
      // No poster yet — assume 16:9 at default height.
      if (block && !block.media_width) {
        width = applyInitialMediaSize(block, frame, 16, 9);
      }
      const well = document.createElement("div");
      well.className = "media-well media-well-wait";
      well.style.width = "100%";
      well.style.aspectRatio = "16 / 9";
      well.textContent = "";
      frame.appendChild(well);
    }
    if (cached.playUrl) {
      const play = document.createElement("button");
      play.type = "button";
      play.className = "media-play";
      play.textContent = "▶";
      play.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        const w =
          (block && block.media_width) ||
          clampMediaWidth(parseInt(frame.style.width, 10) || 0) ||
          width ||
          widthFromMediaHeight(16, 9);
        startVideoPlayback(frame, id, `${w}px`);
      });
      frame.appendChild(play);
    }
    if (grip) frame.appendChild(grip);
    else if (block) {
      const g = document.createElement("div");
      g.className = "media-resize";
      frame.appendChild(g);
      wireMediaResize(frame, block, g);
    }
    if (width) {
      frame.style.width = `${width}px`;
      frame.classList.remove("is-auto-height");
    } else {
      frame.classList.add("is-auto-height");
    }
    frame.dataset.ready = "1";
    scheduleNestLayout();
  }

  function captureVideoPoster(video, id) {
    const cached = mediaCache[id];
    if (!cached || cached.url || !video.videoWidth) return;
    try {
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(video, 0, 0);
      const data = canvas.toDataURL("image/jpeg", 0.82);
      if (!data || data.length < 32) return;
      cached.url = data;
      mediaCache[id] = cached;
    } catch (_err) {
      // qbmedia canvas may be tainted on some builds — ignore.
    }
  }

  let playingVideoId = "";
  let playingLayoutBound = false;
  let playingLayoutTimer = 0;

  function mediaFrameById(id) {
    const safe = String(id).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    return document.querySelector(`.media-frame[data-media-id="${safe}"]`);
  }

  function pushPlayingVideoLayout(id) {
    if (!bridge || typeof bridge.layoutVideo !== "function") return;
    const frame = mediaFrameById(id);
    if (!frame) return;
    const rect = frame.getBoundingClientRect();
    // Off-screen / scrolled away — still update so the overlay tracks or shrinks out.
    bridge.layoutVideo(id, rect.left, rect.top, rect.width, Math.max(1, rect.height));
  }

  function stopPlayingLayoutTimer() {
    if (playingLayoutTimer) {
      clearInterval(playingLayoutTimer);
      playingLayoutTimer = 0;
    }
  }

  function bindPlayingVideoLayout(id) {
    playingVideoId = id || "";
    const frame = mediaFrameById(id);
    if (frame) {
      frame.classList.add("media-playing");
      // Dark well keeps layout height without showing the poster under Qt video.
      const grip = frame.querySelector(".media-resize");
      const width = frame.style.width || "420px";
      frame.innerHTML = "";
      const well = document.createElement("div");
      well.className = "media-well media-playing-well";
      well.style.width = "100%";
      well.style.aspectRatio = "16 / 9";
      frame.appendChild(well);
      if (grip) frame.appendChild(grip);
      else {
        const hit = findBlock(doc.blocks, id);
        if (hit) {
          const g = document.createElement("div");
          g.className = "media-resize";
          frame.appendChild(g);
          wireMediaResize(frame, hit.block, g);
        }
      }
      frame.style.width = width;
    }
    const sync = () => {
      if (!playingVideoId) return;
      pushPlayingVideoLayout(playingVideoId);
    };
    if (!playingLayoutBound) {
      playingLayoutBound = true;
      window.addEventListener("scroll", sync, true);
      window.addEventListener("resize", sync);
      document.addEventListener("wheel", sync, { capture: true, passive: true });
    }
    stopPlayingLayoutTimer();
    // Poll gently: canvas drag skips scroll events; 33ms + raise_() froze Windows.
    playingLayoutTimer = setInterval(sync, 120);
    sync();
  }

  function clearPlayingVideoLayout() {
    const was = playingVideoId;
    playingVideoId = "";
    stopPlayingLayoutTimer();
    if (was) {
      const frame = mediaFrameById(was);
      if (frame) frame.classList.remove("media-playing");
      applyMediaToFrame(was);
    }
  }

  window.endPlayingMedia = function endPlayingMedia(id) {
    if (!playingVideoId) {
      if (id) applyMediaToFrame(id);
      return;
    }
    if (!id || playingVideoId === id) clearPlayingVideoLayout();
  };

  window.setPlayingMediaWidth = function setPlayingMediaWidth(id, width, syncLayout) {
    const w = Math.max(100, Math.min(1100, Math.round(Number(width) || 0)));
    const frame = mediaFrameById(id);
    const hit = findBlock(doc.blocks, id);
    if (hit) hit.block.media_width = w;
    if (frame) {
      frame.style.width = `${w}px`;
      const well = frame.querySelector(".media-well, .media-playing-well, .media-poster, video");
      if (well && well.classList && (well.classList.contains("media-well") || well.classList.contains("media-playing-well"))) {
        well.style.aspectRatio = "16 / 9";
      }
    }
    if (syncLayout !== false) pushPlayingVideoLayout(id);
  };

  function startVideoPlayback(frame, id, width) {
    const cached = mediaCache[id];
    if (!cached?.playUrl) return;
    // ffmpeg muted overlay (no HTML5 H.264, no Qt Multimedia).
    if (bridge && typeof bridge.playVideo === "function") {
      if (playingVideoId && playingVideoId !== id) {
        const was = playingVideoId;
        playingVideoId = "";
        stopPlayingLayoutTimer();
        applyMediaToFrame(was);
      }
      const rect = frame.getBoundingClientRect();
      bridge.playVideo(id, rect.left, rect.top, rect.width, rect.height || 1);
      bindPlayingVideoLayout(id);
      return;
    }
    // Non-Qt host fallback.
    if (playingVideoId && playingVideoId !== id) {
      const was = playingVideoId;
      playingVideoId = "";
      applyMediaToFrame(was);
    }
    const grip = frame.querySelector(".media-resize");
    frame.innerHTML = "";
    frame.classList.add("media-playing");
    playingVideoId = id;
    const video = document.createElement("video");
    video.controls = true;
    video.controlsList = "nodownload";
    video.playsInline = true;
    video.preload = "metadata";
    video.style.width = "100%";
    video.style.display = "block";
    video.style.background = "#111";
    if (cached.url) video.poster = cached.url;
    video.src = cached.playUrl;
    frame.appendChild(video);
    if (grip) frame.appendChild(grip);
    frame.style.width = width || frame.style.width;
    video.addEventListener("error", () => {
      playingVideoId = "";
      frame.classList.remove("media-playing");
      const well = document.createElement("div");
      well.className = "media-well";
      well.style.width = "100%";
      well.textContent = "Не вдалося відтворити відео";
      frame.innerHTML = "";
      frame.appendChild(well);
      if (grip) frame.appendChild(grip);
    });
    video.addEventListener("ended", () => {
      playingVideoId = "";
      frame.classList.remove("media-playing");
      applyMediaToFrame(id);
    });
    video.play().catch(() => {});
  }

  window.applyMediaToFrame = applyMediaToFrame;

  window.setThumb = function setThumb(id, url, kind, playUrl, missing) {
    const prev = mediaCache[id] || {};
    mediaCache[id] = {
      // Never drop an existing poster when a play-only update arrives.
      url: url || prev.url || "",
      kind: kind || prev.kind || "image",
      playUrl: playUrl || prev.playUrl || "",
      missing: missing || "",
    };
    if (mediaCache[id].url || mediaCache[id].playUrl) {
      mediaCache[id].missing = missing || "";
    }
    applyMediaToFrame(id);
  };

  function plainOf(block) {
    if (block.type === "heading" || block.type === "code") return block.text || "";
    if (block.type === "text") {
      const tmp = document.createElement("div");
      tmp.innerHTML = prepareHtml(block.markdown || "");
      return (tmp.innerText || "").trim();
    }
    if (block.type === "dropdown") {
      const parts = [block.title || ""];
      const tmp = document.createElement("div");
      tmp.innerHTML = prepareHtml(block.markdown || "");
      if (tmp.innerText.trim()) parts.push(tmp.innerText.trim());
      return parts.join("\n");
    }
    if (block.type === "list" || block.type === "todo") {
      return (block.items || []).map((item) => {
        const tmp = document.createElement("div");
        tmp.innerHTML = prepareHtml(item.text || "");
        return (tmp.innerText || "").trim();
      }).filter(Boolean).join("\n");
    }
    return "";
  }

  function turnKindOf(block) {
    if (block.type === "heading") return `h${block.level || 2}`;
    if (block.type === "list") return block.ordered ? "numbered" : "bullets";
    if (block.type === "todo") return "todo";
    if (block.type === "dropdown") return "toggle";
    if (block.type === "code") return "code";
    if (block.type === "columns") return "columns";
    return "text";
  }

  function emptyBlock(type) {
    return {
      id: uid(),
      type,
      level: 2,
      text: "",
      markdown: "",
      ordered: false,
      items: [],
      title: "",
      open: true,
      path: "",
      caption: "",
      color: "",
      media_width: 0,
      soft_enter: false,
      bare: false,
      focus_title: false,
      foldable: true,
      children: [],
    };
  }

  function turnInto(block, kind) {
    const plain = plainOf(block);
    const lines = plain.split(/\n/) || [""];
    let made;
    if (kind === "text") {
      made = emptyBlock("text");
      made.markdown = plain;
      made.id = block.id;
    } else if (kind === "h1" || kind === "h2" || kind === "h3" || kind === "h4") {
      made = emptyBlock("heading");
      made.level = Number(kind[1]);
      made.text = lines[0] || "";
      made.color = block.color || "";
      made.id = block.id;
    } else if (kind === "bullets" || kind === "numbered") {
      made = emptyBlock("list");
      made.ordered = kind === "numbered";
      made.items = (lines.length ? lines : [""]).map((line) => ({
        text: line,
        checked: false,
        children: [],
        blocks: [],
      }));
      made.id = block.id;
    } else if (kind === "todo") {
      made = emptyBlock("todo");
      made.items = (lines.length ? lines : [""]).map((line) => ({
        text: line,
        checked: false,
        children: [],
        blocks: [],
      }));
      made.id = block.id;
    } else if (kind === "toggle") {
      made = emptyBlock("dropdown");
      made.title = lines[0] || "";
      made.markdown = lines.slice(1).join("\n").trim();
      made.color = block.color || "";
      made.id = block.id;
    } else if (kind === "code") {
      made = emptyBlock("code");
      made.text = plain;
      made.id = block.id;
    } else if (kind === "columns") {
      made = emptyBlock("columns");
      const left = emptyBlock("text");
      left.markdown = plain;
      const right = emptyBlock("text");
      const colL = emptyBlock("column");
      const colR = emptyBlock("column");
      colL.children = [left];
      colR.children = [right];
      made.children = [colL, colR];
      made.id = block.id;
    } else {
      return;
    }
    const hit = findBlock(doc.blocks, block.id);
    if (!hit) return;
    hit.list[hit.index] = made;
    selectedIds = [made.id];
    if (bridge) bridge.checkpoint();
    changed(true);
    emitSelection();
  }

  function deleteBlocks(ids) {
    if (!ids.length) return;
    const removable = ids.filter((id) => {
      const hit = findBlock(doc.blocks, id);
      return hit && !isLockedStructureBlock(hit.block);
    });
    if (!removable.length) return;
    if (playingVideoId && removable.includes(playingVideoId)) {
      if (bridge && typeof bridge.stopVideo === "function") bridge.stopVideo();
      clearPlayingVideoLayout();
    }
    for (const id of removable) {
      const frame = mediaFrameById(id);
      if (frame) {
        const video = frame.querySelector("video");
        if (video) {
          try {
            video.pause();
            video.removeAttribute("src");
            video.load();
          } catch (_err) {
            /* ignore */
          }
        }
      }
      delete mediaCache[id];
    }
    if (bridge) bridge.checkpoint();
    for (const id of removable.slice()) {
      const hit = findBlock(doc.blocks, id);
      if (!hit) continue;
      if (hit.block.type === "column") {
        dropColumnFromParent(id);
        continue;
      }
      hit.list.splice(hit.index, 1);
    }
    selectedIds = selectedIds.filter((id) => findBlock(doc.blocks, id));
    if (!selectedIds.length) anchorId = null;
    changed(true);
    emitSelection();
  }

  let blockClipboard = [];
  let blockClipboardSource = null;

  function shareBlockClipboard(blocks) {
    blockClipboard = Array.isArray(blocks) ? blocks : [];
    blockClipboardSource = null;
    if (!bridge) return;
    try {
      if (!blockClipboard.length) {
        bridge.clearBlockClipboard();
        return;
      }
      let source = null;
      try {
        if (typeof bridge.getQuestContext === "function") {
          const raw = bridge.getQuestContext();
          source = typeof raw === "string" ? JSON.parse(raw || "{}") : raw;
        }
      } catch (_err) {
        source = null;
      }
      blockClipboardSource = source && typeof source === "object" ? source : null;
      bridge.setBlockClipboard(
        JSON.stringify({ blocks: blockClipboard, source: blockClipboardSource || {} })
      );
    } catch (_err) {
      /* bridge may be unavailable */
    }
  }

  function unwrapClipboardPayload(data) {
    if (Array.isArray(data)) {
      return { blocks: data, source: null };
    }
    if (data && typeof data === "object" && Array.isArray(data.blocks)) {
      return {
        blocks: data.blocks,
        source: data.source && typeof data.source === "object" ? data.source : null,
      };
    }
    return { blocks: [], source: null };
  }

  function syncBlockClipboardFromHost() {
    if (!bridge || typeof bridge.getBlockClipboard !== "function") return;
    try {
      const raw = bridge.getBlockClipboard();
      const data = typeof raw === "string" ? JSON.parse(raw || "[]") : raw;
      const unwrapped = unwrapClipboardPayload(data);
      if (unwrapped.blocks.length) {
        blockClipboard = unwrapped.blocks;
        blockClipboardSource = unwrapped.source;
      }
    } catch (_err) {
      /* ignore */
    }
  }

  function mirrorLabelOf(block) {
    if (!block) return "";
    if (block.type === "heading") return (block.text || "").trim();
    if (block.type === "dropdown") return (block.title || "").trim();
    if (block.type === "mirror") return (block.refTitle || block.title || "").trim();
    if (block.type === "text") {
      const tmp = document.createElement("div");
      tmp.innerHTML = prepareHtml(block.markdown || "");
      return ((tmp.innerText || "").trim()).slice(0, 80);
    }
    return block.type || "";
  }

  function renderMirror(block, depth) {
    const shell = document.createElement("div");
    shell.className = "qb-mirror";

    const badge = document.createElement("button");
    badge.type = "button";
    badge.className = "qb-mirror-badge";
    const npc = block.refNpc || "NPC";
    const title = block.refTitle || mirrorLabelOf(block.resolved) || "вставка";
    badge.textContent = `↗ ${npc} · ${title} · лише перегляд`;
    badge.title = "Відкрити в картці owner";
    badge.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (bridge && typeof bridge.openMirrorOwner === "function") {
        bridge.openMirrorOwner(block.refDoc || "", block.refBlockId || "");
      }
    });
    shell.appendChild(badge);

    const body = document.createElement("div");
    body.className = "qb-mirror-body";
    if (block.resolved && typeof block.resolved === "object") {
      const nested = document.createElement("div");
      nested.className = "column nested qb-mirror-nested";
      nested.dataset.parentId = block.id;
      // Render a read-only clone of the source tree (no editable handles).
      const view = renderBlock(block.resolved, (depth || 0) + 1);
      view.classList.add("qb-mirror-source");
      view.querySelectorAll("[contenteditable]").forEach((el) => {
        el.contentEditable = "false";
        el.tabIndex = -1;
      });
      view.querySelectorAll(".handle").forEach((el) => {
        el.removeAttribute("draggable");
        el.tabIndex = -1;
      });
      view.addEventListener(
        "mousedown",
        (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          selectBlock(block.id);
        },
        true
      );
      view.addEventListener(
        "dragstart",
        (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
        },
        true
      );
      nested.appendChild(view);
      body.appendChild(nested);
    } else {
      const missing = document.createElement("div");
      missing.className = "qb-mirror-missing";
      missing.textContent = block.refTitle
        ? `Джерело не знайдено: ${block.refTitle}`
        : "Джерело дзеркала не знайдено";
      body.appendChild(missing);
    }
    shell.appendChild(body);

    // Block editing / DnD inside the mirror shell.
    shell.addEventListener(
      "keydown",
      (ev) => {
        if (ev.target.closest(".qb-mirror-badge")) return;
        ev.preventDefault();
        ev.stopPropagation();
      },
      true
    );
    shell.addEventListener(
      "beforeinput",
      (ev) => {
        ev.preventDefault();
      },
      true
    );
    return shell;
  }

  function pasteAsMirrorBlocks() {
    if (!blockClipboard.length) syncBlockClipboardFromHost();
    if (!blockClipboard.length) return;
    if (bridge) bridge.checkpoint();
    // Never fall back to the destination tab's context — that writes the wrong refDoc.
    let source = blockClipboardSource && typeof blockClipboardSource === "object"
      ? blockClipboardSource
      : {};
    const refDoc = String(source.relDoc || source.questPath || "").trim();
    const mirrors = blockClipboard.map((b) => {
      const id = uid();
      const snap = clone(b);
      return {
        type: "mirror",
        id,
        level: 2,
        text: "",
        markdown: "",
        ordered: false,
        items: [],
        title: mirrorLabelOf(b),
        open: true,
        path: "",
        caption: "",
        color: "",
        media_width: 0,
        soft_enter: false,
        bare: false,
        focus_title: false,
        foldable: true,
        children: [],
        refNpc: source.npc || "",
        refDoc,
        refBlockId: b.id || "",
        refTitle: mirrorLabelOf(b),
        // Provisional snapshot from clipboard so the paste is never empty
        // while the host resolves the live owner (esp. unsaved source tabs).
        resolved: snap,
        resolvedMediaBase: source.mediaBase || "",
      };
    });
    const targetId =
      (selectedIds.length ? selectedIds[selectedIds.length - 1] : null) ||
      blockIdAtCaret() ||
      null;
    const target = targetId ? findBlock(doc.blocks, targetId) : null;
    if (target) target.list.splice(target.index + 1, 0, ...mirrors);
    else doc.blocks.push(...mirrors);
    selectedIds = mirrors.map((b) => b.id);
    // Ask host to fill resolved snapshots, then re-render.
    const finish = () => {
      changed(true);
      emitSelection();
    };
    if (bridge && typeof bridge.resolveMirrorsPayload === "function") {
      try {
        const enriched = bridge.resolveMirrorsPayload(JSON.stringify(doc));
        const parsed = typeof enriched === "string" ? JSON.parse(enriched || "{}") : enriched;
        if (parsed && Array.isArray(parsed.blocks)) {
          doc.blocks = parsed.blocks;
          if (parsed.title != null) doc.title = parsed.title;
        }
      } catch (_err) {
        /* keep provisional clipboard snapshots */
      }
    }
    finish();
  }

  function copyBlocks(ids) {
    const taken = [];
    for (const id of ids || []) {
      const hit = findBlock(doc.blocks, id);
      if (!hit) continue;
      if (ids.some((other) => other !== id && isDescendant(other, id))) continue;
      taken.push(clone(hit.block));
    }
    if (!taken.length) return;
    shareBlockClipboard(taken);
    const text = taken
      .map((b) => {
        if (b.type === "heading") return b.text || "";
        if (b.type === "dropdown") return b.title || "";
        if (b.type === "text") {
          const tmp = document.createElement("div");
          tmp.innerHTML = prepareHtml(b.markdown || "");
          return (tmp.innerText || "").trim();
        }
        return b.type || "";
      })
      .filter(Boolean)
      .join("\n");
    try {
      navigator.clipboard.writeText(text || JSON.stringify(taken));
    } catch (_err) {
      /* clipboard may be denied in WebEngine */
    }
  }

  function blockIdAtCaret() {
    const sel = window.getSelection();
    const node = sel && sel.anchorNode;
    const el = node && (node.nodeType === 1 ? node : node.parentElement);
    const blockEl = el && el.closest && el.closest(".block");
    if (blockEl && blockEl.dataset.id) return blockEl.dataset.id;
    const active = document.activeElement;
    const fromFocus = active && active.closest && active.closest(".block");
    return fromFocus ? fromFocus.dataset.id : null;
  }

  function pasteCopiedBlocks() {
    if (!blockClipboard.length) syncBlockClipboardFromHost();
    if (!blockClipboard.length) return;
    if (bridge) bridge.checkpoint();
    // Prefer the last selected block so paste lands after a multi-selection.
    const targetId =
      (selectedIds.length ? selectedIds[selectedIds.length - 1] : null) ||
      blockIdAtCaret() ||
      null;
    const target = targetId ? findBlock(doc.blocks, targetId) : null;
    const copies = blockClipboard.map((b) => {
      const copy = clone(b);
      const retarget = (node) => {
        node.id = uid();
        (node.children || []).forEach(retarget);
        (node.items || []).forEach((item) => {
          (item.blocks || []).forEach(retarget);
          (item.children || []).forEach((child) => (child.blocks || []).forEach(retarget));
        });
      };
      retarget(copy);
      return copy;
    });
    if (target) {
      // Insert after the target — never replace it.
      target.list.splice(target.index + 1, 0, ...copies);
    } else {
      doc.blocks.push(...copies);
    }
    selectedIds = copies.map((b) => b.id);
    changed(true);
    emitSelection();
  }

  function openBlockMenu(x, y, block) {
    document.querySelectorAll(".block-menu").forEach((el) => el.remove());
    const menu = document.createElement("div");
    menu.className = "block-menu";
    const plain = ["image", "video", "launch", "divider"].includes(block.type);
    const addItem = (label, onClick) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "block-menu-item";
      item.textContent = label;
      item.addEventListener("click", () => {
        menu.remove();
        onClick();
      });
      menu.appendChild(item);
    };
    const addFlyout = (label, fill) => {
      const row = document.createElement("div");
      row.className = "block-menu-fly";
      const head = document.createElement("button");
      head.type = "button";
      head.className = "block-menu-item fly-head";
      head.textContent = `${label} ▸`;
      const panel = document.createElement("div");
      panel.className = "block-menu-flyout";
      fill(panel);
      row.appendChild(head);
      row.appendChild(panel);
      const show = () => {
        menu.querySelectorAll(".block-menu-flyout.open").forEach((el) => el.classList.remove("open"));
        panel.classList.add("open");
      };
      head.addEventListener("mouseenter", show);
      head.addEventListener("click", (ev) => {
        ev.preventDefault();
        show();
      });
      row.addEventListener("mouseleave", () => panel.classList.remove("open"));
      menu.appendChild(row);
    };
    if (!plain) {
      addFlyout("Turn into", (panel) => {
        const current = turnKindOf(block);
        TURN_MENU.forEach(([kind, label]) => {
          const item = document.createElement("button");
          item.type = "button";
          item.className = "block-menu-item";
          item.textContent = kind === current ? `✓ ${label}` : label;
          item.addEventListener("click", () => {
            menu.remove();
            turnInto(block, kind);
          });
          panel.appendChild(item);
        });
      });
      addFlyout("Color", (panel) => {
        FG_NAMES.forEach(([key, name]) => {
          const item = document.createElement("button");
          item.type = "button";
          item.className = "block-menu-item";
          item.innerHTML = `<span class="menu-swatch" style="background:${FG[key]}"></span>${name}`;
          item.addEventListener("click", () => {
            menu.remove();
            applyBlockColor(block, null, FG[key]);
            if (bridge) bridge.checkpoint();
            changed(true);
          });
          panel.appendChild(item);
        });
        const clear = document.createElement("button");
        clear.type = "button";
        clear.className = "block-menu-item";
        clear.textContent = "Без кольору";
        clear.addEventListener("click", () => {
          menu.remove();
          applyBlockColor(block, null, "");
          if (bridge) bridge.checkpoint();
          changed(true);
        });
        panel.appendChild(clear);
      });
    }
    addItem("Copy", () => copyBlocks([block.id]));
    if (block.type === "mirror") {
      addItem("Відкрити в owner", () => {
        if (bridge && typeof bridge.openMirrorOwner === "function") {
          bridge.openMirrorOwner(block.refDoc || "", block.refBlockId || "");
        }
      });
    }
    addItem("Вставити як посилання", () => pasteAsMirrorBlocks());
    if (!isLockedStructureBlock(block)) {
      addItem("Delete", () => deleteBlocks([block.id]));
    }
    document.body.appendChild(menu);
    const w = menu.offsetWidth || 200;
    const h = menu.offsetHeight || 120;
    const left = Math.min(x, window.innerWidth - w - 8);
    menu.style.left = `${Math.max(8, left)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - h - 8)}px`;
    if (left + w + 200 > window.innerWidth) {
      menu.querySelectorAll(".block-menu-flyout").forEach((panel) => {
        panel.style.left = "auto";
        panel.style.right = "calc(100% - 4px)";
      });
    }
    const close = (ev) => {
      if (!menu.contains(ev.target)) {
        menu.remove();
        document.removeEventListener("mousedown", close, true);
      }
    };
    setTimeout(() => document.addEventListener("mousedown", close, true), 0);
  }

  function openColorMenu(anchor, onPick) {
    document.querySelectorAll(".color-menu").forEach((el) => el.remove());
    const menu = document.createElement("div");
    menu.className = "color-menu";
    const clear = document.createElement("button");
    clear.type = "button";
    clear.title = "Без кольору";
    clear.style.background = "#2a2b31";
    clear.textContent = "×";
    clear.style.color = "#fff";
    clear.addEventListener("click", () => {
      onPick("");
      menu.remove();
    });
    menu.appendChild(clear);
    FG_NAMES.forEach(([key, name]) => {
      const sw = document.createElement("button");
      sw.type = "button";
      sw.title = name;
      sw.style.background = FG[key];
      sw.addEventListener("click", () => {
        onPick(FG[key]);
        menu.remove();
      });
      menu.appendChild(sw);
    });
    document.body.appendChild(menu);
    const rect = anchor.getBoundingClientRect();
    menu.style.left = `${Math.min(rect.left, window.innerWidth - 160)}px`;
    menu.style.top = `${rect.bottom + 4}px`;
    const close = (ev) => {
      if (!menu.contains(ev.target) && ev.target !== anchor) {
        menu.remove();
        document.removeEventListener("mousedown", close);
      }
    };
    setTimeout(() => document.addEventListener("mousedown", close), 0);
  }

  function applyFontSize(px) {
    document.execCommand("styleWithCSS", false, true);
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return;
    const range = sel.getRangeAt(0);
    const span = document.createElement("span");
    span.style.fontSize = `${px}px`;
    try {
      range.surroundContents(span);
    } catch (_err) {
      const frag = range.extractContents();
      span.appendChild(frag);
      range.insertNode(span);
    }
    sel.removeAllRanges();
    const next = document.createRange();
    next.selectNodeContents(span);
    next.collapse(false);
    sel.addRange(next);
    syncActiveEditable();
  }

  function buildFormatBar() {
    const bar = document.getElementById("format-bar");
    if (!bar || bar.dataset.ready) return bar;
    bar.dataset.ready = "1";
    const addBtn = (label, title, cmd) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.title = title;
      b.addEventListener("mousedown", (ev) => ev.preventDefault());
      b.addEventListener("click", () => {
        document.execCommand(cmd, false, null);
        syncActiveEditable();
        placeFormatBar();
      });
      bar.appendChild(b);
    };
    addBtn("B", "Жирний", "bold");
    addBtn("I", "Курсив", "italic");
    addBtn("U", "Підкреслення", "underline");
    addBtn("S", "Закреслення", "strikeThrough");
    const sep = document.createElement("div");
    sep.className = "sep";
    bar.appendChild(sep);
    const resetFg = document.createElement("button");
    resetFg.type = "button";
    resetFg.className = "swatch reset";
    resetFg.title = "Початковий колір";
    resetFg.textContent = "×";
    resetFg.addEventListener("mousedown", (ev) => ev.preventDefault());
    resetFg.addEventListener("click", () => {
      const ctx = editableBlockContext();
      if (ctx && ctx.edit.classList.contains("dd-title")) {
        applyTitleColor(ctx.block, ctx.edit, "");
        if (bridge) bridge.checkpoint();
        changed();
        bar.classList.remove("visible");
        return;
      }
      if (ctx && ctx.edit.classList.contains("heading")) {
        applyBlockColor(ctx.block, ctx.edit, "");
        ctx.block.text = ctx.edit.textContent || "";
        if (bridge) bridge.checkpoint();
        changed();
        bar.classList.remove("visible");
        return;
      }
      document.execCommand("styleWithCSS", false, true);
      document.execCommand("foreColor", false, "#ececec");
      syncActiveEditable();
      bar.classList.remove("visible");
    });
    bar.appendChild(resetFg);
    FG_NAMES.forEach(([key, name]) => {
      const sw = document.createElement("button");
      sw.type = "button";
      sw.className = "swatch";
      sw.title = name;
      sw.style.background = FG[key];
      sw.addEventListener("mousedown", (ev) => ev.preventDefault());
      sw.addEventListener("click", () => {
        const ctx = editableBlockContext();
        // Dropdown titles: color only the selection; whole title if nothing selected.
        if (ctx && ctx.edit.classList.contains("dd-title")) {
          applyTitleColor(ctx.block, ctx.edit, FG[key]);
          if (bridge) bridge.checkpoint();
          changed();
          bar.classList.remove("visible");
          return;
        }
        if (ctx && ctx.edit.classList.contains("heading")) {
          applyBlockColor(ctx.block, ctx.edit, FG[key]);
          ctx.block.text = ctx.edit.textContent || "";
          if (bridge) bridge.checkpoint();
          changed();
          bar.classList.remove("visible");
          return;
        }
        document.execCommand("styleWithCSS", false, true);
        document.execCommand("foreColor", false, FG[key]);
        syncActiveEditable();
        bar.classList.remove("visible");
      });
      bar.appendChild(sw);
    });
    const clearFill = document.createElement("button");
    clearFill.type = "button";
    clearFill.className = "swatch reset fill";
    clearFill.title = "Прибрати заливку";
    clearFill.textContent = "×";
    clearFill.addEventListener("mousedown", (ev) => ev.preventDefault());
    clearFill.addEventListener("click", () => {
      clearSelectionFill();
      bar.classList.remove("visible");
    });
    bar.appendChild(clearFill);
    const sep2 = document.createElement("div");
    sep2.className = "sep";
    bar.appendChild(sep2);
    [14, 16, 18, 22].forEach((px) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "size-btn";
      b.textContent = String(px);
      b.title = `Розмір ${px}px`;
      b.addEventListener("mousedown", (ev) => ev.preventDefault());
      b.addEventListener("click", () => {
        applyFontSize(px);
        bar.classList.remove("visible");
      });
      bar.appendChild(b);
    });
    const sizeInput = document.createElement("input");
    sizeInput.type = "number";
    sizeInput.min = "8";
    sizeInput.max = "96";
    sizeInput.placeholder = "px";
    sizeInput.title = "Свій розмір";
    sizeInput.className = "size-input";
    sizeInput.addEventListener("mousedown", (ev) => ev.stopPropagation());
    sizeInput.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter") return;
      ev.preventDefault();
      const px = Number(sizeInput.value);
      if (px >= 8 && px <= 96) {
        applyFontSize(px);
        bar.classList.remove("visible");
      }
    });
    bar.appendChild(sizeInput);
    return bar;
  }

  function syncActiveEditable() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    const node = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    const edit = node && node.closest("[contenteditable='true']");
    if (!edit) return;
    const blockEl = edit.closest(".block");
    if (!blockEl) return;
    const hit = findBlock(doc.blocks, blockEl.dataset.id);
    if (!hit) return;
    if (edit.classList.contains("dd-title")) {
      hit.block.title = serializeTitleNodes(edit);
      changed();
      return;
    }
    if (edit.classList.contains("heading")) {
      hit.block.text = edit.textContent || "";
      changed();
      return;
    }
    if (edit.classList.contains("text") || edit.classList.contains("note") || edit.classList.contains("item-text")) {
      if (edit.classList.contains("note")) hit.block.markdown = serializeEditable(edit);
      else if (edit.classList.contains("item-text")) {
        /* list item text synced via its own input; force serialize into nearest */
      } else hit.block.markdown = serializeEditable(edit);
      changed();
    }
  }

  function placeFormatBar() {
    const bar = buildFormatBar();
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) {
      bar.classList.remove("visible");
      return;
    }
    const node = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (!node || !node.closest("[contenteditable='true']")) {
      bar.classList.remove("visible");
      return;
    }
    const range = sel.getRangeAt(0);
    const rect = range.getBoundingClientRect();
    if (!rect || (rect.width === 0 && rect.height === 0)) {
      bar.classList.remove("visible");
      return;
    }
    bar.classList.add("visible");
    const barH = bar.offsetHeight || 40;
    const barW = bar.offsetWidth || 360;
    // Prefer under the selection so the highlighted word stays visible.
    let top = rect.bottom + 10;
    if (top + barH > window.innerHeight - 8) {
      top = Math.max(8, rect.top - barH - 10);
    }
    const left = Math.min(
      Math.max(8, rect.left + rect.width / 2 - barW / 2),
      window.innerWidth - barW - 8
    );
    bar.style.left = `${left}px`;
    bar.style.top = `${top}px`;
  }

  document.addEventListener("selectionchange", () => {
    requestAnimationFrame(placeFormatBar);
  });
  document.addEventListener(
    "scroll",
    () => {
      placeFormatBar();
      scheduleNoteScroll();
    },
    true
  );
  window.addEventListener("scroll", scheduleNoteScroll, { passive: true });
  const canvasScroll = document.getElementById("canvas-scroll");
  if (canvasScroll) {
    canvasScroll.addEventListener("scroll", scheduleNoteScroll, { passive: true });
    canvasScroll.addEventListener("scroll", () => placeFormatBar(), { passive: true });
  }

  function onDragStart(ev, block) {
    const group = selectedIds.includes(block.id) && selectedIds.length > 1
      ? selectedIds.slice()
      : [block.id];
    const sameParent = group.every((id) => {
      const a = findBlock(doc.blocks, id);
      const b = findBlock(doc.blocks, block.id);
      return a && b && a.list === b.list;
    });
    dragIds = sameParent ? group : [block.id];
    if (!selectedIds.includes(block.id)) selectBlock(block.id);
    const payload = dragIds.join("\n");
    ev.dataTransfer.setData("application/x-quest-move", payload);
    ev.dataTransfer.setData("text/plain", `quest-move:${payload}`);
    ev.dataTransfer.effectAllowed = "move";
    clearRails();
  }

  function onDragEnd() {
    dragIds = null;
    dropTarget = null;
    clearRails();
  }

  function columnAtPoint(x, y) {
    const els = document.elementsFromPoint(x, y);
    let best = null;
    let bestDepth = -1;
    for (const el of els) {
      const col = el.closest?.(".column");
      if (!col) continue;
      const depth = Number(col.dataset.depth || 0);
      if (depth >= bestDepth) {
        best = col;
        bestDepth = depth;
      }
    }
    return best || rootEl();
  }

  function indexForY(column, y) {
    const blocks = [...column.querySelectorAll(":scope > .block")];
    for (let i = 0; i < blocks.length; i++) {
      const rect = blocks[i].getBoundingClientRect();
      if (y < rect.top + rect.height / 2) return i;
    }
    return blocks.length;
  }

  function parentListForColumn(column) {
    if (column === rootEl() || column.dataset.path === "root") {
      return { list: doc.blocks, parent: null, openDropdown: null };
    }
    const parentId = column.dataset.parentId;
    if (!parentId) return { list: doc.blocks, parent: null, openDropdown: null };
    const hit = findBlock(doc.blocks, parentId);
    if (!hit) return { list: doc.blocks, parent: null, openDropdown: null };
    if (hit.block.type === "dropdown") {
      return { list: hit.block.children || (hit.block.children = []), parent: hit.block, openDropdown: hit.block };
    }
    if (hit.block.type === "banner") {
      return { list: hit.block.children || (hit.block.children = []), parent: hit.block, openDropdown: null };
    }
    if (hit.block.type === "column") {
      return { list: hit.block.children || (hit.block.children = []), parent: hit.block, openDropdown: null };
    }
    // list item blocks hanging under a list parentId pointing to list block — find by path
    const path = column.dataset.path || "";
    if (path.startsWith("list:")) {
      const parts = path.split(":");
      const listId = parts[1];
      const itemIndex = Number(parts[2] || 0);
      const listHit = findBlock(doc.blocks, listId);
      if (listHit && listHit.block.items && listHit.block.items[itemIndex]) {
        const item = listHit.block.items[itemIndex];
        item.blocks = item.blocks || [];
        return { list: item.blocks, parent: listHit.block, openDropdown: null };
      }
    }
    return { list: hit.block.children || (hit.block.children = []), parent: hit.block, openDropdown: null };
  }

  function clearRails() {
    const rails = railsEl();
    rails.hidden = true;
    rails.innerHTML = "";
  }

  function paintRails(column, index, clientY) {
    const rails = railsEl();
    rails.hidden = false;
    rails.innerHTML = "";
    const depth = Number(column.dataset.depth || 0);
    const blocks = [...column.querySelectorAll(":scope > .block")];
    let lineY;
    if (!blocks.length) {
      const r = column.getBoundingClientRect();
      lineY = r.top + 8;
    } else if (index >= blocks.length) {
      const r = blocks[blocks.length - 1].getBoundingClientRect();
      lineY = r.bottom + 4;
    } else {
      lineY = blocks[index].getBoundingClientRect().top - 2;
    }
    const gutter = column.getBoundingClientRect().left;
    const origin = gutter - depth * NEST_GUTTER;
    for (let i = 0; i <= depth; i++) {
      const color = LEVEL_COLORS[Math.min(i, LEVEL_COLORS.length - 1)];
      const rail = document.createElement("div");
      rail.className = "rail";
      rail.style.background = color;
      rail.style.left = `${origin + i * NEST_GUTTER}px`;
      rail.style.top = `${column.getBoundingClientRect().top}px`;
      rail.style.height = `${Math.max(0, lineY - column.getBoundingClientRect().top)}px`;
      rails.appendChild(rail);
    }
    const line = document.createElement("div");
    line.className = "rail-line";
    const color = LEVEL_COLORS[Math.min(depth, LEVEL_COLORS.length - 1)];
    line.style.background = color;
    line.style.left = `${origin}px`;
    line.style.top = `${lineY}px`;
    line.style.width = `${Math.min(
      640,
      column.getBoundingClientRect().width + depth * NEST_GUTTER
    )}px`;
    rails.appendChild(line);
  }

  function questBlockKindFromTransfer(dt) {
    if (!dt) return "";
    const direct = dt.getData("application/x-quest-block") || "";
    if (direct) return direct;
    const plain = dt.getData("text/plain") || dt.getData("text") || "";
    if (plain.startsWith("quest-block:")) return plain.slice("quest-block:".length).trim();
    return "";
  }

  function onDragOver(ev) {
    const types = [...(ev.dataTransfer.types || [])];
    const moving = !!dragIds || types.includes("application/x-quest-move");
    const creating =
      types.includes("application/x-quest-block") ||
      types.includes("Files") ||
      // Qt→Chromium often exposes only text/plain for palette drags.
      types.includes("text/plain") ||
      types.includes("text");
    if (!moving && !creating) return;
    ev.preventDefault();
    ev.dataTransfer.dropEffect = moving ? "move" : "copy";
    const column = columnAtPoint(ev.clientX, ev.clientY);
    const index = indexForY(column, ev.clientY);
    dropTarget = { column, index };
    paintRails(column, index, ev.clientY);
  }

  function takeIdsFromList(ids) {
    const taken = [];
    for (const id of ids) {
      const hit = findBlock(doc.blocks, id);
      if (!hit) continue;
      if (ids.some((other) => other !== id && isDescendant(other, id))) continue;
      taken.push({ block: hit.list.splice(hit.index, 1)[0], id });
    }
    return taken.map((x) => x.block).filter(Boolean);
  }

  function onDrop(ev) {
    ev.preventDefault();
    let move = ev.dataTransfer.getData("application/x-quest-move");
    if (!move) {
      const plain = ev.dataTransfer.getData("text/plain") || "";
      if (plain.startsWith("quest-move:")) move = plain.slice("quest-move:".length);
    }
    if (!move && dragIds && dragIds.length) move = dragIds.join("\n");
    const ids = move ? move.split(/\s+/).filter(Boolean) : (dragIds || []).slice();

    const column = dropTarget?.column || columnAtPoint(ev.clientX, ev.clientY);
    let index = dropTarget?.index ?? indexForY(column, ev.clientY);
    const slot = parentListForColumn(column);
    if (slot.openDropdown && slot.openDropdown.open === false) {
      slot.openDropdown.open = true;
    }

    const neu = questBlockKindFromTransfer(ev.dataTransfer);
    if (move) {
      if (bridge) bridge.checkpoint();
      for (const id of ids) {
        if (slot.parent && (slot.parent.id === id || isDescendant(id, slot.parent.id))) {
          clearRails();
          dragIds = null;
          return;
        }
      }
      // adjust index when removing from same list before insert point
      const before = slot.list.slice();
      const moving = takeIdsFromList(ids);
      if (!moving.length) {
        clearRails();
        return;
      }
      // recompute index against surviving list
      let insertAt = index;
      if (before === slot.list || true) {
        // after removals, clamp
        insertAt = Math.max(0, Math.min(insertAt, slot.list.length));
        // if we removed items before the index in the same list, shift left
        let shift = 0;
        for (let i = 0; i < index; i++) {
          if (ids.includes(before[i]?.id)) shift += 1;
        }
        insertAt = Math.max(0, index - shift);
      }
      slot.list.splice(insertAt, 0, ...moving);
      selectedIds = moving.map((b) => b.id);
      changed(true);
      emitSelection();
    } else if (neu) {
      if (bridge) bridge.insertKindAt(neu, JSON.stringify(pathOfColumn(column)), index);
    } else if (ev.dataTransfer.files?.length) {
      const file = ev.dataTransfer.files[0];
      if (file && bridge) {
        // Native file path is not available in Chromium; host handles MIME_FILE drops on Qt side.
      }
    }
    clearRails();
    dragIds = null;
    dropTarget = null;
  }

  function pathOfColumn(column) {
    return {
      path: column.dataset.path || "root",
      parentId: column.dataset.parentId || "",
      depth: Number(column.dataset.depth || 0),
    };
  }

  titleEl().addEventListener("input", () => {
    doc.title = titleEl().value;
    changed();
  });

  document.addEventListener("dragover", onDragOver);
  document.addEventListener("drop", onDrop);
  document.addEventListener("dragleave", (ev) => {
    if (ev.relatedTarget == null) clearRails();
  });

  function editingField(el) {
    return el && el.closest && el.closest("[contenteditable],input,textarea");
  }

  function textSelectionInEditable() {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.anchorNode || !String(sel)) return false;
    const node = sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement;
    return !!(node && node.closest && node.closest("[contenteditable],input,textarea"));
  }

  document.addEventListener("copy", () => {
    // Text copy must supersede a previously copied block.
    if (textSelectionInEditable()) {
      shareBlockClipboard([]);
    }
  });

  // Capture phase: beat Chromium contenteditable's own Ctrl+Z before it mutates the DOM.
  document.addEventListener(
    "keydown",
    (ev) => {
      const mod = ev.ctrlKey || ev.metaKey;
      if (!mod || ev.altKey) return;
      const z = ev.key === "z" || ev.key === "Z";
      const y = ev.key === "y" || ev.key === "Y";
      if (!z && !y) return;
      ev.preventDefault();
      ev.stopPropagation();
      try {
        flushEditingChips();
        flushLiveMarkdown();
        emitChange();
      } catch (_err) {
        /* still undo/redo */
      }
      const redo = y || (z && ev.shiftKey);
      if (redo) {
        if (bridge && typeof bridge.redo === "function") bridge.redo();
      } else if (bridge && typeof bridge.undo === "function") {
        bridge.undo();
      }
    },
    true
  );

  document.addEventListener("keydown", (ev) => {
    const mod = ev.ctrlKey || ev.metaKey;
    if (mod && (ev.key === "c" || ev.key === "C")) {
      // Prefer real text selection over a leftover block selection.
      if (textSelectionInEditable()) {
        shareBlockClipboard([]);
        return; // native text copy
      }
      if (selectedIds.length) {
        copyBlocks(selectedIds.slice());
        ev.preventDefault();
        return;
      }
    }
    if (mod && (ev.key === "v" || ev.key === "V")) {
      if (!blockClipboard.length) syncBlockClipboardFromHost();
      if (!blockClipboard.length) return;
      // Caret in text → system paste. Handle / empty canvas → paste blocks.
      if (textSelectionInEditable()) return;
      const handleFocused = document.activeElement?.classList?.contains("handle");
      if (editingField(ev.target) && !handleFocused) return;
      if (ev.shiftKey) pasteAsMirrorBlocks();
      else pasteCopiedBlocks();
      ev.preventDefault();
      return;
    }
    if (ev.key !== "Delete" && ev.key !== "Backspace") return;
    const tag =
      editingField(ev.target) ||
      (ev.target && ev.target.closest && ev.target.closest("video"));
    if (tag) return;
    if (!selectedIds.length) return;
    ev.preventDefault();
    deleteBlocks(selectedIds.slice());
  });

  window.editorAPI = {
    load(json, base, ownerNpc) {
      suppress = true;
      try {
        doc = typeof json === "string" ? JSON.parse(json) : json;
        if (!doc.blocks) doc.blocks = [];
        if (doc.scroll_y == null) doc.scroll_y = 0;
        mediaBase = base || "";
        selectedIds = [];
        anchorId = null;
        for (const key of Object.keys(mediaCache)) delete mediaCache[key];
        // Owner must be known before render so empty owner: / stats labels fill in.
        if (ownerNpc != null && String(ownerNpc).trim()) {
          setOwnerLabel(ownerNpc);
        } else {
          refreshOwnerFromContext();
        }
        render();
      } finally {
        suppress = false;
      }
      if (bridge) bridge.statsChanged(countBlocks(doc.blocks), countMedia(doc.blocks));
      restoreScroll();
    },
    setOwner(npcName) {
      setOwnerLabel(npcName);
      reapplyPageOwnerEverywhere();
    },
    setLocationsTree(payload) {
      const data = typeof payload === "string" ? JSON.parse(payload || "{}") : payload;
      setLocationsData(data || {});
    },
    setNpcNames(payload) {
      const data = typeof payload === "string" ? JSON.parse(payload || "[]") : payload;
      setNpcNamesData(Array.isArray(data) ? data : []);
    },
    getDocument() {
      // Blur first so the last keystroke / IME composition is in the DOM,
      // then flush every visible field into `doc` before Python save reads it.
      try {
        if (document.activeElement && document.activeElement.blur) {
          document.activeElement.blur();
        }
        flushEditingChips();
        flushLiveMarkdown();
      } catch (_err) {
        /* still return doc — never fail the whole save because one field choked */
      }
      try {
        doc.title = titleEl().value;
        doc.scroll_y = currentScrollY();
      } catch (_err) {
        /* keep previous title/scroll */
      }
      return JSON.stringify(doc);
    },
    setBlockClipboard(raw) {
      try {
        const data = typeof raw === "string" ? JSON.parse(raw || "[]") : raw;
        const unwrapped = unwrapClipboardPayload(data);
        blockClipboard = unwrapped.blocks;
        blockClipboardSource = unwrapped.source;
      } catch (_err) {
        blockClipboard = [];
        blockClipboardSource = null;
      }
    },
    pasteAsMirrors() {
      pasteAsMirrorBlocks();
    },
    refreshMirrors() {
      if (!bridge || typeof bridge.resolveMirrorsPayload !== "function") return;
      try {
        const enriched = bridge.resolveMirrorsPayload(JSON.stringify(doc));
        const parsed = typeof enriched === "string" ? JSON.parse(enriched || "{}") : enriched;
        if (parsed && Array.isArray(parsed.blocks)) {
          suppress = true;
          try {
            doc.blocks = parsed.blocks;
            render();
          } finally {
            suppress = false;
          }
          if (bridge) bridge.statsChanged(countBlocks(doc.blocks), countMedia(doc.blocks));
        }
      } catch (_err) {
        suppress = false;
        /* ignore */
      }
    },
    insertBlock(blockJson, pathJson, index) {
      const block = typeof blockJson === "string" ? JSON.parse(blockJson) : blockJson;
      const path = typeof pathJson === "string" ? JSON.parse(pathJson) : pathJson || { path: "root" };
      let list = doc.blocks;
      if (path.path && path.path.startsWith("block:") && path.parentId) {
        const hit = findBlock(doc.blocks, path.parentId);
        if (hit) {
          if (hit.block.type === "dropdown" || hit.block.type === "banner") {
            hit.block.open = true;
            hit.block.children = hit.block.children || [];
            list = hit.block.children;
          } else if (hit.block.type === "column") {
            hit.block.children = hit.block.children || [];
            list = hit.block.children;
          }
        }
      } else if (path.path && path.path.startsWith("list:")) {
        const parts = path.path.split(":");
        const listHit = findBlock(doc.blocks, parts[1]);
        const itemIndex = Number(parts[2] || 0);
        if (listHit?.block.items?.[itemIndex]) {
          listHit.block.items[itemIndex].blocks = listHit.block.items[itemIndex].blocks || [];
          list = listHit.block.items[itemIndex].blocks;
        }
      }
      const at = Math.max(0, Math.min(index ?? list.length, list.length));
      list.splice(at, 0, block);
      selectedIds = [block.id];
      // Recover if a previous render crash left suppress stuck (UI frozen, doc updated).
      const wasSuppressed = suppress;
      suppress = false;
      try {
        changed(true);
        emitSelection();
      } catch (err) {
        console.error("insertBlock render failed", err);
        suppress = false;
        throw err;
      }
      return `inserted:${block.id}:at=${at}:root=${doc.blocks.length}:wasSuppressed=${wasSuppressed ? 1 : 0}`;
    },
    replaceDocument(json) {
      this.load(json, mediaBase);
    },
    focusTitle() {
      titleEl().focus();
    },
    deleteBlocks(idsJson) {
      const ids = typeof idsJson === "string" ? JSON.parse(idsJson) : idsJson || [];
      deleteBlocks(Array.isArray(ids) ? ids : []);
    },
    dropTargetAt(x, y) {
      const els = document.elementsFromPoint(x, y);
      for (const el of els) {
        const blockEl = el.closest?.(".block[data-type='dropdown']");
        if (!blockEl) continue;
        const overNested = el.closest?.(".column.nested");
        if (overNested && overNested.dataset.parentId === blockEl.dataset.id) break;
        const hit = findBlock(doc.blocks, blockEl.dataset.id);
        if (!hit || hit.block.type !== "dropdown") break;
        hit.block.open = true;
        return JSON.stringify({
          path: `block:${hit.block.id}`,
          parentId: hit.block.id,
          depth: Number(blockEl.dataset.depth || 0) + 1,
          index: (hit.block.children || []).length,
        });
      }
      const column = columnAtPoint(x, y);
      const index = indexForY(column, y);
      const info = pathOfColumn(column);
      const parentId = info.parentId;
      if (parentId) {
        const hit = findBlock(doc.blocks, parentId);
        if (hit && hit.block.type === "dropdown" && !hit.block.open) {
          hit.block.open = true;
        }
      }
      return JSON.stringify({
        path: info.path || "root",
        parentId: info.parentId || "",
        depth: info.depth || 0,
        index: index ?? 0,
      });
    },
  };

  function bindBridge(host) {
    bridge = host;
    bridge.ready();
    refreshOwnerFromContext();
    reapplyPageOwnerEverywhere();
    requestMediaSoon();
    scheduleNestLayout();
  }

  if (typeof ResizeObserver !== "undefined") {
    const nestResizeObs = new ResizeObserver(() => scheduleNestLayout());
    const watchNestRoot = () => {
      const root = rootEl();
      if (root) nestResizeObs.observe(root);
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", watchNestRoot);
    } else {
      watchNestRoot();
    }
  }

  if (typeof qt !== "undefined" && qt.webChannelTransport) {
    new QWebChannel(qt.webChannelTransport, (channel) => {
      bindBridge(channel.objects.host);
    });
  } else {
    // Dev fallback without Qt
    console.warn("No Qt web channel");
  }
})();
