/* CoastWatch AI — verifikasi manusia (vanilla JS, tanpa dependensi eksternal). */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const REVIEWER_KEY = "coastwatch_reviewer_v1";
  const MEMBER_RANGES = {
    thopan: { min: 1, max: 67, name: "Thopan", label: "A1 · Thopan" },
    alisha: { min: 68, max: 134, name: "Alisha", label: "A2 · Alisha" },
    ridho: { min: 135, max: 200, name: "Ridho", label: "A3 · Ridho" },
  };

  function ownerOfPoint(pointId) {
    const pid = Number(pointId);
    if (pid >= 1 && pid <= 67) return "Thopan";
    if (pid >= 68 && pid <= 134) return "Alisha";
    if (pid >= 135 && pid <= 200) return "Ridho";
    return "";
  }

  const state = {
    meta: null,
    samples: [],
    progress: null,
    current: null,
    selectedDecision: null,
    confidence: "",
    notes: "",
    dirty: false,
    mode: "falsecolor",
    zoom: 1,
    reviewer: localStorage.getItem(REVIEWER_KEY) || "",
    saving: false,
    healthOk: false,
  };

  const els = {
    reviewerInput: $("#reviewerInput"),
    modalReviewerInput: $("#modalReviewerInput"),
    reviewerModal: $("#reviewerModal"),
    healthBadge: $("#healthBadge"),
    healthBanner: $("#healthBanner"),
    healthBannerText: $("#healthBannerText"),
    healthRetry: $("#healthRetry"),
    emptyState: $("#emptyState"),
    sampleView: $("#sampleView"),
    sampleList: $("#sampleList"),
    listCount: $("#listCount"),
    filterMember: $("#filterMember"),
    filterSort: $("#filterSort"),
    filterStatus: $("#filterStatus"),
    filterYear: $("#filterYear"),
    filterGroup: $("#filterGroup"),
    filterSplit: $("#filterSplit"),
    searchInput: $("#searchInput"),
    continueBtn: $("#continueBtn"),
    progressPercent: $("#progressPercent"),
    minProgressText: $("#minProgressText"),
    minProgressBar: $("#minProgressBar"),
    testProgressText: $("#testProgressText"),
    testProgressBar: $("#testProgressBar"),
    trainProgressText: $("#trainProgressText"),
    trainProgressBar: $("#trainProgressBar"),
    allProgressText: $("#allProgressText"),
    allProgressBar: $("#allProgressBar"),
    progressNote: $("#progressNote"),
    pointTitle: $("#pointTitle"),
    yearBadge: $("#yearBadge"),
    coordText: $("#coordText"),
    strataText: $("#strataText"),
    splitText: $("#splitText"),
    phaseBadge: $("#phaseBadge"),
    pairLink: $("#pairLink"),
    utmText: $("#utmText"),
    latlonText: $("#latlonText"),
    blockText: $("#blockText"),
    dateText: $("#dateText"),
    sceneInfo: $("#sceneInfo"),
    mainImage: $("#mainImage"),
    contextImage: $("#contextImage"),
    contextError: $("#contextError"),
    imageStage: $("#imageStage"),
    imageScroll: $("#imageScroll"),
    imageError: $("#imageError"),
    imageErrorText: $("#imageErrorText"),
    imageCaption: $("#imageCaption"),
    imageSource: $("#imageSource"),
    spectralDetails: $("#spectralDetails"),
    spectralBody: $("#spectralBody"),
    spectralNote: $("#spectralNote"),
    blindHint: $("#blindHint"),
    saveState: $("#saveState"),
    confidenceSelect: $("#confidenceSelect"),
    notesInput: $("#notesInput"),
    saveBtn: $("#saveBtn"),
    saveNextBtn: $("#saveNextBtn"),
    aiCard: $("#aiCard"),
    aiClass: $("#aiClass"),
    aiConfidence: $("#aiConfidence"),
    aiPriority: $("#aiPriority"),
    aiReason: $("#aiReason"),
    aiUncertainty: $("#aiUncertainty"),
    zoomRange: $("#zoomRange"),
    zoomLabel: $("#zoomLabel"),
    toast: $("#toast"),
  };

  function showToast(message, type = "info", ms = 3500) {
    els.toast.textContent = message;
    els.toast.className = "toast" + (type === "error" ? " error" : "");
    els.toast.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { els.toast.hidden = true; }, ms);
  }

  async function fetchJSON(url, options = {}) {
    const opts = { ...options, headers: { Accept: "application/json", ...(options.headers || {}) } };
    const res = await fetch(url, opts);
    let body = null;
    try { body = await res.json(); } catch (_) { /* bukan JSON */ }
    if (!res.ok) {
      const msg = body && (body.detail || body.error) ? `${body.error || "Permintaan gagal"}${body.detail ? `: ${body.detail}` : ""}` : `HTTP ${res.status}`;
      throw new Error(msg);
    }
    return body;
  }

  function formatDate(iso) {
    if (!iso) return "tanggal tidak tersedia";
    const months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return iso;
    return `${d.getDate()} ${months[d.getMonth()]} ${d.getFullYear()}`;
  }

  function fmtNum(v, digits = 3) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toFixed(digits);
  }

  function pct(done, total) {
    if (!total) return 0;
    return Math.max(0, Math.min(100, Math.round((done / total) * 100)));
  }

  function setBar(bar, done, total) {
    bar.style.width = `${pct(done, total)}%`;
  }

  function setHealthBadge(status) {
    els.healthBadge.className = "badge " + (status === "PASS" ? "badge-ok" : "badge-error");
    els.healthBadge.textContent = status === "PASS" ? "Data siap" : "Data bermasalah";
  }

  function applyMeta(meta) {
    state.meta = meta;
    state.healthOk = meta.health && meta.health.status === "PASS";
    setHealthBadge(meta.health ? meta.health.status : "FAIL");
    if (!state.healthOk) {
      els.healthBanner.hidden = false;
      const problems = (meta.health.problems || []).join(" · ");
      els.healthBannerText.textContent = problems || "Periksa raster dan file label.";
    } else {
      els.healthBanner.hidden = true;
    }
    const p = meta.plan || {};
    els.minProgressText.textContent = `0 / ${p.minimum_total || "—"}`;
    els.testProgressText.textContent = `0 / ${p.minimum_test || "—"}`;
    els.trainProgressText.textContent = `0 / ${p.minimum_train || "—"}`;
    els.allProgressText.textContent = `0 / ${p.recommended_total || 400}`;
    const sceneBits = [];
    if (meta.scenes) {
      Object.keys(meta.scenes).sort().forEach((y) => {
        const s = meta.scenes[y];
        sceneBits.push(`${y}: ${formatDate(s.date)} (${s.sensor || "Landsat"})`);
      });
    }
    $("#imageSource").textContent = `Sumber: ${meta.attribution || "Landsat 8 OLI C2 L2 (USGS)"} · ${meta.crs || "EPSG:32649"} · ${meta.pixel_size_m || 30} m`;
    els.sceneInfo.textContent = sceneBits.join(" · ") || "—";
    $("#healthBadge").title = meta.data_note || "";
  }

  function renderProgress(p) {
    if (!p) return;
    state.progress = p;
    const plan = (state.meta && state.meta.plan) || {};
    const minTotal = plan.minimum_total || p.minimum.total;
    const testTotal = plan.minimum_test || p.test.total;
    const trainTotal = plan.minimum_train || p.train_min.total;
    const allTotal = p.overall.total || 400;
    setBar(els.minProgressBar, p.minimum.decided, minTotal);
    setBar(els.testProgressBar, p.test.decided, testTotal);
    setBar(els.trainProgressBar, p.train_min.decided, trainTotal);
    setBar(els.allProgressBar, p.overall.decided, allTotal);
    els.minProgressText.textContent = `${p.minimum.decided} / ${minTotal}`;
    els.testProgressText.textContent = `${p.test.decided} / ${testTotal}`;
    els.trainProgressText.textContent = `${p.train_min.decided} / ${trainTotal}`;
    els.allProgressText.textContent = `${p.overall.decided} / ${allTotal}`;
    els.progressPercent.textContent = `${pct(p.minimum.decided, minTotal)}%`;
    const remainingMin = Math.max(0, minTotal - p.minimum.decided);
    if (!p.hard_minimum.met) {
      const need = Math.max(0, p.hard_minimum.required_labels - p.hard_minimum.human_labels);
      els.progressNote.textContent = `Belum cukup untuk validasi: ${need} label LAND/WATER lagi (ambang teknis 100).`;
    } else if (remainingMin > 0) {
      els.progressNote.textContent = `Ambang teknis 100 label tercapai. Sisa ${remainingMin} baris untuk target rencana minimum ${minTotal}.`;
    } else if (p.readiness && !p.readiness.holds) {
      const bits = [];
      if (!p.readiness.train_has_both_classes) bits.push("train");
      if (!p.readiness.test_has_both_classes) bits.push("test");
      els.progressNote.textContent = `Target minimum selesai, tetapi kelas LAND/WATER belum lengkap di ${bits.join(" dan ")}.`;
    } else if (!p.recommended_complete) {
      els.progressNote.textContent = `Target minimum tercapai dan siap training holdout. Disarankan melanjutkan ke seluruh 400 baris (sisa ${p.overall.remaining}).`;
    } else {
      els.progressNote.textContent = "Seluruh 400 baris sudah diperiksa. Jalankan validasi lalu training final dengan holdout.";
    }
  }

  function filteredSamples() {
    const member = els.filterMember ? els.filterMember.value : "all";
    const sortMode = els.filterSort ? els.filterSort.value : "point_asc";
    const status = els.filterStatus.value;
    const year = els.filterYear.value;
    const group = els.filterGroup.value;
    const split = els.filterSplit.value;
    const q = els.searchInput.value.trim();
    const range = MEMBER_RANGES[member] || null;
    const list = state.samples.filter((s) => {
      if (range && (s.point_id < range.min || s.point_id > range.max)) return false;
      if (status === "open" && s.decided) return false;
      if (status === "done" && !s.decided) return false;
      if (year !== "all" && String(s.year) !== year) return false;
      if (group !== "all" && s.phase_group !== group) return false;
      if (split !== "all" && s.split_role !== split) return false;
      if (q && !String(s.point_id).includes(q)) return false;
      return true;
    });
    if (sortMode === "priority") {
      list.sort((a, b) => (a.priority_rank - b.priority_rank) || (a.point_id - b.point_id) || (a.year - b.year));
    } else {
      list.sort((a, b) => (a.point_id - b.point_id) || (a.year - b.year));
    }
    return list;
  }

  function renderSampleList() {
    const items = filteredSamples();
    els.listCount.textContent = `${items.length} sampel`;
    if (!items.length) {
      els.sampleList.innerHTML = '<p class="small-note" style="padding:12px">Tidak ada sampel yang cocok dengan filter.</p>';
      return;
    }
    const frag = document.createDocumentFragment();
    items.forEach((s) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "sample-item" + (s.decided ? " done" : "") +
        (state.current && state.current.point_id === s.point_id && state.current.year === s.year ? " active" : "");
      b.setAttribute("role", "option");
      b.setAttribute("aria-selected", state.current && state.current.point_id === s.point_id && state.current.year === s.year ? "true" : "false");
      b.dataset.pointId = s.point_id;
      b.dataset.year = s.year;
      const splitClass = s.split_role === "TEST" ? "test" : "train";
      const decision = s.human_decision ? s.human_decision : "";
      const owner = ownerOfPoint(s.point_id);
      b.innerHTML = `
        <span>
          <span class="sample-id">#${s.point_id} · ${s.year}</span>
          <span class="sample-sub">${owner ? owner + " · " : ""}${s.strata} · ${s.selected_minimum ? "target minimum" : "tambahan"}</span>
        </span>
        <span class="sample-badges">
          <span class="mini-badge ${splitClass}">${s.split_role}</span>
          <span class="mini-badge">${s.phase_group}</span>
          <span class="mini-badge ${s.decided ? "done" : "open"}">${s.decided ? (decision || "✓") : "belum"}</span>
        </span>`;
      b.addEventListener("click", () => selectSample(s.point_id, s.year));
      frag.appendChild(b);
    });
    els.sampleList.replaceChildren(frag);
  }

  function updateListDecision(pointId, year, decision) {
    const item = state.samples.find((s) => s.point_id === pointId && s.year === year);
    if (item) {
      item.decided = true;
      item.human_decision = decision;
    }
    renderSampleList();
  }

  function setDecisionButtons(value) {
    $$(".decision-btn").forEach((b) => {
      const on = b.dataset.decision === value;
      b.classList.toggle("selected", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function updateDirty() {
    const h = state.current && state.current.human;
    let dirty;
    if (!h) {
      dirty = Boolean(state.selectedDecision) || Boolean(state.notes.trim()) || Boolean(state.confidence);
    } else {
      dirty = state.selectedDecision !== h.decision ||
        (state.confidence || "") !== (h.confidence || "") ||
        (state.notes || "") !== (h.notes || "");
    }
    state.dirty = dirty;
    if (dirty) {
      setSaveState("Perubahan belum disimpan", "badge-warn");
    } else if (h) {
      setSaveState("Tersimpan", "badge-ok");
    } else {
      setSaveState("Belum disimpan", "badge-muted");
    }
  }

  function setSaveState(text, cls) {
    els.saveState.className = "badge " + cls;
    els.saveState.textContent = text;
  }

  function canSave() {
    persistReviewer();
    if (!state.healthOk) {
      showToast("Data belum siap; periksa banner merah sebelum menyimpan.", "error");
      return false;
    }
    if (!state.reviewer.trim()) {
      showToast("Isi nama pemeriksa terlebih dahulu.", "error");
      els.reviewerInput.focus();
      return false;
    }
    if (!state.current) return false;
    if (!state.selectedDecision) {
      showToast("Pilih LAND, WATER, atau UNCERTAIN terlebih dahulu.", "error");
      return false;
    }
    return true;
  }

  function persistReviewer() {
    const name = els.reviewerInput.value.trim();
    state.reviewer = name;
    if (name) localStorage.setItem(REVIEWER_KEY, name);
    else localStorage.removeItem(REVIEWER_KEY);
  }

  async function saveDecision(andNext) {
    if (state.saving || !canSave()) return;
    state.saving = true;
    els.saveBtn.disabled = true;
    els.saveNextBtn.disabled = true;
    const payload = {
      point_id: state.current.point_id,
      year: state.current.year,
      decision: state.selectedDecision,
      confidence: state.confidence,
      reviewer: state.reviewer,
      notes: state.notes,
    };
    try {
      const res = await fetchJSON("api/decision", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      state.current = res.sample;
      state.selectedDecision = res.sample.human ? res.sample.human.decision : state.selectedDecision;
      state.confidence = res.sample.human ? res.sample.human.confidence : state.confidence;
      state.notes = res.sample.human ? res.sample.human.notes : state.notes;
      state.dirty = false;
      renderSample(res.sample);
      updateListDecision(res.sample.point_id, res.sample.year, res.sample.human.decision);
      renderProgress(res.progress);
      const sync = res.sync || {};
      let msg = "Keputusan tersimpan.";
      if (sync.error) msg += ` Namun ekspor CSV gagal: ${sync.error}`;
      if (sync.written) msg += ` ${sync.written} label disinkronkan ke reference_points.csv.`;
      if (sync.conflicts && sync.conflicts.length) msg += ` ${sync.conflicts.length} konflik tidak ditimpa.`;
      showToast(msg, sync.error || (sync.conflicts && sync.conflicts.length) ? "error" : "info", 6000);
      if (andNext) nextSample();
    } catch (err) {
      showToast(`Gagal menyimpan: ${err.message}`, "error", 6000);
    } finally {
      state.saving = false;
      els.saveBtn.disabled = false;
      els.saveNextBtn.disabled = false;
    }
  }

  function nextSample() {
    if (!state.samples.length) return;
    const currentRank = state.current ? state.current.priority_rank : -1;
    const pool = filteredSamples();
    const curIdx = state.current
      ? pool.findIndex((s) => s.point_id === state.current.point_id && s.year === state.current.year)
      : -1;
    let next = null;
    if (curIdx >= 0) {
      for (let i = curIdx + 1; i < pool.length; i += 1) {
        if (!pool[i].decided) { next = pool[i]; break; }
      }
    }
    if (!next) next = pool.find((s) => !s.decided);
    if (!next) {
      showToast("Semua sampel dalam filter ini sudah diperiksa.");
      return;
    }
    selectSample(next.point_id, next.year);
  }

  function setImageError(message) {
    els.imageError.hidden = !message;
    els.imageErrorText.textContent = message || "";
    els.mainImage.style.visibility = message ? "hidden" : "visible";
  }

  function setMode(mode) {
    state.mode = mode;
    $$(".seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    if (!state.current) return;
    const key = mode === "falsecolor" ? "main_falsecolor" : "main_rgb";
    setImageError("");
    els.mainImage.src = state.current.images[key];
    els.imageCaption.textContent = `Crop 1.8 km · piksel 30 m · ${state.current.scene && state.current.scene.date ? state.current.scene.date : ""} · ${modeLabel(mode)}`;
  }

  function modeLabel(mode) {
    return { rgb: "true color", falsecolor: "false color SWIR1-NIR-Red", ndwi: "NDWI", mndwi: "MNDWI" }[mode] || mode;
  }

  function setZoom(value) {
    const z = Math.max(1, Math.min(4, Number(value) || 1));
    state.zoom = z;
    els.zoomRange.value = z;
    els.zoomLabel.textContent = `${z.toFixed(1)}×`;
    els.imageStage.style.width = `${z * 100}%`;
    requestAnimationFrame(() => {
      const sc = els.imageScroll;
      sc.scrollLeft = Math.max(0, (sc.scrollWidth - sc.clientWidth) / 2);
      sc.scrollTop = Math.max(0, (sc.scrollHeight - sc.clientHeight) / 2);
    });
  }

  function renderSpectral(spectral) {
    const rows = [
      ["Blue", "SR_B2"], ["Green", "SR_B3"], ["Red", "SR_B4"],
      ["NIR", "SR_B5"], ["SWIR1", "SR_B6"], ["SWIR2", "SR_B7"],
    ];
    const body = document.createDocumentFragment();
    rows.forEach(([label, key]) => {
      const tr = document.createElement("tr");
      const obj = (spectral.bands || {})[key];
      const center = obj ? obj.center : null;
      const med = obj ? obj.median_5x5 : null;
      if (center === null || center === undefined) tr.classList.add("invalid");
      tr.innerHTML = `<td>${label}</td><td>${fmtNum(center, 3)}</td><td>${fmtNum(med, 3)}</td>`;
      body.appendChild(tr);
    });
    els.spectralBody.replaceChildren(body);
    if (!spectral.available) {
      els.spectralNote.textContent = spectral.error || "Nilai spektral tidak tersedia.";
      els.spectralNote.style.color = "var(--danger)";
    } else {
      els.spectralNote.textContent = `Reflectance permukaan (0–1). Valid 5×5: ${(spectral.valid_fraction_5x5 * 100).toFixed(0)}%. ${spectral.note || ""}`;
      els.spectralNote.style.color = "";
    }
  }

  function renderSample(data) {
    state.current = data;
    state.selectedDecision = data.human ? data.human.decision : null;
    state.confidence = data.human ? (data.human.confidence || "") : "";
    state.notes = data.human ? (data.human.notes || "") : "";
    state.mode = "falsecolor";
    state.zoom = 1;
    els.emptyState.hidden = true;
    els.sampleView.hidden = false;
    els.pointTitle.textContent = `Titik #${data.point_id}`;
    els.yearBadge.textContent = data.year;
    els.coordText.textContent = `UTM ${Number(data.x).toFixed(0)}, ${Number(data.y).toFixed(0)}`;
    els.strataText.textContent = data.strata === "pesisir" ? "zona pesisir" : "sampel acak";
    els.splitText.textContent = data.split_role === "TEST" ? "holdout uji independen" : "data latih";
    els.phaseBadge.textContent = `${data.phase_group} · ${data.phase_label}`;
    els.phaseBadge.className = "badge " + (data.phase_group === "A" ? "badge-warn" : "badge");
    els.pairLink.href = data.pair_url;
    els.pairLink.textContent = `Lihat tahun ${data.pair_year}`;
    els.utmText.textContent = `${Number(data.x).toFixed(1)}, ${Number(data.y).toFixed(1)} m`;
    els.latlonText.textContent = `${Number(data.lat).toFixed(6)}, ${Number(data.lon).toFixed(6)}`;
    els.blockText.textContent = String(data.block_1km);
    els.dateText.textContent = data.scene && data.scene.date ? formatDate(data.scene.date) : "—";
    if (data.scene) {
      const bits = [`${data.scene.sensor || "Landsat"} · ${data.scene.date || "—"}`];
      if (data.scene.cloud_cover_pct !== null && data.scene.cloud_cover_pct !== undefined) bits.push(`awan scene ${data.scene.cloud_cover_pct}%`);
      if (data.scene.product_id) bits.push(data.scene.product_id);
      els.sceneInfo.textContent = bits.join(" · ");
    } else {
      els.sceneInfo.textContent = "Metadata scene tidak tersedia.";
    }
    setDecisionButtons(state.selectedDecision);
    els.confidenceSelect.value = state.confidence;
    els.notesInput.value = state.notes;
    els.blindHint.hidden = !data.blind;
    els.blindHint.textContent = data.blind
      ? "Rekomendasi AI disembunyikan. Tentukan dari citra dan konteks terlebih dahulu."
      : "Keputusan pertama sudah tersimpan. Rekomendasi AI kini tampil sebagai pembanding; Anda tetap dapat mengoreksi.";
    renderSpectral(data.spectral);
    setMode("falsecolor");
    setZoom(1);
    els.contextError.hidden = true;
    els.contextImage.style.borderColor = "";
    els.contextImage.src = data.images.context_rgb;
    els.contextImage.onload = () => { els.contextError.hidden = true; els.contextImage.style.borderColor = ""; };
    els.contextImage.onerror = () => {
      els.contextImage.alt = "Konteks citra tidak dapat dimuat";
      els.contextImage.style.borderColor = "var(--danger)";
      els.contextError.hidden = false;
      els.contextError.textContent = "Konteks citra tidak dapat dimuat. Periksa file raster di outputs/preprocessed.";
    };
    if (data.ai) {
      els.aiCard.hidden = false;
      els.aiClass.textContent = `${data.ai.class}${data.ai.label === null ? "" : ` (${data.ai.label === 0 ? "0 = daratan" : "1 = perairan"})`}`;
      els.aiConfidence.textContent = data.ai.confidence || "—";
      els.aiPriority.textContent = data.ai.review_priority || "—";
      els.aiReason.textContent = data.ai.reason || "—";
      els.aiUncertainty.textContent = data.ai.uncertainty_notes || "—";
    } else {
      els.aiCard.hidden = true;
    }
    updateDirty();
    renderSampleList();
    els.mainImage.onload = () => setImageError("");
    els.mainImage.onerror = () => setImageError("Server tidak dapat mengirim crop raster. Periksa file di outputs/preprocessed dan outputs/indices. Tidak ada gambar pengganti yang ditampilkan.");
    setImageError("");
    history.replaceState(null, "", `#p=${data.point_id}&y=${data.year}`);
  }

  async function selectSample(pointId, year) {
    if (state.dirty && !window.confirm("Ada perubahan yang belum disimpan. Tinggalkan sampel ini?")) return;
    try {
      const data = await fetchJSON(`api/sample?point_id=${encodeURIComponent(pointId)}&year=${encodeURIComponent(year)}`);
      renderSample(data);
    } catch (err) {
      showToast(`Gagal membuka sampel: ${err.message}`, "error", 6000);
    }
  }

  function parseHash() {
    const params = new URLSearchParams(location.hash.replace(/^#/, ""));
    const p = Number(params.get("p"));
    const y = Number(params.get("y"));
    if (Number.isFinite(p) && p > 0 && (y === 2016 || y === 2026)) return { p, y };
    return null;
  }

  async function loadInitialData() {
    try {
      const meta = await fetchJSON("api/meta");
      applyMeta(meta);
      const data = await fetchJSON("api/samples");
      state.samples = data.samples || [];
      renderProgress(data.progress);
      renderSampleList();
      const h = parseHash();
      if (h) {
        await selectSample(h.p, h.y);
      }
      if (!state.reviewer) {
        els.reviewerModal.hidden = false;
        setTimeout(() => els.modalReviewerInput.focus(), 50);
      }
    } catch (err) {
      setHealthBadge("FAIL");
      els.healthBanner.hidden = false;
      els.healthBannerText.textContent = `Gagal memuat aplikasi: ${err.message}`;
      showToast(`Gagal memuat: ${err.message}`, "error", 8000);
    }
  }

  function bindEvents() {
    els.reviewerInput.value = state.reviewer;
    els.modalReviewerInput.value = state.reviewer;
    els.reviewerInput.addEventListener("input", () => {
      persistReviewer();
    });
    els.reviewerInput.addEventListener("change", () => {
      persistReviewer();
      showToast(state.reviewer ? `Pemeriksa: ${state.reviewer}` : "Nama pemeriksa dikosongkan.", "info", 2000);
    });
    $("#modalStartBtn").addEventListener("click", () => {
      const name = els.modalReviewerInput.value.trim();
      if (!name) { showToast("Nama pemeriksa wajib diisi.", "error"); return; }
      els.reviewerInput.value = name;
      persistReviewer();
      els.reviewerModal.hidden = true;
      showToast(`Selamat memeriksa, ${name}.`);
    });
    els.modalReviewerInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") $("#modalStartBtn").click();
    });
    if (els.filterMember) {
      els.filterMember.addEventListener("change", () => {
        const m = MEMBER_RANGES[els.filterMember.value];
        if (m) {
          els.reviewerInput.value = m.name;
          persistReviewer();
          showToast(`Filter ${m.label} (#${m.min}–#${m.max}). Pemeriksa diatur ke ${m.name}.`, "info", 2600);
        }
        renderSampleList();
      });
    }
    if (els.filterSort) {
      els.filterSort.addEventListener("change", renderSampleList);
    }
    [els.filterStatus, els.filterYear, els.filterGroup, els.filterSplit].forEach((el) => el.addEventListener("change", renderSampleList));
    els.searchInput.addEventListener("input", renderSampleList);
    els.continueBtn.addEventListener("click", () => {
      if (state.current) nextSample();
      else {
        const first = filteredSamples().find((s) => !s.decided);
        if (first) selectSample(first.point_id, first.year);
        else showToast("Semua sampel dalam filter ini sudah diperiksa.");
      }
    });
    $$(".seg-btn").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
    $("#zoomIn").addEventListener("click", () => setZoom(state.zoom + 0.25));
    $("#zoomOut").addEventListener("click", () => setZoom(state.zoom - 0.25));
    $("#zoomReset").addEventListener("click", () => setZoom(1));
    els.zoomRange.addEventListener("input", (e) => setZoom(e.target.value));
    $$(".decision-btn").forEach((b) => b.addEventListener("click", () => {
      state.selectedDecision = b.dataset.decision;
      setDecisionButtons(state.selectedDecision);
      updateDirty();
    }));
    els.confidenceSelect.addEventListener("change", (e) => { state.confidence = e.target.value; updateDirty(); });
    els.notesInput.addEventListener("input", (e) => { state.notes = e.target.value; updateDirty(); });
    els.saveBtn.addEventListener("click", () => saveDecision(false));
    els.saveNextBtn.addEventListener("click", () => saveDecision(true));
    els.healthRetry.addEventListener("click", () => loadInitialData());
    els.mainImage.addEventListener("load", () => setImageError(""));
    window.addEventListener("beforeunload", (e) => {
      if (!state.dirty) return;
      e.preventDefault();
      e.returnValue = "";
    });
    window.addEventListener("hashchange", () => {
      const h = parseHash();
      if (!h) return;
      if (state.current && state.current.point_id === h.p && state.current.year === h.y) return;
      selectSample(h.p, h.y);
    });
    document.addEventListener("keydown", (e) => {
      if (els.reviewerModal.hidden === false) {
        if (e.key === "Escape") els.reviewerModal.hidden = true;
        return;
      }
      const tag = (e.target.tagName || "").toLowerCase();
      if (["input", "textarea", "select"].includes(tag)) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "1") { state.selectedDecision = "LAND"; setDecisionButtons("LAND"); updateDirty(); }
      else if (e.key === "2") { state.selectedDecision = "WATER"; setDecisionButtons("WATER"); updateDirty(); }
      else if (e.key === "3") { state.selectedDecision = "UNCERTAIN"; setDecisionButtons("UNCERTAIN"); updateDirty(); }
      else if (e.key.toLowerCase() === "s") { e.preventDefault(); saveDecision(false); }
      else if (e.key.toLowerCase() === "n") { e.preventDefault(); saveDecision(true); }
    });
  }

  bindEvents();
  loadInitialData();
})();
