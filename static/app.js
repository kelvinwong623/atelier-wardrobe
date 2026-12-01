/* Atelier Wardrobe & AI Stylist Frontend (Zero-Server-Storage Architecture) */

import { GoogleDriveStore, LocalBrowserStore } from "/static/storage.js";

const state = {
  storageMode: null, // "local" | "gdrive"
  gdrive: null,
  serverConfig: { google_client_id: "", has_server_gemini_key: false },
  settings: {
    name: "My Wardrobe",
    email: "",
    preferred_unit: "F",
    default_city: "",
    gemini_api_key: "",
  },
  wardrobe: [],
  outfits: [],
  trends: [],
  recommendations: [],
  activeView: "wardrobe",
  catFilter: "all",
  seasonFilter: "all",
  sortBy: "newest",
  searchQuery: "",
  favOnly: false,
  weatherCondition: "sunny",
  scanQueue: [],
  pendingSaveOutfitIndex: null,
  pendingSwap: null,
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function uid() {
  return (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now().toString(36));
}

function toast(msg, isError = false) {
  const root = $("#toast-root");
  const el = document.createElement("div");
  el.className = `toast${isError ? " error" : ""}`;
  el.textContent = msg;
  root.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function toDisplayTemp(tempF) {
  if (state.settings?.preferred_unit === "C") {
    return `${Math.round(((tempF - 32) * 5) / 9)}°C`;
  }
  return `${Math.round(tempF)}°F`;
}

function inputTempToF(val) {
  const num = Number(val);
  if (Number.isNaN(num)) return 68;
  if (state.settings?.preferred_unit === "C") {
    return Math.round((num * 9) / 5 + 32);
  }
  return Math.round(num);
}

function fToInputTemp(tempF) {
  if (state.settings?.preferred_unit === "C") {
    return Math.round(((tempF - 32) * 5) / 9);
  }
  return Math.round(tempF);
}

/* ---------- STORAGE PERSISTENCE ABSTRACTION ---------- */

async function persistAll() {
  if (state.storageMode === "gdrive" && state.gdrive) {
    await state.gdrive.saveAll({
      items: state.wardrobe,
      outfits: state.outfits,
      settings: state.settings,
    });
    updateStorageIndicators();
  } else {
    await LocalBrowserStore.replaceAll({
      items: state.wardrobe,
      outfits: state.outfits,
      settings: state.settings,
    });
  }
}

async function persistItem(item) {
  const idx = state.wardrobe.findIndex((i) => i.id === item.id);
  if (idx >= 0) {
    state.wardrobe[idx] = item;
  } else {
    state.wardrobe.unshift(item);
  }
  if (state.storageMode === "gdrive") {
    await persistAll();
  } else {
    await LocalBrowserStore.saveItem(item);
  }
}

async function removeItem(itemId) {
  state.wardrobe = state.wardrobe.filter((i) => i.id !== itemId);
  if (state.storageMode === "gdrive") {
    await persistAll();
  } else {
    await LocalBrowserStore.deleteItem(itemId);
  }
}

async function persistOutfit(outfit) {
  const idx = state.outfits.findIndex((o) => o.id === outfit.id);
  if (idx >= 0) {
    state.outfits[idx] = outfit;
  } else {
    state.outfits.unshift(outfit);
  }
  if (state.storageMode === "gdrive") {
    await persistAll();
  } else {
    await LocalBrowserStore.saveOutfit(outfit);
  }
}

async function removeOutfit(outfitId) {
  state.outfits = state.outfits.filter((o) => o.id !== outfitId);
  if (state.storageMode === "gdrive") {
    await persistAll();
  } else {
    await LocalBrowserStore.deleteOutfit(outfitId);
  }
}

/* ---------- IMAGE COMPRESSION & COLOR EXTRACTION ---------- */

function rgbToHex(r, g, b) {
  const toHex = (n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`.toUpperCase();
}

function processImageFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read image file."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("Unsupported image format."));
      img.onload = () => {
        const maxDim = 720;
        let w = img.naturalWidth || 600;
        let h = img.naturalHeight || 600;
        if (w > maxDim || h > maxDim) {
          const scale = maxDim / Math.max(w, h);
          w = Math.round(w * scale);
          h = Math.round(h * scale);
        }
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, w, h);

        const sampleW = 64;
        const sampleH = 64;
        const mini = document.createElement("canvas");
        mini.width = sampleW;
        mini.height = sampleH;
        const mctx = mini.getContext("2d");
        mctx.drawImage(canvas, 0, 0, sampleW, sampleH);
        const pixels = mctx.getImageData(0, 0, sampleW, sampleH).data;

        const buckets = new Map();
        const x0 = Math.floor(sampleW * 0.22);
        const x1 = Math.floor(sampleW * 0.78);
        const y0 = Math.floor(sampleH * 0.18);
        const y1 = Math.floor(sampleH * 0.82);

        for (let y = y0; y < y1; y++) {
          for (let x = x0; x < x1; x++) {
            const idx = (y * sampleW + x) * 4;
            if (pixels[idx + 3] < 120) continue;
            const r = pixels[idx];
            const g = pixels[idx + 1];
            const b = pixels[idx + 2];
            const key = `${Math.round(r / 24) * 24},${Math.round(g / 24) * 24},${Math.round(b / 24) * 24}`;
            const cur = buckets.get(key) || { count: 0, rSum: 0, gSum: 0, bSum: 0 };
            cur.count += 1;
            cur.rSum += r;
            cur.gSum += g;
            cur.bSum += b;
            buckets.set(key, cur);
          }
        }

        const sorted = Array.from(buckets.values()).sort((a, b) => b.count - a.count);
        const dom = sorted[0]
          ? rgbToHex(sorted[0].rSum / sorted[0].count, sorted[0].gSum / sorted[0].count, sorted[0].bSum / sorted[0].count)
          : "#3F3F46";
        let sec = "";
        if (sorted[1] && sorted[1].count > (sorted[0]?.count || 1) * 0.28) {
          sec = rgbToHex(sorted[1].rSum / sorted[1].count, sorted[1].gSum / sorted[1].count, sorted[1].bSum / sorted[1].count);
        }

        const dataUrl = canvas.toDataURL("image/jpeg", 0.80);
        resolve({
          dataUrl,
          dominantHex: dom,
          secondaryHex: sec !== dom ? sec : "",
          filename: file.name,
        });
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

/* ---------- LAUNCH & STORAGE BOOTSTRAP ---------- */

async function bootstrap() {
  try {
    state.serverConfig = await api("/api/config");
  } catch {
    state.serverConfig = { google_client_id: "", has_server_gemini_key: false };
  }

  const savedClientId = localStorage.getItem("atelier_google_client_id") || state.serverConfig.google_client_id || "";
  $("#gdrive-client-id").value = savedClientId;
  $("#settings-gdrive-client-id").value = savedClientId;

  // Check if local browser storage already has data
  try {
    const existing = await LocalBrowserStore.loadAll();
    if (existing.items.length > 0 || existing.settings) {
      const banner = $("#existing-local-banner");
      banner.textContent = `Found ${existing.items.length} pieces and ${existing.outfits.length} saved looks in this browser's IndexedDB.`;
      banner.classList.remove("hidden");
      if (existing.settings?.name) {
        $("#local-name").value = existing.settings.name;
      }
      if (existing.items.length > 0) {
        $("#local-starter").checked = false;
      }
    }
  } catch {
    // Ignore IndexedDB probe issues
  }

  // Auto-open local session if user previously chose local mode in this browser
  const lastMode = localStorage.getItem("atelier_last_storage_mode");
  if (lastMode === "local") {
    await enterLocalStorage(false);
    return;
  }

  showLaunchScreen();
}

function showLaunchScreen() {
  $("#auth-screen").classList.remove("hidden");
  $("#app-shell").classList.add("hidden");
}

async function enterLocalStorage(seedIfChecked = true) {
  const existing = await LocalBrowserStore.loadAll();
  state.storageMode = "local";
  state.gdrive = null;
  localStorage.setItem("atelier_last_storage_mode", "local");

  state.wardrobe = existing.items || [];
  state.outfits = existing.outfits || [];
  state.settings = {
    name: $("#local-name").value.trim() || existing.settings?.name || "My Wardrobe",
    email: "",
    preferred_unit: existing.settings?.preferred_unit || "F",
    default_city: existing.settings?.default_city || "",
    gemini_api_key: existing.settings?.gemini_api_key || "",
  };

  if (seedIfChecked && $("#local-starter").checked && state.wardrobe.length === 0) {
    await addStarterBundle();
  } else {
    await LocalBrowserStore.saveSettings(state.settings);
  }

  await enterApp();
}

async function enterGoogleDriveStorage(clientId) {
  const cleanId = (clientId || "").trim();
  if (!cleanId) {
    throw new Error("Please enter a Google OAuth Client ID first.");
  }
  localStorage.setItem("atelier_google_client_id", cleanId);
  const drive = new GoogleDriveStore(cleanId);
  const profile = await drive.connect("consent");

  state.storageMode = "gdrive";
  state.gdrive = drive;
  localStorage.setItem("atelier_last_storage_mode", "gdrive");

  const loaded = await drive.loadAll();
  state.wardrobe = loaded.items || [];
  state.outfits = loaded.outfits || [];
  state.settings = {
    name: loaded.settings?.name || profile.name || "Google Drive User",
    email: profile.email || loaded.settings?.email || "",
    preferred_unit: loaded.settings?.preferred_unit || "F",
    default_city: loaded.settings?.default_city || "",
    gemini_api_key: loaded.settings?.gemini_api_key || "",
  };

  await enterApp();
  toast(`Connected to Google Drive (${profile.email || profile.name}).`);
}

async function enterApp() {
  $("#auth-screen").classList.add("hidden");
  $("#app-shell").classList.remove("hidden");
  await loadTrends();
  syncUserUI();
  renderWardrobe();
  renderSavedOutfits();
  switchView(state.activeView || "wardrobe");
}

function updateStorageIndicators() {
  const isDrive = state.storageMode === "gdrive";
  const label = isDrive ? "Google Drive" : "Local Browser";
  $("#sidebar-storage-pill").textContent = isDrive ? "Google Drive · 0B on server" : "Local Browser · 0B on server";
  $("#mobile-storage-badge").textContent = label;
  $("#wardrobe-storage-label").textContent = isDrive
    ? `your Google Drive (${state.settings.email || "synced"})`
    : "this browser's IndexedDB";

  $("#gdrive-upgrade-box").classList.toggle("hidden", isDrive);
  $("#gdrive-connected-box").classList.toggle("hidden", !isDrive);

  const syncedNote = state.gdrive?.lastSyncedAt
    ? ` Last synced: ${new Date(state.gdrive.lastSyncedAt).toLocaleTimeString()}.`
    : "";
  $("#storage-detail-box").innerHTML = isDrive
    ? `<strong>Google Drive Sync Active</strong> (${esc(state.settings.email || state.settings.name)}). Your closet lives in <code>Atelier Wardrobe/atelier-wardrobe.json</code> on your Drive.${esc(syncedNote)} <strong>Zero data is stored on our website server.</strong>`
    : `<strong>Local Browser Storage (IndexedDB) Active.</strong> All ${state.wardrobe.length} pieces and ${state.outfits.length} saved looks are stored only on this device. <strong>Zero data is stored on our website server.</strong>`;
}

function syncUserUI() {
  const s = state.settings;
  const hasGemini = Boolean((s.gemini_api_key || "").trim() || state.serverConfig.has_server_gemini_key);
  $("#sidebar-user-name").textContent = s.name || "My Wardrobe";
  $("#sidebar-avatar").textContent = (s.name || "A").charAt(0).toUpperCase();
  $("#sidebar-ai-mode").textContent = hasGemini ? "Gemini Vision Active" : "Smart Color Scan";

  $("#set-name").value = s.name || "";
  $("#set-unit").value = s.preferred_unit || "F";
  $("#set-city").value = s.default_city || "";
  $("#set-gemini-key").value = "";

  const masked = s.gemini_api_key?.length >= 4 ? `••••${s.gemini_api_key.slice(-4)}` : "";
  $("#gemini-key-status").textContent = s.gemini_api_key
    ? `Personal Gemini key saved in your ${state.storageMode === "gdrive" ? "Google Drive" : "browser"} (${masked}).`
    : "No personal Gemini key saved yet. Local Color & Smart Scan works offline without a key.";

  $("#temp-unit-label").textContent = s.preferred_unit === "C" ? "°C" : "°F";
  if (s.default_city && !$("#wx-city").value) {
    $("#wx-city").value = s.default_city;
  }

  $("#ai-status-banner").innerHTML = hasGemini
    ? "<strong>Gemini AI Vision Ready:</strong> Photos are analyzed in memory by Gemini and saved straight to your browser or Google Drive (nothing stored on server)."
    : "<strong>Local Color &amp; Smart Scan Active:</strong> Photos are analyzed in memory using color extraction and garment rules. Add a free Gemini API key in <em>Storage &amp; AI</em> anytime for full multimodal photo vision.";

  updateStorageIndicators();
}

/* ---------- NAVIGATION ---------- */

function switchView(viewName) {
  state.activeView = viewName;
  $$(".view").forEach((el) => {
    el.classList.toggle("hidden", el.id !== `view-${viewName}`);
    el.classList.toggle("active", el.id === `view-${viewName}`);
  });
  $$(".nav-btn, .mnav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });

  if (viewName === "stylist") {
    populateAnchorSelect();
  }
}

/* ---------- WARDROBE CATALOG (CLIENT FILTERING) ---------- */

function getFilteredWardrobe() {
  let items = [...state.wardrobe];
  if (state.catFilter !== "all") {
    items = items.filter((i) => i.category === state.catFilter);
  }
  if (state.seasonFilter !== "all") {
    items = items.filter((i) => (i.seasons || []).includes(state.seasonFilter));
  }
  const q = state.searchQuery.toLowerCase().trim();
  if (q) {
    items = items.filter(
      (i) =>
        (i.name || "").toLowerCase().includes(q) ||
        (i.category || "").toLowerCase().includes(q) ||
        (i.subcategory || "").toLowerCase().includes(q) ||
        (i.primary_color || "").toLowerCase().includes(q) ||
        (i.fabric || "").toLowerCase().includes(q) ||
        (i.pattern || "").toLowerCase().includes(q) ||
        (i.notes || "").toLowerCase().includes(q) ||
        (i.style_tags || []).some((t) => t.toLowerCase().includes(q))
    );
  }
  if (state.sortBy === "worn") {
    items.sort((a, b) => (b.wear_count || 0) - (a.wear_count || 0));
  } else if (state.sortBy === "color") {
    items.sort((a, b) => (a.primary_color || "").localeCompare(b.primary_color || ""));
  } else if (state.sortBy === "name") {
    items.sort((a, b) => (a.name || "").localeCompare(b.name || ""));
  } else {
    items.sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
  }
  return items;
}

function renderWardrobe() {
  const grid = $("#wardrobe-grid");
  const empty = $("#wardrobe-empty");
  const summary = $("#wardrobe-summary");
  const items = getFilteredWardrobe();

  $("#nav-wardrobe-count").textContent = state.wardrobe.length;

  if (!items.length) {
    grid.innerHTML = "";
    summary.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");

  const uniqueColors = [];
  const seenHex = new Set();
  for (const item of items) {
    if (!seenHex.has(item.primary_hex)) {
      seenHex.add(item.primary_hex);
      uniqueColors.push({ hex: item.primary_hex, name: item.primary_color });
    }
    if (uniqueColors.length >= 10) break;
  }

  summary.innerHTML = `
    <span><strong>${items.length}</strong> ${items.length === 1 ? "piece" : "pieces"} shown</span>
    <span class="palette-dots">
      Palette:
      ${uniqueColors.map((c) => `<span class="palette-dot" title="${esc(c.name)}" style="background:${esc(c.hex)}"></span>`).join("")}
    </span>
  `;

  grid.innerHTML = items
    .map(
      (item) => `
      <article class="garment-card" data-item-id="${esc(item.id)}" tabindex="0">
        <div class="garment-media">
          <img src="${esc(item.image_data)}" alt="${esc(item.name)}" loading="lazy" />
          <span class="cat-tag">${esc(item.category)}</span>
          <span class="color-badge">
            <span class="swatch-mini" style="background:${esc(item.primary_hex)}"></span>
            ${esc(item.primary_color)}
          </span>
        </div>
        <div class="garment-body">
          <h3 class="garment-title">${esc(item.name)}</h3>
          <div class="garment-meta">${esc(item.fabric)} · ${esc(item.fit)} · ${toDisplayTemp(item.temp_min_f)}–${toDisplayTemp(item.temp_max_f)}</div>
          <div class="tag-row">
            ${(item.seasons || []).slice(0, 3).map((s) => `<span class="mini-tag">${esc(s)}</span>`).join("")}
            ${item.manually_edited ? `<span class="mini-tag">Edited</span>` : `<span class="mini-tag">${esc(item.ai_source === "gemini" ? "Gemini AI" : "AI Scanned")}</span>`}
          </div>
        </div>
      </article>
    `
    )
    .join("");
}

function openItemModal(itemId) {
  const item = state.wardrobe.find((i) => i.id === itemId);
  if (!item) return;

  $("#edit-id").value = item.id;
  $("#edit-img").src = item.image_data;
  $("#edit-wear-count").textContent = item.wear_count || 0;
  $("#edit-name").value = item.name;
  $("#edit-category").value = item.category;
  $("#edit-subcategory").value = item.subcategory || "";
  $("#edit-primary-hex").value = item.primary_hex || "#3F3F46";
  $("#edit-primary-color").value = item.primary_color || "";
  $("#edit-secondary-hex").value = item.secondary_hex || "#FFFFFF";
  $("#edit-secondary-color").value = item.secondary_color || "";
  $("#edit-pattern").value = item.pattern || "Solid";
  $("#edit-fabric").value = item.fabric || "Cotton";
  $("#edit-fit").value = item.fit || "Regular";
  $("#edit-formality").value = String(item.formality || 2);
  $("#edit-tmin").value = item.temp_min_f;
  $("#edit-tmax").value = item.temp_max_f;
  $("#edit-style-tags").value = (item.style_tags || []).join(", ");
  $("#edit-notes").value = item.notes || "";

  $$("#edit-seasons input[type='checkbox']").forEach((cb) => {
    cb.checked = (item.seasons || []).includes(cb.value);
  });
  $$("#edit-weather-tags input[type='checkbox']").forEach((cb) => {
    cb.checked = (item.weather_tags || []).includes(cb.value);
  });

  $("#item-modal").classList.remove("hidden");
}

function closeModal(id) {
  $(`#${id}`).classList.add("hidden");
}

/* ---------- UPLOAD & AI SCAN QUEUE ---------- */

async function handleSelectedFiles(fileList) {
  const files = Array.from(fileList || []).filter((f) => f.type.startsWith("image/"));
  if (!files.length) return;
  const hint = $("#upload-hint").value.trim();
  toast(`Scanning ${files.length} ${files.length === 1 ? "photo" : "photos"}...`);

  for (const file of files) {
    try {
      const processed = await processImageFile(file);
      const res = await api("/api/analyze", {
        method: "POST",
        body: JSON.stringify({
          image_data: processed.dataUrl,
          filename: processed.filename,
          hint,
          dominant_hex: processed.dominantHex,
          secondary_hex: processed.secondaryHex,
          gemini_api_key: state.settings.gemini_api_key || "",
        }),
      });
      state.scanQueue.push({
        tempId: uid(),
        image_data: processed.dataUrl,
        ...res.analysis,
      });
      renderScanQueue();
    } catch (err) {
      toast(`Failed to scan ${file.name}: ${err.message}`, true);
    }
  }
}

function renderScanQueue() {
  const sec = $("#scan-queue-section");
  const container = $("#scan-queue");
  $("#queue-count").textContent = state.scanQueue.length;
  if (!state.scanQueue.length) {
    sec.classList.add("hidden");
    container.innerHTML = "";
    return;
  }
  sec.classList.remove("hidden");
  container.innerHTML = state.scanQueue
    .map(
      (q, idx) => `
      <div class="queue-card" data-q-idx="${idx}">
        <div class="queue-thumb">
          <img src="${esc(q.image_data)}" alt="${esc(q.name)}" />
        </div>
        <div class="queue-fields">
          <div class="queue-top-row">
            <span class="source-pill">${q.ai_source === "gemini" ? "Gemini Vision Scan" : "Color + Smart Scan"}</span>
            <button type="button" class="btn btn-sm btn-danger" data-q-remove="${idx}">Discard</button>
          </div>
          <div class="two-col">
            <label class="field">
              <span>Name</span>
              <input type="text" data-q-field="name" value="${esc(q.name)}" />
            </label>
            <label class="field">
              <span>Category</span>
              <select data-q-field="category">
                ${["tops", "bottoms", "outerwear", "dresses", "shoes", "accessories"]
                  .map((c) => `<option value="${c}" ${q.category === c ? "selected" : ""}>${c}</option>`)
                  .join("")}
              </select>
            </label>
          </div>
          <div class="three-col">
            <label class="field">
              <span>Color Name</span>
              <div class="color-input-row">
                <input type="color" data-q-field="primary_hex" value="${esc(q.primary_hex)}" />
                <input type="text" data-q-field="primary_color" value="${esc(q.primary_color)}" />
              </div>
            </label>
            <label class="field">
              <span>Fabric</span>
              <input type="text" data-q-field="fabric" value="${esc(q.fabric)}" />
            </label>
            <label class="field">
              <span>Formality (1–5)</span>
              <select data-q-field="formality">
                ${[1, 2, 3, 4, 5]
                  .map((n) => `<option value="${n}" ${Number(q.formality) === n ? "selected" : ""}>${n}</option>`)
                  .join("")}
              </select>
            </label>
          </div>
          <div class="two-col">
            <label class="field">
              <span>Style Tags</span>
              <input type="text" data-q-field="style_tags" value="${esc((q.style_tags || []).join(", "))}" />
            </label>
            <div style="display:flex;align-items:flex-end;justify-content:flex-end;">
              <button type="button" class="btn btn-primary" data-q-save="${idx}">Save Piece to Closet</button>
            </div>
          </div>
        </div>
      </div>
    `
    )
    .join("");
}

function readQueueCardEdits(idx) {
  const card = document.querySelector(`.queue-card[data-q-idx="${idx}"]`);
  const item = { ...state.scanQueue[idx] };
  if (!card) return item;
  card.querySelectorAll("[data-q-field]").forEach((el) => {
    const key = el.dataset.qField;
    if (key === "style_tags") {
      item[key] = el.value.split(",").map((s) => s.trim()).filter(Boolean);
    } else if (key === "formality") {
      item[key] = Number(el.value);
    } else {
      item[key] = el.value;
    }
  });
  return item;
}

async function saveQueueItem(idx) {
  const edited = readQueueCardEdits(idx);
  const now = new Date().toISOString();
  const newItem = {
    id: uid(),
    name: edited.name,
    category: edited.category,
    subcategory: edited.subcategory || "",
    primary_color: edited.primary_color,
    primary_hex: edited.primary_hex,
    secondary_color: edited.secondary_color || "",
    secondary_hex: edited.secondary_hex || "",
    pattern: edited.pattern || "Solid",
    fabric: edited.fabric || "Cotton",
    fit: edited.fit || "Regular",
    formality: Number(edited.formality) || 2,
    seasons: edited.seasons || ["spring", "fall"],
    temp_min_f: Number(edited.temp_min_f) || 50,
    temp_max_f: Number(edited.temp_max_f) || 80,
    weather_tags: edited.weather_tags || [],
    style_tags: edited.style_tags || [],
    notes: edited.notes || "",
    image_data: edited.image_data,
    ai_source: edited.ai_source || "local-smart-scan",
    ai_confidence: edited.ai_confidence || 0.8,
    manually_edited: true,
    wear_count: 0,
    created_at: now,
    updated_at: now,
  };
  await persistItem(newItem);
  state.scanQueue.splice(idx, 1);
  renderScanQueue();
  renderWardrobe();
  updateStorageIndicators();
  toast(`Saved "${newItem.name}".`);
}

/* ---------- STYLIST & WEATHER ---------- */

async function loadTrends() {
  const data = await api("/api/trends");
  state.trends = data.trends || [];
  const sel = $("#trend-select");
  sel.innerHTML = state.trends
    .map((t) => `<option value="${esc(t.key)}">${esc(t.label)}</option>`)
    .join("");
  updateTrendDesc();
}

function updateTrendDesc() {
  const key = $("#trend-select").value;
  const found = state.trends.find((t) => t.key === key);
  $("#trend-desc").textContent = found ? found.description : "";
}

function populateAnchorSelect() {
  const sel = $("#anchor-select");
  const current = sel.value;
  sel.innerHTML =
    `<option value="">Any piece in wardrobe</option>` +
    state.wardrobe
      .map((i) => `<option value="${esc(i.id)}">${esc(i.name)} (${esc(i.primary_color)})</option>`)
      .join("");
  if (current) sel.value = current;
}

async function generateOutfits() {
  const btn = $("#generate-outfits-btn");
  btn.disabled = true;
  btn.textContent = "Styling...";
  try {
    const tempF = inputTempToF($("#wx-temp").value);
    // Strip heavy base64 images before sending wardrobe metadata to stateless compute endpoint
    const lightWardrobe = state.wardrobe.map(({ image_data, ...meta }) => meta);
    const data = await api("/api/recommend", {
      method: "POST",
      body: JSON.stringify({
        wardrobe: lightWardrobe,
        occasion: $("#occ-input").value.trim(),
        temp_f: tempF,
        condition: state.weatherCondition,
        trend: $("#trend-select").value || "balanced",
        anchor_item_id: $("#anchor-select").value || null,
        limit: 3,
        gemini_api_key: state.settings.gemini_api_key || "",
      }),
    });

    const byId = new Map(state.wardrobe.map((i) => [i.id, i]));
    state.recommendations = (data.outfits || []).map((o) => ({
      ...o,
      items: o.items.map((it) => byId.get(it.id) || it),
      swap_options: Object.fromEntries(
        Object.entries(o.swap_options || {}).map(([cat, alts]) => [
          cat,
          alts.map((a) => byId.get(a.id) || a),
        ])
      ),
    }));
    renderStylistResults();
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Style My Outfits";
  }
}

function renderStylistResults() {
  const root = $("#stylist-results");
  const outfits = state.recommendations;

  if (!outfits.length) {
    root.innerHTML = `
      <div class="empty-state">
        <h3>Add a few pieces to start styling</h3>
        <p>Upload at least a top and bottom (or dress) plus shoes, or load starter pieces in Storage &amp; AI.</p>
      </div>
    `;
    return;
  }

  root.innerHTML = outfits
    .map(
      (outfit, oIdx) => `
      <article class="outfit-card" data-outfit-idx="${oIdx}">
        <div class="outfit-card-head">
          <div class="outfit-badges">
            <span class="score-pill">Look #${oIdx + 1} · ${Math.round(outfit.score)}/100 Match</span>
            <span class="harmony-pill">${esc(outfit.harmony_type)}</span>
            <span class="palette-dots">
              ${(outfit.color_palette || [])
                .map((c) => `<span class="palette-dot" title="${esc(c.name)}" style="background:${esc(c.hex)}"></span>`)
                .join("")}
            </span>
          </div>
          <button type="button" class="btn btn-primary btn-sm" data-open-save-outfit="${oIdx}">★ Save This Outfit</button>
        </div>

        <div class="outfit-pieces-grid">
          ${outfit.items
            .map((piece) => {
              const alts = (outfit.swap_options && outfit.swap_options[piece.category]) || [];
              return `
                <div class="outfit-piece">
                  <div class="outfit-piece-img">
                    <img src="${esc(piece.image_data)}" alt="${esc(piece.name)}" />
                  </div>
                  <div class="outfit-piece-info">
                    <span class="outfit-piece-slot">${esc(piece.category)}</span>
                    <span class="outfit-piece-name">${esc(piece.name)}</span>
                    <span class="garment-meta">${esc(piece.primary_color)}</span>
                    ${
                      alts.length
                        ? `<button type="button" class="swap-btn" data-swap-outfit="${oIdx}" data-swap-cat="${esc(piece.category)}">↻ Swap (${alts.length})</button>`
                        : ""
                    }
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>

        <div class="why-box">
          <p><strong>Stylist Take:</strong> ${esc(outfit.stylist_note)}</p>
          <ul class="tips-list">
            ${(outfit.tips_applied || []).map((t) => `<li>${esc(t)}</li>`).join("")}
          </ul>
        </div>
      </article>
    `
    )
    .join("");
}

function openSwapModal(outfitIdx, category) {
  const outfit = state.recommendations[outfitIdx];
  if (!outfit) return;
  const alts = (outfit.swap_options && outfit.swap_options[category]) || [];
  state.pendingSwap = { outfitIdx, category };
  $("#swap-modal-title").textContent = `Swap ${category.toUpperCase()}`;
  $("#swap-options-list").innerHTML = alts
    .map(
      (a) => `
      <button type="button" class="swap-option" data-pick-swap-id="${esc(a.id)}">
        <img src="${esc(a.image_data)}" alt="${esc(a.name)}" />
        <div>
          <strong>${esc(a.name)}</strong>
          <div class="garment-meta">${esc(a.primary_color)}</div>
        </div>
      </button>
    `
    )
    .join("");
  $("#swap-modal").classList.remove("hidden");
}

function applySwap(newItemId) {
  const { outfitIdx, category } = state.pendingSwap || {};
  const outfit = state.recommendations[outfitIdx];
  const fullNewItem = state.wardrobe.find((i) => i.id === newItemId);
  if (!outfit || !fullNewItem) return;

  const oldItem = outfit.items.find((i) => i.category === category);
  outfit.items = outfit.items.map((i) => (i.category === category ? fullNewItem : i));
  outfit.item_ids = outfit.items.map((i) => i.id);

  if (oldItem && outfit.swap_options && outfit.swap_options[category]) {
    outfit.swap_options[category] = [
      oldItem,
      ...outfit.swap_options[category].filter((x) => x.id !== newItemId),
    ];
  }

  closeModal("swap-modal");
  renderStylistResults();
  toast(`Swapped in ${fullNewItem.name}.`);
}

/* ---------- SAVED OUTFITS ---------- */

function renderSavedOutfits() {
  const grid = $("#saved-grid");
  const empty = $("#saved-empty");
  $("#nav-saved-count").textContent = state.outfits.length;

  const byId = new Map(state.wardrobe.map((i) => [i.id, i]));
  const list = state.favOnly ? state.outfits.filter((o) => o.is_favorite) : state.outfits;

  if (!list.length) {
    grid.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");

  grid.innerHTML = list
    .map((o) => {
      const hydratedItems = (o.item_ids || []).map((id) => byId.get(id)).filter(Boolean);
      return `
      <article class="saved-card" data-saved-id="${esc(o.id)}">
        <div class="saved-head">
          <div>
            <h3>${esc(o.name)}</h3>
            <div class="garment-meta">
              ${esc(o.occasion || "Any Occasion")} · ${toDisplayTemp(o.temperature_f)} · Worn ${o.wear_count || 0}×
            </div>
          </div>
          <button type="button" class="fav-star ${o.is_favorite ? "active" : ""}" data-toggle-fav="${esc(o.id)}" title="Toggle Favorite">★</button>
        </div>

        <div class="saved-thumbs">
          ${hydratedItems
            .slice(0, 4)
            .map((it) => `<div class="saved-thumb"><img src="${esc(it.image_data)}" alt="${esc(it.name)}" /></div>`)
            .join("")}
        </div>

        <div class="tag-row">
          ${o.color_harmony ? `<span class="mini-tag">${esc(o.color_harmony)}</span>` : ""}
          ${o.weather_summary ? `<span class="mini-tag">${esc(o.weather_summary)}</span>` : ""}
        </div>

        ${o.styling_notes ? `<p class="muted" style="margin:0;font-size:0.86rem;">${esc(o.styling_notes)}</p>` : ""}

        <div class="saved-actions">
          <button type="button" class="btn btn-secondary btn-sm" data-wear-outfit="${esc(o.id)}">✓ Wore Today</button>
          <button type="button" class="btn btn-danger btn-sm" data-delete-outfit="${esc(o.id)}">Delete</button>
        </div>
      </article>
    `;
    })
    .join("");
}

async function addStarterBundle() {
  const bundle = await api("/api/starter-wardrobe");
  const now = new Date().toISOString();
  const newItems = (bundle.items || []).map((it) => ({ ...it, created_at: now, updated_at: now }));
  state.wardrobe = [...newItems, ...state.wardrobe];
  if (state.outfits.length === 0 && bundle.outfits?.length) {
    state.outfits = [...bundle.outfits];
  }
  await persistAll();
  renderWardrobe();
  renderSavedOutfits();
  updateStorageIndicators();
  return newItems.length;
}

/* ---------- EVENT WIRING ---------- */

function bindEvents() {
  // Launch storage tabs
  $$("[data-storage-tab]").forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.storageTab;
      $$("[data-storage-tab]").forEach((t) => t.classList.toggle("active", t === tab));
      $("#panel-local").classList.toggle("hidden", target !== "local");
      $("#panel-gdrive").classList.toggle("hidden", target !== "gdrive");
    });
  });

  $("#enter-local-btn").addEventListener("click", async () => {
    await enterLocalStorage(true);
    toast("Opened Local Browser Wardrobe.");
  });

  $("#connect-gdrive-btn").addEventListener("click", async () => {
    const errEl = $("#gdrive-error");
    errEl.classList.add("hidden");
    const btn = $("#connect-gdrive-btn");
    btn.disabled = true;
    btn.textContent = "Connecting to Google Drive...";
    try {
      await enterGoogleDriveStorage($("#gdrive-client-id").value);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Sign In & Sync with Google Drive";
    }
  });

  // Navigation
  $$("[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  $$("[data-view-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.viewJump));
  });

  // Wardrobe filters
  let searchTimer = null;
  $("#wardrobe-search").addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(renderWardrobe, 140);
  });
  $("#wardrobe-season").addEventListener("change", (e) => {
    state.seasonFilter = e.target.value;
    renderWardrobe();
  });
  $("#wardrobe-sort").addEventListener("change", (e) => {
    state.sortBy = e.target.value;
    renderWardrobe();
  });
  $("#category-chips").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-cat]");
    if (!chip) return;
    state.catFilter = chip.dataset.cat;
    $$("#category-chips .chip").forEach((c) => c.classList.toggle("active", c === chip));
    renderWardrobe();
  });

  // Open garment modal
  $("#wardrobe-grid").addEventListener("click", (e) => {
    const card = e.target.closest("[data-item-id]");
    if (card) openItemModal(card.dataset.itemId);
  });

  // Close modals
  $$("[data-close-modal]").forEach((el) => {
    el.addEventListener("click", () => closeModal(el.dataset.closeModal));
  });

  // Edit garment save
  $("#edit-item-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = $("#edit-id").value;
    const existing = state.wardrobe.find((i) => i.id === id);
    if (!existing) return;

    const updated = {
      ...existing,
      name: $("#edit-name").value.trim(),
      category: $("#edit-category").value,
      subcategory: $("#edit-subcategory").value.trim(),
      primary_hex: $("#edit-primary-hex").value.toUpperCase(),
      primary_color: $("#edit-primary-color").value.trim(),
      secondary_hex: $("#edit-secondary-color").value.trim() ? $("#edit-secondary-hex").value.toUpperCase() : "",
      secondary_color: $("#edit-secondary-color").value.trim(),
      pattern: $("#edit-pattern").value.trim(),
      fabric: $("#edit-fabric").value.trim(),
      fit: $("#edit-fit").value,
      formality: Number($("#edit-formality").value),
      temp_min_f: Number($("#edit-tmin").value),
      temp_max_f: Number($("#edit-tmax").value),
      seasons: $$("#edit-seasons input:checked").map((c) => c.value),
      weather_tags: $$("#edit-weather-tags input:checked").map((c) => c.value),
      style_tags: $("#edit-style-tags").value.split(",").map((s) => s.trim()).filter(Boolean),
      notes: $("#edit-notes").value.trim(),
      manually_edited: true,
      updated_at: new Date().toISOString(),
    };
    await persistItem(updated);
    closeModal("item-modal");
    renderWardrobe();
    toast("Piece details saved.");
  });

  $("#rescan-item-btn").addEventListener("click", async () => {
    const id = $("#edit-id").value;
    const item = state.wardrobe.find((i) => i.id === id);
    if (!item) return;
    try {
      const isRaster = (item.image_data || "").startsWith("data:image/") && !item.image_data.startsWith("data:image/svg");
      const res = await api("/api/analyze", {
        method: "POST",
        body: JSON.stringify({
          image_data: isRaster ? item.image_data : "",
          filename: item.name,
          hint: $("#edit-name").value,
          dominant_hex: item.primary_hex,
          gemini_api_key: state.settings.gemini_api_key || "",
        }),
      });
      const a = res.analysis;
      $("#edit-name").value = a.name;
      $("#edit-category").value = a.category;
      $("#edit-subcategory").value = a.subcategory || "";
      $("#edit-primary-hex").value = a.primary_hex;
      $("#edit-primary-color").value = a.primary_color;
      $("#edit-pattern").value = a.pattern;
      $("#edit-fabric").value = a.fabric;
      $("#edit-fit").value = a.fit;
      $("#edit-formality").value = String(a.formality);
      $("#edit-tmin").value = a.temp_min_f;
      $("#edit-tmax").value = a.temp_max_f;
      $("#edit-style-tags").value = (a.style_tags || []).join(", ");
      $("#edit-notes").value = a.notes || "";
      toast("AI re-scanned piece. Review and click Save Changes.");
    } catch (err) {
      toast(err.message, true);
    }
  });

  $("#wear-item-btn").addEventListener("click", async () => {
    const id = $("#edit-id").value;
    const item = state.wardrobe.find((i) => i.id === id);
    if (!item) return;
    const updated = { ...item, wear_count: (item.wear_count || 0) + 1, updated_at: new Date().toISOString() };
    await persistItem(updated);
    $("#edit-wear-count").textContent = updated.wear_count;
    renderWardrobe();
    toast("Wear logged!");
  });

  $("#delete-item-btn").addEventListener("click", async () => {
    const id = $("#edit-id").value;
    if (!confirm("Remove this piece from your wardrobe?")) return;
    await removeItem(id);
    closeModal("item-modal");
    renderWardrobe();
    updateStorageIndicators();
    toast("Piece removed.");
  });

  // Upload & Dropzone
  const dropZone = $("#drop-zone");
  const photoInput = $("#photo-input");
  $("#pick-photos-btn").addEventListener("click", () => photoInput.click());
  photoInput.addEventListener("change", (e) => {
    handleSelectedFiles(e.target.files);
    e.target.value = "";
  });
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    handleSelectedFiles(e.dataTransfer.files);
  });

  $("#scan-queue").addEventListener("click", async (e) => {
    const rmBtn = e.target.closest("[data-q-remove]");
    if (rmBtn) {
      state.scanQueue.splice(Number(rmBtn.dataset.qRemove), 1);
      renderScanQueue();
      return;
    }
    const saveBtn = e.target.closest("[data-q-save]");
    if (saveBtn) {
      await saveQueueItem(Number(saveBtn.dataset.qSave));
    }
  });

  $("#save-all-queue-btn").addEventListener("click", async () => {
    while (state.scanQueue.length > 0) {
      await saveQueueItem(0);
    }
    switchView("wardrobe");
  });

  // Stylist controls
  $("#occasion-pills").addEventListener("click", (e) => {
    const pill = e.target.closest("[data-occ]");
    if (!pill) return;
    $("#occ-input").value = pill.dataset.occ;
    $$("#occasion-pills .pill").forEach((p) => p.classList.toggle("active", p === pill));
  });

  $("#weather-pills").addEventListener("click", (e) => {
    const pill = e.target.closest("[data-wx]");
    if (!pill) return;
    state.weatherCondition = pill.dataset.wx;
    $$("#weather-pills .pill").forEach((p) => p.classList.toggle("active", p === pill));
  });

  $("#fetch-wx-btn").addEventListener("click", async () => {
    const city = $("#wx-city").value.trim();
    if (!city) return toast("Enter a city name first.", true);
    try {
      const wx = await api(`/api/weather?city=${encodeURIComponent(city)}`);
      $("#wx-city").value = wx.city;
      $("#wx-temp").value = fToInputTemp(wx.temp_f);
      state.weatherCondition = wx.condition;
      $$("#weather-pills .pill").forEach((p) =>
        p.classList.toggle("active", p.dataset.wx === wx.condition)
      );
      toast(`Weather updated: ${wx.summary}`);
    } catch (err) {
      toast(err.message, true);
    }
  });

  $("#trend-select").addEventListener("change", updateTrendDesc);
  $("#generate-outfits-btn").addEventListener("click", generateOutfits);

  $("#stylist-results").addEventListener("click", (e) => {
    const swapBtn = e.target.closest("[data-swap-outfit]");
    if (swapBtn) {
      openSwapModal(Number(swapBtn.dataset.swapOutfit), swapBtn.dataset.swapCat);
      return;
    }
    const saveBtn = e.target.closest("[data-open-save-outfit]");
    if (saveBtn) {
      const idx = Number(saveBtn.dataset.openSaveOutfit);
      const outfit = state.recommendations[idx];
      if (!outfit) return;
      state.pendingSaveOutfitIndex = idx;
      const occ = $("#occ-input").value.trim() || "Everyday Look";
      $("#save-outfit-name").value = `${occ} — ${outfit.harmony_type}`;
      $("#save-outfit-occasion").value = occ;
      $("#save-outfit-notes").value = outfit.stylist_note || "";
      $("#save-outfit-modal").classList.remove("hidden");
    }
  });

  $("#swap-options-list").addEventListener("click", (e) => {
    const opt = e.target.closest("[data-pick-swap-id]");
    if (opt) applySwap(opt.dataset.pickSwapId);
  });

  $("#save-outfit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const outfit = state.recommendations[state.pendingSaveOutfitIndex];
    if (!outfit) return;
    const tempF = inputTempToF($("#wx-temp").value);
    const saved = {
      id: uid(),
      name: $("#save-outfit-name").value.trim(),
      occasion: $("#save-outfit-occasion").value.trim(),
      weather_summary: `${toDisplayTemp(tempF)} · ${state.weatherCondition}`,
      temperature_f: tempF,
      trend_tag: $("#trend-select").value,
      item_ids: outfit.item_ids,
      styling_notes: $("#save-outfit-notes").value.trim(),
      color_harmony: outfit.harmony_type,
      tips_applied: outfit.tips_applied,
      is_favorite: $("#save-outfit-fav").checked,
      wear_count: 0,
      created_at: new Date().toISOString(),
    };
    await persistOutfit(saved);
    closeModal("save-outfit-modal");
    renderSavedOutfits();
    updateStorageIndicators();
    toast("Outfit saved to Saved Looks!");
  });

  // Saved Looks
  $("#fav-filter-btn").addEventListener("click", (e) => {
    state.favOnly = !state.favOnly;
    e.currentTarget.classList.toggle("btn-primary", state.favOnly);
    e.currentTarget.classList.toggle("btn-secondary", !state.favOnly);
    renderSavedOutfits();
  });

  $("#saved-grid").addEventListener("click", async (e) => {
    const favBtn = e.target.closest("[data-toggle-fav]");
    if (favBtn) {
      const o = state.outfits.find((x) => x.id === favBtn.dataset.toggleFav);
      if (!o) return;
      await persistOutfit({ ...o, is_favorite: !o.is_favorite });
      renderSavedOutfits();
      return;
    }
    const wearBtn = e.target.closest("[data-wear-outfit]");
    if (wearBtn) {
      const o = state.outfits.find((x) => x.id === wearBtn.dataset.wearOutfit);
      if (!o) return;
      const updatedOutfit = { ...o, wear_count: (o.wear_count || 0) + 1 };
      for (const iid of o.item_ids || []) {
        const it = state.wardrobe.find((x) => x.id === iid);
        if (it) {
          it.wear_count = (it.wear_count || 0) + 1;
        }
      }
      const idx = state.outfits.findIndex((x) => x.id === o.id);
      if (idx >= 0) state.outfits[idx] = updatedOutfit;
      await persistAll();
      renderSavedOutfits();
      renderWardrobe();
      toast("Outfit wear logged!");
      return;
    }
    const delBtn = e.target.closest("[data-delete-outfit]");
    if (delBtn) {
      if (!confirm("Delete this saved outfit?")) return;
      await removeOutfit(delBtn.dataset.deleteOutfit);
      renderSavedOutfits();
      updateStorageIndicators();
      toast("Saved outfit deleted.");
    }
  });

  // Preferences & Storage Management
  $("#settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    state.settings.name = $("#set-name").value.trim() || "My Wardrobe";
    state.settings.preferred_unit = $("#set-unit").value;
    state.settings.default_city = $("#set-city").value.trim();
    const keyVal = $("#set-gemini-key").value.trim();
    if (keyVal) state.settings.gemini_api_key = keyVal;

    await persistAll();
    syncUserUI();
    renderWardrobe();
    renderSavedOutfits();
    toast("Preferences saved to your storage.");
  });

  $("#migrate-to-gdrive-btn").addEventListener("click", async () => {
    const clientId = $("#settings-gdrive-client-id").value.trim();
    if (!clientId) {
      toast("Enter a Google OAuth Client ID first.", true);
      return;
    }
    localStorage.setItem("atelier_google_client_id", clientId);
    const localItems = [...state.wardrobe];
    const localOutfits = [...state.outfits];
    const localSettings = { ...state.settings };

    try {
      const drive = new GoogleDriveStore(clientId);
      const profile = await drive.connect("consent");
      const remote = await drive.loadAll();

      // Merge local items with any existing Drive items by ID
      const itemMap = new Map((remote.items || []).map((i) => [i.id, i]));
      localItems.forEach((i) => itemMap.set(i.id, i));
      const outfitMap = new Map((remote.outfits || []).map((o) => [o.id, o]));
      localOutfits.forEach((o) => outfitMap.set(o.id, o));

      state.storageMode = "gdrive";
      state.gdrive = drive;
      localStorage.setItem("atelier_last_storage_mode", "gdrive");
      state.wardrobe = Array.from(itemMap.values());
      state.outfits = Array.from(outfitMap.values());
      state.settings = {
        ...localSettings,
        email: profile.email || localSettings.email,
      };
      await persistAll();
      syncUserUI();
      renderWardrobe();
      renderSavedOutfits();
      toast(`Synced ${state.wardrobe.length} pieces to Google Drive!`);
    } catch (err) {
      toast(err.message, true);
    }
  });

  $("#force-gdrive-sync-btn").addEventListener("click", async () => {
    try {
      await persistAll();
      toast("Synced with Google Drive.");
    } catch (err) {
      toast(err.message, true);
    }
  });

  $("#copy-gdrive-to-local-btn").addEventListener("click", async () => {
    await LocalBrowserStore.replaceAll({
      items: state.wardrobe,
      outfits: state.outfits,
      settings: state.settings,
    });
    toast("Saved backup copy to this browser's IndexedDB.");
  });

  async function seedStarter() {
    const count = await addStarterBundle();
    toast(`Added ${count} starter pieces to your storage.`);
  }
  $("#empty-seed-btn").addEventListener("click", seedStarter);
  $("#account-seed-btn").addEventListener("click", seedStarter);

  $("#export-btn").addEventListener("click", () => {
    const payload = {
      exported_at: new Date().toISOString(),
      storage_mode: state.storageMode,
      settings: { ...state.settings, gemini_api_key: "" },
      items: state.wardrobe,
      outfits: state.outfits,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "atelier-wardrobe-backup.json";
    a.click();
    URL.revokeObjectURL(url);
  });

  $("#import-input").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const incomingItems = Array.isArray(parsed.items) ? parsed.items : [];
      const incomingOutfits = Array.isArray(parsed.outfits) ? parsed.outfits : [];
      const itemMap = new Map(state.wardrobe.map((i) => [i.id, i]));
      incomingItems.forEach((i) => itemMap.set(i.id || uid(), { ...i, id: i.id || uid() }));
      const outfitMap = new Map(state.outfits.map((o) => [o.id, o]));
      incomingOutfits.forEach((o) => outfitMap.set(o.id || uid(), { ...o, id: o.id || uid() }));
      state.wardrobe = Array.from(itemMap.values());
      state.outfits = Array.from(outfitMap.values());
      await persistAll();
      renderWardrobe();
      renderSavedOutfits();
      updateStorageIndicators();
      toast(`Imported ${incomingItems.length} pieces.`);
    } catch (err) {
      toast(`Import failed: ${err.message}`, true);
    } finally {
      e.target.value = "";
    }
  });

  $("#switch-storage-btn").addEventListener("click", () => {
    if (state.gdrive) {
      state.gdrive.disconnect();
      state.gdrive = null;
    }
    localStorage.removeItem("atelier_last_storage_mode");
    state.wardrobe = [];
    state.outfits = [];
    showLaunchScreen();
  });

  $("#wipe-local-btn").addEventListener("click", async () => {
    if (!confirm("Erase all wardrobe items, photos, and outfits stored in this browser's IndexedDB?")) return;
    await LocalBrowserStore.clearAll();
    if (state.storageMode === "local") {
      state.wardrobe = [];
      state.outfits = [];
      renderWardrobe();
      renderSavedOutfits();
      updateStorageIndicators();
    }
    toast("Local browser wardrobe data wiped.");
  });
}

bindEvents();
bootstrap();
