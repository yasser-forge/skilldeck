import { TRANSLATIONS } from "/static/i18n.js";
import { renderMarkdown } from "/static/markdown.js";

const state = {
  lang: "ar",
  theme: "dark",
  summary: null,
  items: [],
  total: 0,
  offset: 0,
  limit: 90,
  selected: new Map(), // key: "source_id::folder" -> {source_id, folder}
  searchTimer: null,
  importZipBase64: "",
  lastAudit: null,
  duplicateGroups: [],
};

const $ = (id) => document.getElementById(id);

function t(key) {
  const dict = TRANSLATIONS[state.lang] || TRANSLATIONS.ar;
  return dict[key] ?? key;
}

function catLabel(catId) {
  const dict = TRANSLATIONS[state.lang]?.categories || {};
  return dict[catId] || catId;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.remove("show"), 3000);
}

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let errText = res.statusText;
    try {
      const data = await res.json();
      errText = data.detail || errText;
    } catch {}
    throw new Error(errText);
  }
  return res.json();
}

function applyLanguageAndTheme() {
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";
  document.documentElement.dataset.theme = state.theme;

  $("btnLang").textContent = state.lang === "ar" ? "EN" : "عربي";
  $("btnTheme").textContent = state.theme === "dark" ? "☀️" : "🌙";
  $("searchInput").placeholder = t("searchPlaceholder");
  $("profileNameInput").placeholder = t("profileNamePlaceholder");
  $("profileDescInput").placeholder = t("profileDescPlaceholder");
  $("sourceLabelInput").placeholder = t("sourceLabelPlaceholder");

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) el.textContent = t(key);
  });

  if (state.summary) {
    renderSummary();
    populateFilterDropdowns();
  }
  renderSkills();
}

function renderSummary() {
  const s = state.summary;
  if (!s) return;

  $("activeTokens").textContent = s.active_tokens.toLocaleString();
  $("budgetLimit").textContent = s.budget.toLocaleString();
  $("budgetPercent").textContent = `${s.budget_percent}%`;
  $("statActive").textContent = s.active_count.toLocaleString();
  $("statArchived").textContent = s.archived_count.toLocaleString();
  $("statDuplicates").textContent = s.duplicate_count.toLocaleString();
  $("statTotal").textContent = s.total_count.toLocaleString();

  $("btnResolveDuplicates").style.display = s.duplicate_count > 0 ? "inline-flex" : "none";
  $("sourcesQuickInfo").textContent = `${s.sources.length} ${t("sourcesBtn")}`;

  const bar = $("budgetBar");
  const pill = $("budgetPercent");
  const msg = $("budgetStatusMsg");

  const level = s.budget_percent > 100 ? "danger" : s.budget_percent >= 75 ? "warn" : "ok";
  bar.className = `progress-fill ${level}`;
  pill.className = `budget-pill ${level}`;
  bar.style.width = `${Math.min(100, s.budget_percent)}%`;

  msg.textContent = level === "danger" ? t("budgetDanger") : level === "warn" ? t("budgetWarn") : t("budgetOk");
  msg.style.color = level === "danger" ? "var(--danger)" : level === "warn" ? "var(--warn)" : "var(--ok)";
}

function populateFilterDropdowns() {
  const s = state.summary;
  if (!s) return;

  const currentCat = $("categoryFilter").value || "all";
  const catOptions = [`<option value="all">${escapeHtml(t("allCategories"))}</option>`];
  Object.entries(s.categories)
    .sort((a, b) => b[1] - a[1])
    .forEach(([cat, count]) => {
      catOptions.push(`<option value="${escapeHtml(cat)}">${escapeHtml(catLabel(cat))} (${count})</option>`);
    });
  $("categoryFilter").innerHTML = catOptions.join("");
  $("categoryFilter").value = currentCat;

  const currentSrc = $("sourceFilter").value || "all";
  const srcOptions = [`<option value="all">${escapeHtml(t("allSources"))}</option>`];
  const writableSrcOptions = [];
  s.sources.forEach((src) => {
    srcOptions.push(`<option value="${escapeHtml(src.id)}">${escapeHtml(src.label)}</option>`);
    if (!src.readonly) {
      writableSrcOptions.push(`<option value="${escapeHtml(src.id)}">${escapeHtml(src.label)}</option>`);
    }
  });
  $("sourceFilter").innerHTML = srcOptions.join("");
  $("sourceFilter").value = currentSrc;
  $("newSkillSource").innerHTML = writableSrcOptions.join("");
  $("importSource").innerHTML = writableSrcOptions.join("");
}

function updateBulkBar() {
  const count = state.selected.size;
  $("bulkCount").textContent = count;
  $("bulkBar").classList.toggle("visible", count > 0);
}

function renderSkills() {
  const grid = $("skillsGrid");
  if (!state.items.length) {
    grid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:40px; color:var(--text-muted);">${escapeHtml(t("noResults"))}</div>`;
  } else {
    grid.innerHTML = state.items
      .map((item) => {
        const key = `${item.source_id}::${item.folder}`;
        const checked = state.selected.has(key) ? "checked" : "";
        const isActive = item.status === "active";
        const toggleBtn = isActive
          ? `<button class="btn btn-sm btn-warn" data-action="toggle" data-source="${escapeHtml(item.source_id)}" data-folder="${escapeHtml(item.folder)}" data-target="archived">${escapeHtml(t("archive"))}</button>`
          : `<button class="btn btn-sm btn-ok" data-action="toggle" data-source="${escapeHtml(item.source_id)}" data-folder="${escapeHtml(item.folder)}" data-target="active">${escapeHtml(t("enable"))}</button>`;

        return `
          <article class="skill-card ${isActive ? "active-card" : "archived-card"}">
            <div class="skill-card-head">
              <div class="skill-title-wrap">
                <input type="checkbox" class="skill-check" data-key="${escapeHtml(key)}" data-source="${escapeHtml(item.source_id)}" data-folder="${escapeHtml(item.folder)}" ${checked} />
                <div class="skill-name" data-action="inspect" data-source="${escapeHtml(item.source_id)}" data-status="${escapeHtml(item.status)}" data-folder="${escapeHtml(item.folder)}">${escapeHtml(item.name)}</div>
              </div>
              <span class="token-chip">${item.tokens} ${escapeHtml(t("tokens"))}</span>
            </div>
            <div class="skill-desc">${escapeHtml(item.description || "—")}</div>
            <div class="skill-meta">
              <span class="tag ${isActive ? "tag-active" : ""}">${escapeHtml(isActive ? t("statusActive") : t("statusArchived"))}</span>
              <span class="tag">${escapeHtml(catLabel(item.category))}</span>
              <span class="tag">${escapeHtml(item.source_id)}</span>
              ${item.is_duplicate ? `<span class="tag tag-dup">${escapeHtml(t("duplicates"))}</span>` : ""}
            </div>
            <div class="skill-actions">
              <button class="btn btn-sm" data-action="inspect" data-source="${escapeHtml(item.source_id)}" data-status="${escapeHtml(item.status)}" data-folder="${escapeHtml(item.folder)}">${escapeHtml(t("inspect"))}</button>
              ${toggleBtn}
            </div>
          </article>
        `;
      })
      .join("");
  }

  $("pagerInfo").textContent = t("showingOf")
    .replace("{shown}", state.items.length.toLocaleString())
    .replace("{total}", state.total.toLocaleString());

  $("btnLoadMore").style.display = state.items.length < state.total ? "inline-flex" : "none";
}

async function loadSummary(refresh = false) {
  state.summary = await api(`/api/summary?refresh=${refresh}`);
  state.lang = state.summary.settings.language || "ar";
  state.theme = state.summary.settings.theme || "dark";
  applyLanguageAndTheme();
}

async function loadSkills(append = false, refresh = false) {
  if (!append) state.offset = 0;
  const params = new URLSearchParams({
    q: $("searchInput").value.trim(),
    status: $("statusFilter").value,
    category: $("categoryFilter").value || "all",
    source_id: $("sourceFilter").value || "all",
    sort: $("sortSelect").value,
    limit: String(state.limit),
    offset: String(state.offset),
    refresh: String(refresh),
  });
  const data = await api(`/api/skills?${params.toString()}`);
  state.total = data.total;
  state.items = append ? state.items.concat(data.items) : data.items;
  renderSkills();
}

async function refreshAll(forceScan = false) {
  state.selected.clear();
  updateBulkBar();
  await loadSummary(forceScan);
  await loadSkills(false, false);
}

async function openInspector(source_id, status, folder) {
  const detail = await api(
    `/api/skills/detail?source_id=${encodeURIComponent(source_id)}&status=${encodeURIComponent(status)}&folder=${encodeURIComponent(folder)}`
  );
  $("inspName").textContent = detail.name;
  $("inspMeta").textContent = `${detail.source_label} • ${detail.tokens} ${t("tokens")} • ${detail.modified_at}`;

  const isActive = detail.status === "active";
  const examplesHtml = (detail.examples || [])
    .map(
      (ex) => `
      <div class="example-box">
        <code>${escapeHtml(ex)}</code>
        <button class="btn btn-sm" data-copy="${escapeHtml(ex)}">${escapeHtml(t("copyPrompt"))}</button>
      </div>`
    )
    .join("");

  const filesHtml = (detail.files || []).length
    ? `<div style="display:flex; gap:6px; flex-wrap:wrap;">${detail.files.map((f) => `<span class="tag">${escapeHtml(f)}</span>`).join("")}</div>`
    : "";

  const dupHtml = detail.is_duplicate
    ? `<div style="padding:10px; border-radius:8px; background:rgba(239,68,68,0.14); color:var(--danger); font-size:12.5px;">${escapeHtml(t("duplicateWarn"))} ${escapeHtml(detail.duplicate_sources.join(", "))}</div>`
    : "";

  const renderedMd = renderMarkdown(detail.content || "");

  $("inspBody").innerHTML = `
    ${dupHtml}
    <div style="display:flex; gap:8px; flex-wrap:wrap;">
      <button class="btn btn-sm ${isActive ? "btn-warn" : "btn-ok"}" id="inspToggleBtn">
        ${escapeHtml(isActive ? t("archive") : t("enable"))}
      </button>
      <button class="btn btn-sm" id="inspOpenFolderBtn">${escapeHtml(t("openFolder"))}</button>
    </div>
    <p style="font-size:13.5px; color:var(--text-muted);">${escapeHtml(detail.description || "—")}</p>
    <div>
      <h3 style="font-size:14px; margin-bottom:8px;">${escapeHtml(t("usageExamples"))}</h3>
      <div style="display:flex; flex-direction:column; gap:8px;">${examplesHtml}</div>
    </div>
    ${filesHtml ? `<div><h3 style="font-size:14px; margin-bottom:6px;">${escapeHtml(t("extraFiles"))}</h3>${filesHtml}</div>` : ""}
    <div>
      <div class="md-header-row">
        <h3 style="font-size:14px;">${escapeHtml(t("skillMdPreview"))}</h3>
        <div class="md-toggle-group">
          <button class="md-toggle-btn active" id="btnMdRendered">${escapeHtml(t("mdRendered"))}</button>
          <button class="md-toggle-btn" id="btnMdRaw">${escapeHtml(t("mdRaw"))}</button>
        </div>
      </div>
      <div class="md-rendered" id="mdRenderedBox">${renderedMd}</div>
      <pre class="md-preview" id="mdRawBox" style="display:none;">${escapeHtml(detail.content || "(Empty SKILL.md)")}</pre>
    </div>
  `;

  $("btnMdRendered").onclick = () => {
    $("btnMdRendered").classList.add("active");
    $("btnMdRaw").classList.remove("active");
    $("mdRenderedBox").style.display = "block";
    $("mdRawBox").style.display = "none";
  };
  $("btnMdRaw").onclick = () => {
    $("btnMdRaw").classList.add("active");
    $("btnMdRendered").classList.remove("active");
    $("mdRenderedBox").style.display = "none";
    $("mdRawBox").style.display = "block";
  };

  $("inspToggleBtn").onclick = async () => {
    await api("/api/skills/toggle", {
      method: "POST",
      body: JSON.stringify({
        source_id: detail.source_id,
        folder: detail.folder,
        target_status: isActive ? "archived" : "active",
      }),
    });
    showToast(isActive ? t("toastArchived") : t("toastEnabled"));
    closeOverlays();
    await refreshAll(false);
  };

  $("inspOpenFolderBtn").onclick = async () => {
    await api("/api/open-folder", {
      method: "POST",
      body: JSON.stringify({ path: detail.path }),
    });
  };

  $("inspBody").querySelectorAll("[data-copy]").forEach((btn) => {
    btn.onclick = async () => {
      await navigator.clipboard.writeText(btn.getAttribute("data-copy"));
      showToast(t("copied"));
    };
  });

  $("overlay").classList.add("open");
  $("inspectorDrawer").classList.add("open");
}

function closeOverlays() {
  $("overlay").classList.remove("open");
  $("inspectorDrawer").classList.remove("open");
  ["createModal", "importModal", "sourcesModal", "duplicatesModal", "profilesModal"].forEach((id) => {
    $(id).classList.remove("open");
  });
}

/* ---------- Import Skill Modal ---------- */

function openImportModal() {
  state.importZipBase64 = "";
  state.lastAudit = null;
  $("importLocation").value = "";
  $("importZipFile").value = "";
  $("importOverwrite").checked = false;
  $("importAuditResult").innerHTML = "";
  $("btnConfirmImport").disabled = true;
  updateImportTypeUI();
  $("overlay").classList.add("open");
  $("importModal").classList.add("open");
}

function updateImportTypeUI() {
  const mode = $("importType").value;
  $("importZipFileGroup").style.display = mode === "zip" ? "flex" : "none";
  if (mode === "folder") {
    $("importLocation").placeholder = "C:\\path\\to\\my-skill";
  } else if (mode === "zip") {
    $("importLocation").placeholder = "C:\\path\\to\\skill.zip (or choose file below)";
  } else {
    $("importLocation").placeholder = "https://github.com/owner/repo or .../tree/main/skills/my-skill";
  }
}

function renderAuditResult(audit) {
  const bannerKey =
    audit.risk_level === "high" ? "auditHigh" : audit.risk_level === "warning" ? "auditWarning" : "auditSafe";

  const findingsHtml = (audit.findings || [])
    .map(
      (f) => `
      <div class="audit-finding ${escapeHtml(f.severity)}">
        <div><strong>[${escapeHtml(f.severity.toUpperCase())}]</strong> ${escapeHtml(f.rule)} — <code>${escapeHtml(f.file)}</code></div>
        ${f.snippet ? `<div style="margin-top:3px; color:var(--text-muted); font-family:Consolas,monospace; direction:ltr;">${escapeHtml(f.snippet)}</div>` : ""}
      </div>`
    )
    .join("");

  const existsWarn = audit.already_exists
    ? `<div class="audit-finding">${escapeHtml(t("auditAlreadyExists"))}</div>`
    : "";

  const filesTags = (audit.files || [])
    .slice(0, 12)
    .map((f) => `<span class="tag">${escapeHtml(f)}</span>`)
    .join("");

  $("importAuditResult").innerHTML = `
    <div class="audit-box">
      <div class="audit-banner ${escapeHtml(audit.risk_level)}">${escapeHtml(t(bannerKey))}</div>
      <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <strong>${escapeHtml(audit.name)} <span style="color:var(--text-muted); font-weight:400;">(${escapeHtml(audit.folder_slug)})</span></strong>
        <span class="token-chip">${audit.tokens} ${escapeHtml(t("tokens"))}</span>
      </div>
      <div style="color:var(--text-muted);">${escapeHtml(audit.description || "—")}</div>
      <div style="display:flex; gap:6px; flex-wrap:wrap;">${filesTags}</div>
      ${existsWarn}
      ${findingsHtml}
    </div>
  `;
}

async function runImportRequest(dryRun) {
  const payload = {
    source_id: $("importSource").value,
    import_type: $("importType").value,
    location: $("importLocation").value.trim(),
    zip_base64: state.importZipBase64,
    activate: $("importActivate").checked,
    dry_run: dryRun,
    overwrite: $("importOverwrite").checked,
  };
  return api("/api/skills/import", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/* ---------- Custom Sources Modal ---------- */

function openSourcesModal() {
  $("sourceLabelInput").value = "";
  $("sourceActiveDirInput").value = "";
  $("sourceArchiveDirInput").value = "";
  renderSourcesList();
  $("overlay").classList.add("open");
  $("sourcesModal").classList.add("open");
}

function renderSourcesList() {
  const sources = state.summary?.sources || [];
  $("sourcesList").innerHTML = sources
    .map(
      (src) => `
      <div class="profile-item">
        <div style="min-width:0;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <strong style="font-size:13.5px;">${escapeHtml(src.label)}</strong>
            <span class="tag ${src.is_custom ? "tag-active" : ""}">${escapeHtml(src.is_custom ? t("sourceCustomBadge") : t("sourceDefaultBadge"))}</span>
            <span class="tag">${src.skill_count ?? 0}</span>
          </div>
          <div style="font-size:11.5px; color:var(--text-muted); direction:ltr; text-align:start; word-break:break-all; margin-top:3px;">
            ${escapeHtml(src.active_dir)}
          </div>
        </div>
        ${
          src.is_custom
            ? `<button class="btn btn-sm btn-danger" data-remove-source="${escapeHtml(src.id)}">${escapeHtml(t("removeSourceBtn"))}</button>`
            : ""
        }
      </div>`
    )
    .join("");

  $("sourcesList").querySelectorAll("[data-remove-source]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        const id = btn.getAttribute("data-remove-source");
        await api(`/api/sources/${encodeURIComponent(id)}`, { method: "DELETE" });
        showToast(t("toastSourceRemoved"));
        await refreshAll(false);
        renderSourcesList();
      } catch (err) {
        showToast(err.message);
      }
    };
  });
}

/* ---------- Duplicate Resolver Modal ---------- */

async function openDuplicatesModal() {
  $("overlay").classList.add("open");
  $("duplicatesModal").classList.add("open");
  const data = await api("/api/duplicates");
  state.duplicateGroups = data.groups || [];

  if (!state.duplicateGroups.length) {
    $("duplicatesSummaryBanner").innerHTML = "";
    $("duplicatesList").innerHTML = `<div style="text-align:center; padding:22px; color:var(--ok); font-weight:600;">${escapeHtml(t("noDuplicatesFound"))}</div>`;
    $("btnAutoResolveDups").disabled = true;
    $("btnApplyDupResolutions").disabled = true;
    return;
  }

  $("btnAutoResolveDups").disabled = false;
  $("btnApplyDupResolutions").disabled = false;
  $("duplicatesSummaryBanner").innerHTML = `
    <div class="audit-banner warning">
      ${state.duplicateGroups.length} ${escapeHtml(t("duplicates"))} • ${escapeHtml(t("savableTokensLabel"))}: ~${data.savable_tokens.toLocaleString()} ${escapeHtml(t("tokens"))}
    </div>
  `;

  $("duplicatesList").innerHTML = state.duplicateGroups
    .map(
      (g, idx) => `
      <div class="dup-group">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <strong>${escapeHtml(g.name)}</strong>
          <span class="token-chip">-${g.savable_tokens} ${escapeHtml(t("tokens"))}</span>
        </div>
        ${g.instances
          .map(
            (inst, iIdx) => `
            <label class="dup-option">
              <div style="display:flex; align-items:center; gap:8px; min-width:0;">
                <input type="radio" name="dup_group_${idx}" value="${escapeHtml(inst.source_id)}::${escapeHtml(inst.folder)}" ${iIdx === 0 ? "checked" : ""} />
                <div>
                  <div style="font-weight:600;">${escapeHtml(inst.source_label)}</div>
                  <div style="font-size:11.5px; color:var(--text-muted); direction:ltr;">${escapeHtml(inst.path)}</div>
                </div>
              </div>
              <span class="tag">${inst.tokens} ${escapeHtml(t("tokens"))}</span>
            </label>`
          )
          .join("")}
      </div>`
    )
    .join("");
}

/* ---------- Profiles Modal ---------- */

async function openProfilesModal() {
  $("overlay").classList.add("open");
  $("profilesModal").classList.add("open");
  await renderProfiles();
}

function renderProfileCard(p) {
  const displayName = state.lang === "ar" && p.name_ar ? p.name_ar : p.name;
  const displayDesc = state.lang === "ar" && p.description_ar ? p.description_ar : p.description || "";
  return `
    <div class="profile-item">
      <div>
        <div style="display:flex; align-items:center; gap:6px;">
          <span style="font-weight:700; font-size:14px;">${escapeHtml(displayName)}</span>
          ${p.builtin ? `<span class="tag tag-active">${escapeHtml(t("builtinBadge"))}</span>` : ""}
        </div>
        <div style="font-size:12px; color:var(--text-muted);">
          ${escapeHtml(displayDesc)} • ${p.skill_count} ${escapeHtml(t("activeSkills"))} • ~${p.estimated_tokens.toLocaleString()} ${escapeHtml(t("tokens"))}
        </div>
      </div>
      <div style="display:flex; gap:6px;">
        <button class="btn btn-sm btn-primary" data-apply-profile="${escapeHtml(p.id)}">${escapeHtml(t("applyProfile"))}</button>
        ${!p.builtin ? `<button class="btn btn-sm btn-danger" data-del-profile="${escapeHtml(p.id)}">${escapeHtml(t("deleteProfile"))}</button>` : ""}
      </div>
    </div>`;
}

async function renderProfiles() {
  const list = await api("/api/profiles");
  const userProfiles = list.filter((p) => !p.builtin);
  const starterProfiles = list.filter((p) => p.builtin);

  const userHtml = userProfiles.length
    ? userProfiles.map(renderProfileCard).join("")
    : `<div style="text-align:center; padding:12px; color:var(--text-muted); font-size:12.5px;">${escapeHtml(t("noProfiles"))}</div>`;

  const starterHtml = starterProfiles.map(renderProfileCard).join("");

  const container = $("profilesList");
  container.innerHTML = `
    <div class="profile-section-title">${escapeHtml(t("userProfilesHeading"))}</div>
    ${userHtml}
    <div class="profile-section-title">${escapeHtml(t("starterProfilesHeading"))}</div>
    ${starterHtml}
  `;

  container.querySelectorAll("[data-apply-profile]").forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.getAttribute("data-apply-profile");
      await api(`/api/profiles/${encodeURIComponent(id)}/apply`, { method: "POST" });
      showToast(t("toastProfileApplied"));
      closeOverlays();
      await refreshAll(false);
    };
  });

  container.querySelectorAll("[data-del-profile]").forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.getAttribute("data-del-profile");
      await api(`/api/profiles/${encodeURIComponent(id)}`, { method: "DELETE" });
      await renderProfiles();
    };
  });
}

/* ---------- Events ---------- */

function bindEvents() {
  $("overlay").onclick = closeOverlays;
  $("btnCloseDrawer").onclick = closeOverlays;
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.onclick = closeOverlays;
  });

  $("searchInput").oninput = () => {
    clearTimeout(state.searchTimer);
    state.searchTimer = setTimeout(() => loadSkills(false, false), 180);
  };

  ["statusFilter", "categoryFilter", "sourceFilter", "sortSelect"].forEach((id) => {
    $(id).onchange = () => loadSkills(false, false);
  });

  $("btnLoadMore").onclick = () => {
    state.offset += state.limit;
    loadSkills(true, false);
  };

  $("btnRefresh").onclick = () => refreshAll(true);

  $("btnLang").onclick = async () => {
    state.lang = state.lang === "ar" ? "en" : "ar";
    await api("/api/settings", { method: "POST", body: JSON.stringify({ language: state.lang }) });
    applyLanguageAndTheme();
  };

  $("btnTheme").onclick = async () => {
    state.theme = state.theme === "dark" ? "light" : "dark";
    await api("/api/settings", { method: "POST", body: JSON.stringify({ theme: state.theme }) });
    applyLanguageAndTheme();
  };

  $("btnBudget").onclick = async () => {
    const val = prompt(t("budgetPrompt"), String(state.summary?.budget || 20000));
    if (!val) return;
    const num = parseInt(val, 10);
    if (Number.isNaN(num) || num < 1000) return;
    await api("/api/settings", { method: "POST", body: JSON.stringify({ token_budget: num }) });
    await loadSummary(false);
  };

  $("btnNewSkill").onclick = () => {
    $("createForm").reset();
    $("overlay").classList.add("open");
    $("createModal").classList.add("open");
  };

  $("btnSubmitCreate").onclick = async () => {
    const name = $("newSkillName").value.trim();
    const description = $("newSkillDesc").value.trim();
    if (!name || !description) return;
    try {
      await api("/api/skills/create", {
        method: "POST",
        body: JSON.stringify({
          source_id: $("newSkillSource").value,
          name,
          description,
          instructions: $("newSkillBody").value,
          activate: $("newSkillActivate").checked,
        }),
      });
      showToast(t("toastCreated"));
      closeOverlays();
      await refreshAll(false);
    } catch (err) {
      showToast(err.message);
    }
  };

  // Import Skill
  $("btnImportSkill").onclick = openImportModal;
  $("importType").onchange = () => {
    state.importZipBase64 = "";
    $("importZipFile").value = "";
    $("importAuditResult").innerHTML = "";
    $("btnConfirmImport").disabled = true;
    updateImportTypeUI();
  };
  $("importZipFile").onchange = (e) => {
    const file = e.target.files?.[0];
    if (!file) {
      state.importZipBase64 = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      const idx = result.indexOf(",");
      state.importZipBase64 = idx >= 0 ? result.slice(idx + 1) : result;
    };
    reader.readAsDataURL(file);
  };
  $("btnRunAudit").onclick = async () => {
    try {
      const audit = await runImportRequest(true);
      state.lastAudit = audit;
      renderAuditResult(audit);
      $("btnConfirmImport").disabled = !audit.valid;
    } catch (err) {
      $("btnConfirmImport").disabled = true;
      showToast(err.message);
    }
  };
  $("btnConfirmImport").onclick = async () => {
    try {
      await runImportRequest(false);
      showToast(t("toastImported"));
      closeOverlays();
      await refreshAll(false);
    } catch (err) {
      showToast(err.message);
    }
  };

  // Custom Sources
  $("btnSources").onclick = openSourcesModal;
  $("btnAddSource").onclick = async () => {
    const label = $("sourceLabelInput").value.trim();
    const active_dir = $("sourceActiveDirInput").value.trim();
    const archive_dir = $("sourceArchiveDirInput").value.trim();
    if (!label || !active_dir) return;
    try {
      await api("/api/sources", {
        method: "POST",
        body: JSON.stringify({ label, active_dir, archive_dir }),
      });
      $("sourceLabelInput").value = "";
      $("sourceActiveDirInput").value = "";
      $("sourceArchiveDirInput").value = "";
      showToast(t("toastSourceAdded"));
      await refreshAll(false);
      renderSourcesList();
    } catch (err) {
      showToast(err.message);
    }
  };

  // Duplicate Resolver
  $("btnResolveDuplicates").onclick = openDuplicatesModal;
  $("btnAutoResolveDups").onclick = async () => {
    try {
      const res = await api("/api/duplicates/resolve", {
        method: "POST",
        body: JSON.stringify({ preferred_source_id: "agents" }),
      });
      showToast(
        t("toastDuplicatesResolved")
          .replace("{n}", String(res.archived))
          .replace("{t}", String(res.saved_tokens.toLocaleString()))
      );
      closeOverlays();
      await refreshAll(false);
    } catch (err) {
      showToast(err.message);
    }
  };
  $("btnApplyDupResolutions").onclick = async () => {
    const resolutions = [];
    state.duplicateGroups.forEach((g, idx) => {
      const checked = document.querySelector(`input[name="dup_group_${idx}"]:checked`);
      if (checked) {
        const [keep_source_id, keep_folder] = checked.value.split("::");
        resolutions.push({ name: g.name, keep_source_id, keep_folder });
      }
    });
    try {
      const res = await api("/api/duplicates/resolve", {
        method: "POST",
        body: JSON.stringify({ resolutions }),
      });
      showToast(
        t("toastDuplicatesResolved")
          .replace("{n}", String(res.archived))
          .replace("{t}", String(res.saved_tokens.toLocaleString()))
      );
      closeOverlays();
      await refreshAll(false);
    } catch (err) {
      showToast(err.message);
    }
  };

  // Profiles
  $("btnProfiles").onclick = openProfilesModal;
  $("btnSaveProfile").onclick = async () => {
    const name = $("profileNameInput").value.trim();
    if (!name) return;
    await api("/api/profiles", {
      method: "POST",
      body: JSON.stringify({ name, description: $("profileDescInput").value.trim() }),
    });
    $("profileNameInput").value = "";
    $("profileDescInput").value = "";
    showToast(t("toastProfileSaved"));
    await renderProfiles();
  };

  $("skillsGrid").onclick = async (e) => {
    const check = e.target.closest(".skill-check");
    if (check) {
      const key = check.dataset.key;
      if (check.checked) {
        state.selected.set(key, { source_id: check.dataset.source, folder: check.dataset.folder });
      } else {
        state.selected.delete(key);
      }
      updateBulkBar();
      return;
    }

    const actionEl = e.target.closest("[data-action]");
    if (!actionEl) return;
    const action = actionEl.dataset.action;

    if (action === "inspect") {
      await openInspector(actionEl.dataset.source, actionEl.dataset.status, actionEl.dataset.folder);
    } else if (action === "toggle") {
      try {
        await api("/api/skills/toggle", {
          method: "POST",
          body: JSON.stringify({
            source_id: actionEl.dataset.source,
            folder: actionEl.dataset.folder,
            target_status: actionEl.dataset.target,
          }),
        });
        showToast(actionEl.dataset.target === "active" ? t("toastEnabled") : t("toastArchived"));
        await refreshAll(false);
      } catch (err) {
        showToast(err.message);
      }
    }
  };

  $("btnBulkClear").onclick = () => {
    state.selected.clear();
    updateBulkBar();
    renderSkills();
  };

  const runBulk = async (target_status) => {
    const items = Array.from(state.selected.values());
    if (!items.length) return;
    const res = await api("/api/skills/bulk-toggle", {
      method: "POST",
      body: JSON.stringify({ items, target_status }),
    });
    showToast(t("toastBulkDone").replace("{n}", String(res.moved)));
    await refreshAll(false);
  };

  $("btnBulkEnable").onclick = () => runBulk("active");
  $("btnBulkArchive").onclick = () => runBulk("archived");
}

bindEvents();
refreshAll(false);
