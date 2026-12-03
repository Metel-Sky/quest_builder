(() => {
  "use strict";

  const LEVEL_COLORS = ["#E6C229", "#F08A24", "#E23B2F", "#C41E3A", "#8E1B3A"];
  const RAIL_W = 5;
  const RAIL_GAP = 8;
  const FG = {
    gray: "#9B9A97",
    brown: "#BA856F",
    orange: "#FFA344",
    yellow: "#FFDC49",
    green: "#4DAB9A",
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

  /** @type {{version:number,title:string,blocks:any[]}} */
  let doc = { version: 1, title: "", blocks: [] };
  let mediaBase = "";
  /** @type {string[]} */
  let selectedIds = [];
  let anchorId = null;
  let bridge = null;
  let suppress = false;
  let dragIds = null;
  let dropTarget = null;
  /** @type {Record<string,{url:string,kind:string,playUrl:string,missing:string}>} */
  const mediaCache = Object.create(null);

  const rootEl = () => document.getElementById("root");
  const titleEl = () => document.getElementById("quest-title");
  const railsEl = () => document.getElementById("drop-rails");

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
  }

  function whenRowOf(host) {
    return host.closest(".qb-when-row") || host.parentElement;
  }

  function clearPeriodInRow(row) {
    if (!row) return;
    row.querySelectorAll(".qb-period").forEach((period) => {
      period.dataset.value = "";
      const btn = period.querySelector(".qb-period-btn");
      if (btn) {
        btn.textContent = "будні / вихідні";
        btn.classList.remove("is-set");
      }
    });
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
        notifyWidgetEdit(host);
      });
      host.appendChild(btn);
    });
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
      if (value === "weekdays") btn.textContent = "будні";
      else if (value === "weekends") btn.textContent = "вихідні";
      else btn.textContent = "будні / вихідні";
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
          if (host.dataset.value === opt.id) host.dataset.value = "";
          else {
            host.dataset.value = opt.id;
            clearDaysInRow(whenRowOf(host));
          }
          syncLabel();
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

  function hydrateStat(host) {
    if (!host || host.dataset.wired === "1") return;
    host.dataset.wired = "1";
    host.contentEditable = "false";
    host.classList.add("qb-stat-ctl");
    let op = host.dataset.op || "+";
    if (!["+", "-", "="].includes(op)) op = "+";
    const a = host.dataset.a || "";
    host.innerHTML = "";
    const sel = document.createElement("select");
    sel.className = "qb-stat-op";
    ["+", "-", "="].forEach((symbol) => {
      const opt = document.createElement("option");
      opt.value = symbol;
      opt.textContent = symbol;
      if (symbol === op) opt.selected = true;
      sel.appendChild(opt);
    });
    sel.addEventListener("mousedown", (ev) => ev.stopPropagation());
    sel.addEventListener("change", () => {
      host.dataset.op = sel.value || "+";
      notifyWidgetEdit(host);
    });
    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = "numeric";
    input.maxLength = 3;
    input.className = "qb-stat-num";
    input.value = a;
    input.placeholder = "000";
    input.addEventListener("mousedown", (ev) => ev.stopPropagation());
    input.addEventListener("click", (ev) => ev.stopPropagation());
    input.addEventListener("input", () => {
      input.value = input.value.replace(/\D/g, "").slice(0, 3);
      host.dataset.a = input.value;
      notifyWidgetEdit(host);
    });
    host.appendChild(sel);
    host.appendChild(input);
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
      if (unit.dataset.menuWired === "1") {
        /* already has context menu */
      } else {
        unit.dataset.menuWired = "1";
        unit.title = unit.title || "ПКМ — видалити параметр";
        unit.addEventListener("contextmenu", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          openStatUnitMenu(ev.clientX, ev.clientY, unit);
        });
      }
      const label = unit.querySelector(".qb-stat-label");
      if (label && label.getAttribute("contenteditable") === "true") {
        label.addEventListener("mousedown", (ev) => ev.stopPropagation());
        label.addEventListener("input", () => notifyWidgetEdit(unit));
      }
    });
  }

  function hydrateWidgets(root) {
    if (!root) return;
    root.querySelectorAll(".qb-days").forEach(hydrateDays);
    root.querySelectorAll(".qb-period").forEach(hydratePeriod);
    root.querySelectorAll(".qb-stat-ctl").forEach(hydrateStat);
    hydrateStatUnits(root);
  }

  function freezeWidgets(root) {
    if (!root) return;
    root.querySelectorAll(".qb-period-pop").forEach((pop) => pop.remove());
    root.querySelectorAll(".qb-days").forEach((host) => {
      const on = [...host.querySelectorAll(".qb-day-chip.is-on")].map((b) => b.dataset.day);
      host.dataset.selected = on.join(",");
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-period").forEach((host) => {
      host.replaceChildren();
      host.removeAttribute("data-wired");
    });
    root.querySelectorAll(".qb-stat-ctl").forEach((host) => {
      const sel = host.querySelector("select.qb-stat-op");
      const num = host.querySelector(".qb-stat-num");
      if (sel) host.dataset.op = sel.value || "+";
      else if (!host.dataset.op) host.dataset.op = "+";
      if (num) host.dataset.a = num.value || "";
      delete host.dataset.b;
      host.replaceChildren();
      host.removeAttribute("data-wired");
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
    return /^(Дія\b|Кінець кроку\b)/i.test(title);
  }

  function selectionTouchesLockedChrome(el) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return false;
    if (!el.contains(sel.anchorNode) && !el.contains(sel.focusNode)) return false;
    const range = sel.getRangeAt(0);
    const nodes = el.querySelectorAll(".quest-button, .quest-if, .button-add");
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

  function scrubBrokenButtonSpans(el) {
    // Pasted HTML sometimes leaves bare <span style="…"> instead of .quest-button.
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
      const label = (span.textContent || "").replace(/\s+/g, " ").trim();
      if (!label) {
        span.remove();
        return;
      }
      // Only lift spans that look like a single pasted chip (no nested blocks).
      if (span.children.length) return;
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
    return Array.from(el.childNodes)
      .map((node) => {
        if (node.nodeType === 1) {
          if (node.classList.contains("button-add")) return "";
          if (node.classList.contains("quest-button")) {
            let label = (node.textContent || "").replace(/\s+/g, " ").trim();
            if (!label) label = (node.dataset.prevLabel || "").trim();
            if (!label) label = "Кнопка";
            return `**${label}**`;
          }
          if (node.classList.contains("quest-if")) return serializeIfChip(node);
          return node.textContent || "";
        }
        return node.textContent || "";
      })
      .join("");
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
    const cloneEl = el.cloneNode(true);
    cloneEl.querySelectorAll(".button-add").forEach((node) => node.remove());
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
      html.includes("qb-stat-ctl");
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

  function render() {
    suppress = true;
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
    suppress = false;
    requestMediaSoon();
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
        if (!convertDoubleHyphenAtCaret(ev)) return;
        block.text = el.textContent || "";
        changed();
      });
      el.addEventListener("focus", () => clearBlockSelectionOutline());
      body.appendChild(el);
    } else if (block.type === "text") {
      const el = document.createElement("div");
      el.className = "text";
      el.contentEditable = "true";
      el.spellcheck = false;
      el.innerHTML = prepareHtml(block.markdown);
      const plainMd = String(block.markdown || "");
      const plainLabel = plainMd.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
      if (/Діалог\s*:/i.test(plainMd)) wrap.classList.add("qb-dialog-block");
      if (/Кнопки\s*:/i.test(plainMd) || /Кнопка\s*:/i.test(plainMd)) {
        wrap.classList.add("qb-buttons-block");
      }
      if (/Стати/i.test(plainLabel) || plainMd.includes("qb-stat")) {
        wrap.classList.add("qb-stats-block");
      }
      if (
        /^(owner|id|місце|де|передумова|коли|час|телепорт|сейв|прапор|змінн|доп\.?\s*інфо)/i.test(plainLabel) ||
        plainMd.includes("qb-days") ||
        plainMd.includes("qb-when-row")
      ) {
        wrap.classList.add("qb-field-row");
      }
      hydrateWidgets(el);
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
    } else if (block.type === "image" || block.type === "video" || block.type === "launch") {
      body.appendChild(renderMedia(block));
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
    const colorBtn = makeLineColorButton(block, title, "color");
    colorBtn.title = "Колір назви";
    head.appendChild(colorBtn);
    box.appendChild(head);

    if (block.open) {
      if (dropdownNeedsNote(block)) {
        const note = document.createElement("div");
        note.className = "note";
        note.contentEditable = "true";
        note.spellcheck = false;
        note.innerHTML = prepareHtml(block.markdown);
        hydrateWidgets(note);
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
    text.addEventListener("focus", () => clearBlockSelectionOutline());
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
      nested.style.marginLeft = "20px";
      item.children.forEach((child, i) => nested.appendChild(renderListItem(block, child, i, depth)));
      row.appendChild(nested);
    }

    if ((item.blocks || []).length) {
      const col = document.createElement("div");
      col.className = "column nested";
      col.dataset.path = `list:${block.id}:${index}`;
      col.dataset.depth = String(depth + 1);
      col.dataset.parentId = block.id;
      item.blocks.forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      row.appendChild(col);
    }
    return row;
  }

  function renderColumns(block, depth) {
    const grid = document.createElement("div");
    grid.className = "columns";
    (block.children || []).forEach((colBlock) => {
      const col = document.createElement("div");
      col.className = "column";
      col.dataset.path = `block:${colBlock.id}`;
      col.dataset.depth = String(depth + 1);
      col.dataset.parentId = colBlock.id;
      (colBlock.children || []).forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      grid.appendChild(col);
    });
    return grid;
  }

  function toggleDropdown(block, box, arrow, depth) {
    block.open = !block.open;
    arrow.textContent = block.open ? "▼" : "▶";
    const wrap = box.closest(".block");
    let col = box.querySelector(":scope > .column.nested");
    if (!block.open) {
      if (col) col.remove();
      if (wrap) wrap.classList.remove("has-nested");
      const note = box.querySelector(":scope > .note");
      if (note) note.remove();
      emitChange();
      return;
    }
    if (wrap) wrap.classList.add("has-nested");
    if (dropdownNeedsNote(block) && !box.querySelector(":scope > .note")) {
      const note = document.createElement("div");
      note.className = "note";
      note.contentEditable = "true";
      note.spellcheck = false;
      note.innerHTML = prepareHtml(block.markdown);
      hydrateWidgets(note);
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
      (block.children || []).forEach((child) => col.appendChild(renderBlock(child, depth + 1)));
      box.appendChild(col);
      // Restore cached media without a network round-trip.
      col.querySelectorAll(".media-frame[data-media-id]").forEach((frame) => {
        applyMediaToFrame(frame.dataset.mediaId);
      });
      requestMedia();
    }
    emitChange();
  }

  function renderMedia(block) {
    const box = document.createElement("div");
    box.className = "media";
    const width = Math.max(100, Math.min(1100, block.media_width || 420));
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
      well.style.width = `${width}px`;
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
      frame.style.width = `${width}px`;
      frame.dataset.mediaId = block.id;
      const grip = document.createElement("div");
      grip.className = "media-resize";
      grip.title = "Змінити розмір";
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
    const onMove = (ev) => {
      const next = Math.max(100, Math.min(1100, startW + (ev.clientX - startX)));
      frame.style.width = `${next}px`;
      block.media_width = Math.round(next);
    };
    const onUp = () => {
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseup", onUp);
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
        if (ev.key === "Backspace") {
          const unit = statUnitBeforeCaret(el);
          if (unit) {
            ev.preventDefault();
            removeStatUnit(unit);
            if (field === "markdown") block.markdown = serializeEditable(el);
            else if (field === "title") block.title = serializeTitleNodes(el);
            changed();
            return;
          }
        }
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

  function changed(rerender = false) {
    if (suppress) return;
    if (rerender) {
      flushEditingChips();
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
    if (playingVideoId === id) clearPlayingVideoLayout();
    const safe = String(id).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    const frame = document.querySelector(`.media-frame[data-media-id="${safe}"]`);
    if (!frame) return;
    const playing = frame.querySelector("video[src]");
    // Keep playback mounted; still attach a late poster when the thumb arrives.
    if (playing && !cached.missing) {
      if (cached.url && playing.getAttribute("poster") !== cached.url) {
        playing.poster = cached.url;
      }
      frame.dataset.ready = "1";
      return;
    }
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
      return;
    }
    const width = frame.style.width || "420px";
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
      frame.appendChild(img);
    } else if (cached.playUrl) {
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
      play.title = "Грати";
      play.textContent = "▶";
      play.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        startVideoPlayback(frame, id, width);
      });
      frame.appendChild(play);
    }
    if (grip) frame.appendChild(grip);
    else {
      const hit = findBlock(doc.blocks, id);
      if (hit) {
        const g = document.createElement("div");
        g.className = "media-resize";
        g.title = "Змінити розмір";
        frame.appendChild(g);
        wireMediaResize(frame, hit.block, g);
      }
    }
    frame.style.width = width;
    frame.dataset.ready = "1";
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

  function mediaFrameById(id) {
    const safe = String(id).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    return document.querySelector(`.media-frame[data-media-id="${safe}"]`);
  }

  function pushPlayingVideoLayout(id) {
    if (!bridge || typeof bridge.layoutVideo !== "function") return;
    const frame = mediaFrameById(id);
    if (!frame) return;
    const rect = frame.getBoundingClientRect();
    bridge.layoutVideo(id, rect.left, rect.top, rect.width, rect.height || 1);
  }

  function bindPlayingVideoLayout(id) {
    playingVideoId = id || "";
    if (playingLayoutBound) return;
    playingLayoutBound = true;
    const sync = () => {
      if (!playingVideoId) return;
      pushPlayingVideoLayout(playingVideoId);
    };
    window.addEventListener("scroll", sync, true);
    window.addEventListener("resize", sync);
  }

  function clearPlayingVideoLayout() {
    playingVideoId = "";
  }

  window.setPlayingMediaWidth = function setPlayingMediaWidth(id, width) {
    const w = Math.max(100, Math.min(1100, Math.round(Number(width) || 0)));
    const frame = mediaFrameById(id);
    const hit = findBlock(doc.blocks, id);
    if (hit) hit.block.media_width = w;
    if (frame) {
      frame.style.width = `${w}px`;
      // Keep a poster/placeholder under the Qt overlay so layout height tracks width.
      const well = frame.querySelector(".media-well, .media-poster, video");
      if (well && well.classList?.contains("media-well")) {
        well.style.aspectRatio = "16 / 9";
      }
    }
    pushPlayingVideoLayout(id);
  };

  function startVideoPlayback(frame, id, width) {
    const cached = mediaCache[id];
    if (!cached?.playUrl) return;
    // Qt WebEngine builds usually lack H.264 — play via Qt Multimedia overlay.
    if (bridge && typeof bridge.playVideo === "function") {
      const rect = frame.getBoundingClientRect();
      bridge.playVideo(id, rect.left, rect.top, rect.width, rect.height || 1);
      bindPlayingVideoLayout(id);
      return;
    }
    const grip = frame.querySelector(".media-resize");
    frame.innerHTML = "";
    const video = document.createElement("video");
    video.controls = true;
    video.playsInline = true;
    video.preload = "auto";
    video.style.width = "100%";
    video.style.display = "block";
    video.style.background = "#111";
    if (cached.url) video.poster = cached.url;
    video.src = cached.playUrl;
    frame.appendChild(video);
    if (grip) frame.appendChild(grip);
    frame.style.width = width || frame.style.width;
    const snap = () => captureVideoPoster(video, id);
    video.addEventListener("error", () => {
      const well = document.createElement("div");
      well.className = "media-well";
      well.style.width = "100%";
      well.textContent = "Не вдалося відтворити відео в браузері";
      frame.innerHTML = "";
      frame.appendChild(well);
      if (grip) frame.appendChild(grip);
    });
    video.addEventListener("loadeddata", snap, { once: true });
    video.addEventListener("ended", () => {
      snap();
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
      made.children = [emptyBlock("column"), emptyBlock("column")];
      made.children[0].children = [left];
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
    if (bridge) bridge.checkpoint();
    for (const id of removable.slice()) {
      const hit = findBlock(doc.blocks, id);
      if (hit) hit.list.splice(hit.index, 1);
    }
    selectedIds = selectedIds.filter((id) => findBlock(doc.blocks, id));
    if (!selectedIds.length) anchorId = null;
    changed(true);
    emitSelection();
  }

  let blockClipboard = [];

  function shareBlockClipboard(blocks) {
    blockClipboard = Array.isArray(blocks) ? blocks : [];
    if (!bridge) return;
    try {
      if (blockClipboard.length) bridge.setBlockClipboard(JSON.stringify(blockClipboard));
      else bridge.clearBlockClipboard();
    } catch (_err) {
      /* bridge may be unavailable */
    }
  }

  function syncBlockClipboardFromHost() {
    if (!bridge || typeof bridge.getBlockClipboard !== "function") return;
    try {
      const raw = bridge.getBlockClipboard();
      const data = typeof raw === "string" ? JSON.parse(raw || "[]") : raw;
      if (Array.isArray(data) && data.length) blockClipboard = data;
    } catch (_err) {
      /* ignore */
    }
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

  function makeLineColorButton(block, targetEl, field) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "color-btn";
    btn.textContent = "A";
    btn.title = "Колір тексту";
    if (block[field]) btn.style.color = block[field];
    btn.addEventListener("mousedown", (ev) => ev.preventDefault());
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openColorMenu(btn, (hex) => {
        if (field === "color") applyBlockColor(block, targetEl, hex);
        else {
          block[field] = hex;
          if (hex) targetEl.style.color = hex;
          else targetEl.style.color = "";
        }
        btn.style.color = hex || "";
        if (bridge) bridge.checkpoint();
        changed();
      });
    });
    return btn;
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
      if (ctx && (ctx.edit.classList.contains("dd-title") || ctx.edit.classList.contains("heading"))) {
        applyBlockColor(ctx.block, ctx.edit, "");
        if (ctx.edit.classList.contains("dd-title")) ctx.block.title = serializeTitleNodes(ctx.edit);
        else ctx.block.text = ctx.edit.textContent || "";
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
        // Dropdown / heading titles keep color on block.color — otherwise a
        // later re-render restores the preset orange and the format-bar tint vanishes.
        if (ctx && (ctx.edit.classList.contains("dd-title") || ctx.edit.classList.contains("heading"))) {
          applyBlockColor(ctx.block, ctx.edit, FG[key]);
          if (ctx.edit.classList.contains("dd-title")) ctx.block.title = serializeTitleNodes(ctx.edit);
          else ctx.block.text = ctx.edit.textContent || "";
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
  document.addEventListener("scroll", () => placeFormatBar(), true);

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
    for (let i = 0; i <= depth; i++) {
      const color = LEVEL_COLORS[Math.min(i, LEVEL_COLORS.length - 1)];
      const rail = document.createElement("div");
      rail.className = "rail";
      rail.style.background = color;
      rail.style.left = `${gutter - 36 + i * (RAIL_W + RAIL_GAP)}px`;
      rail.style.top = `${column.getBoundingClientRect().top}px`;
      rail.style.height = `${Math.max(0, lineY - column.getBoundingClientRect().top)}px`;
      rails.appendChild(rail);
    }
    const line = document.createElement("div");
    line.className = "rail-line";
    const color = LEVEL_COLORS[Math.min(depth, LEVEL_COLORS.length - 1)];
    line.style.background = color;
    line.style.left = `${gutter - 36}px`;
    line.style.top = `${lineY}px`;
    line.style.width = `${Math.min(520, column.getBoundingClientRect().width + 36)}px`;
    rails.appendChild(line);
  }

  function onDragOver(ev) {
    const types = [...(ev.dataTransfer.types || [])];
    const moving = !!dragIds || types.includes("application/x-quest-move") || types.some((t) => String(t).includes("text"));
    const creating = types.includes("application/x-quest-block") || types.includes("Files");
    if (!moving && !creating) return;
    ev.preventDefault();
    ev.dataTransfer.dropEffect = dragIds ? "move" : "copy";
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

    const neu = ev.dataTransfer.getData("application/x-quest-block");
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
      pasteCopiedBlocks();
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
    load(json, base) {
      suppress = true;
      doc = typeof json === "string" ? JSON.parse(json) : json;
      if (!doc.blocks) doc.blocks = [];
      mediaBase = base || "";
      selectedIds = [];
      anchorId = null;
      for (const key of Object.keys(mediaCache)) delete mediaCache[key];
      render();
      suppress = false;
      if (bridge) bridge.statsChanged(countBlocks(doc.blocks), countMedia(doc.blocks));
    },
    getDocument() {
      flushEditingChips();
      doc.title = titleEl().value;
      return JSON.stringify(doc);
    },
    setBlockClipboard(raw) {
      try {
        const data = typeof raw === "string" ? JSON.parse(raw || "[]") : raw;
        blockClipboard = Array.isArray(data) ? data : [];
      } catch (_err) {
        blockClipboard = [];
      }
    },
    insertBlock(blockJson, pathJson, index) {
      const block = typeof blockJson === "string" ? JSON.parse(blockJson) : blockJson;
      const path = typeof pathJson === "string" ? JSON.parse(pathJson) : pathJson || { path: "root" };
      let list = doc.blocks;
      if (path.path && path.path.startsWith("block:") && path.parentId) {
        const hit = findBlock(doc.blocks, path.parentId);
        if (hit) {
          if (hit.block.type === "dropdown") {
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
      changed(true);
      emitSelection();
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
    requestMediaSoon();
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
