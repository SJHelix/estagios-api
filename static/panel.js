const els = {
      overlay: document.getElementById("overlay"),
      overlaySpinner: document.getElementById("overlay-spinner"),
      overlayTitle: document.getElementById("overlay-title"),
      overlayDetail: document.getElementById("overlay-detail"),
      overlayError: document.getElementById("overlay-error"),
      retryBtn: document.getElementById("retry-btn"),
      changeUrlBtn: document.getElementById("change-url-btn"),
      configPanel: document.getElementById("config-panel"),
      status: document.getElementById("status"),
      statusText: document.getElementById("status-text"),
      baseInput: document.getElementById("base-input"),
      connectBtn: document.getElementById("connect-btn"),
      refreshBtn: document.getElementById("refresh-btn"),
      sourceSearch: document.getElementById("source-search"),
      sourceKeyword: document.getElementById("source-keyword"),
      sourcePage: document.getElementById("source-page"),
      sourceOptions: document.getElementById("source-options"),
      sourceSearchBtn: document.getElementById("source-search-btn"),
      sourceSearchStatus: document.getElementById("source-search-status"),
      statTotal: document.getElementById("stat-total"),
      statPresencial: document.getElementById("stat-presencial"),
      statRemoto: document.getElementById("stat-remoto"),
      statHibrido: document.getElementById("stat-hibrido"),
      areaChips: document.getElementById("area-chips"),
      filters: document.getElementById("filters"),
      searchInput: document.getElementById("search-input"),
      areaInput: document.getElementById("area-input"),
      modalitySelect: document.getElementById("modality-select"),
      clearBtn: document.getElementById("clear-btn"),
      jobs: document.getElementById("jobs"),
      pagination: document.getElementById("pagination"),
      modal: document.getElementById("modal"),
      modalTitle: document.getElementById("modal-title"),
      modalSubtitle: document.getElementById("modal-subtitle"),
      modalBody: document.getElementById("modal-body"),
      modalClose: document.getElementById("modal-close"),
      toast: document.getElementById("toast"),
    };

    const state = {
      page: 1,
      pageSize: 12,
      pages: 0,
      total: 0,
      connected: false,
    };

    const DEFAULT_BASE = location.protocol === "file:"
      ? "http://localhost:8000"
      : location.origin;

    let toastTimer = null;
    let connectToken = 0;

    function getBase() {
      return (els.baseInput.value || DEFAULT_BASE)
        .trim()
        .replace(/\/+$/, "");
    }

    function sleep(ms) {
      return new Promise((resolve) => setTimeout(resolve, ms));
    }

    function escapeHtml(value) {
      return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
    }

    function formatDate(value) {
      if (!value) return "—";

      const date = new Date(value);

      if (Number.isNaN(date.getTime())) return "—";

      return date.toLocaleDateString("pt-BR", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
      });
    }

    function labelize(value) {
      const labels = {
        presencial: "Presencial",
        hibrido: "Híbrido",
        remoto: "Remoto",
        nao_informado: "Não informado",
        administracao: "Administração",
        tecnologia: "Tecnologia",
        marketing: "Marketing",
        direito: "Direito",
        engenharia: "Engenharia",
        saude: "Saúde",
        educacao: "Educação",
      };

      return labels[value] || String(value || "Não informado")
        .replace(/_/g, " ")
        .replace(/^\w/, (c) => c.toUpperCase());
    }

    function sourceLabel(value) {
      const labels = {
        ciee: "CIEE",
        bne: "BNE",
        adzuna: "Adzuna",
        greenhouse: "Greenhouse",
      };

      return labels[value] || labelize(value);
    }

    function setSearchStatus(text, kind = "") {
      els.sourceSearchStatus.textContent = text;
      els.sourceSearchStatus.className =
        `search-status ${kind}`.trim();
    }

    function showToast(message, type = "") {
      els.toast.textContent = message;
      els.toast.className = `toast show ${type}`.trim();

      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => {
        els.toast.className = "toast";
      }, 5000);
    }

    function setStatus(kind, text) {
      els.status.className = `status ${kind}`;
      els.statusText.textContent = text;
    }

    function showOverlay(title, detail) {
      els.overlay.classList.remove("hidden");
      els.overlaySpinner.style.display = "";
      els.overlayError.classList.add("hidden");
      els.overlayTitle.textContent = title;
      els.overlayDetail.textContent = detail;
      els.retryBtn.disabled = false;
    }

    function setOverlayDetail(text) {
      els.overlayDetail.textContent = text;
    }

    function hideOverlay() {
      els.overlay.classList.add("hidden");
    }

    function showOverlayError() {
      els.overlaySpinner.style.display = "none";
      els.overlayTitle.textContent = "Não foi possível acordar o serviço";
      els.overlayDetail.textContent =
        "Verifique a URL da API, a conexão e tente novamente.";
      els.overlayError.classList.remove("hidden");
    }

    async function apiFetch(path, options = {}) {
      const { timeout = 15000, ...fetchOptions } = options;
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeout);

      try {
        const response = await fetch(`${getBase()}${path}`, {
          ...fetchOptions,
          cache: "no-store",
          signal: controller.signal,
        });

        if (!response.ok) {
          let message = `HTTP ${response.status}`;

          try {
            const data = await response.json();
            if (data && data.detail) {
              message = typeof data.detail === "string"
                ? data.detail
                : JSON.stringify(data.detail);
            }
          } catch (error) {
            // mantém a mensagem HTTP
          }

          const error = new Error(message);
          error.status = response.status;
          throw error;
        }

        return await response.json();
      } finally {
        clearTimeout(timer);
      }
    }

    async function connect() {
      const base = getBase();

      if (!base) {
        showToast("Informe a URL da API.", "error");
        return;
      }

      const runId = ++connectToken;

      localStorage.setItem("estagios_api_base", base);
      state.connected = false;
      setStatus("checking", "Acordando...");
      showOverlay(
        "Acordando o serviço...",
        "Se o serviço estiver em sleep, isso pode levar até 1 minuto."
      );

      const started = Date.now();

      for (let attempt = 1; attempt <= 80; attempt += 1) {
        if (runId !== connectToken) return;

        const seconds = Math.round((Date.now() - started) / 1000);
        setOverlayDetail(
          `Tentativa ${attempt} • ${seconds}s • ${base}`
        );

        try {
          await apiFetch("/health", { timeout: 15000 });

          if (runId !== connectToken) return;

          state.connected = true;
          setStatus("online", "Online");
          hideOverlay();
          await Promise.allSettled([loadAll(), loadSources()]);
          return;
        } catch (error) {
          if (runId !== connectToken) return;

          if (attempt === 80) {
            state.connected = false;
            setStatus("offline", "Offline");
            showOverlayError();
            showToast("Não foi possível conectar à API.", "error");
            return;
          }

          await sleep(3000);
        }
      }
    }

    async function loadAll() {
      await Promise.allSettled([loadStats(), loadJobs()]);
    }

    async function loadSources() {
      els.sourceOptions.innerHTML =
        `<span class="chip">Carregando fontes...</span>`;

      try {
        const data = await apiFetch("/fontes");
        const sources = data.fontes || [];

        if (!sources.length) {
          els.sourceOptions.innerHTML =
            `<span class="chip">Nenhuma fonte disponível.</span>`;
          return;
        }

        els.sourceOptions.innerHTML = sources.map((source) => `
          <label class="source-check">
            <input type="checkbox" name="source"
              value="${escapeHtml(source)}" checked />
            ${escapeHtml(sourceLabel(source))}
          </label>
        `).join("");
      } catch (error) {
        els.sourceOptions.innerHTML = `
          <span class="chip">
            Erro ao carregar fontes: ${escapeHtml(error.message)}
          </span>
        `;
      }
    }

    async function searchSources(event) {
      event.preventDefault();

      const keyword = els.sourceKeyword.value.trim();

      if (keyword.length < 2) {
        setSearchStatus(
          "Informe uma palavra-chave com pelo menos 2 caracteres.",
          "error"
        );
        return;
      }

      const page = Number.parseInt(els.sourcePage.value, 10);

      if (!Number.isInteger(page) || page < 1 || page > 100) {
        setSearchStatus(
          "Informe uma página entre 1 e 100.",
          "error"
        );
        els.sourcePage.focus();
        return;
      }

      const boxes = Array.from(
        els.sourceOptions.querySelectorAll('input[name="source"]')
      );
      const sources = boxes
        .filter((box) => box.checked)
        .map((box) => box.value);

      if (boxes.length && !sources.length) {
        setSearchStatus(
          "Selecione ao menos uma fonte para buscar.",
          "error"
        );
        return;
      }

      const payload = {
        keywords: keyword,
        page,
      };

      if (sources.length) {
        payload.sources = sources;
      }

      els.sourceSearchBtn.disabled = true;
      els.sourceSearchBtn.textContent = "Buscando...";
      setSearchStatus(
        "Consultando as fontes e atualizando o banco..."
      );

      try {
        const result = await apiFetch("/painel/buscar", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify(payload),
          timeout: 180000,
        });

        const summary = [
          result.message,
          `página: ${page}`,
          `Recebidas: ${result.received ?? 0}`,
          `novas: ${result.inserted ?? 0}`,
          `atualizadas: ${result.updated ?? 0}`,
          `ignoradas: ${result.skipped ?? 0}`,
        ].join(" ");

        setSearchStatus(
          summary,
          result.errors && result.errors.length ? "error" : "success"
        );
        showToast("Busca concluída.", "success");

        state.page = 1;
        await loadAll();
      } catch (error) {
        if (error.status === 401) {
          window.location.href = "/painel";
          return;
        }

        setSearchStatus(error.message, "error");
        showToast("Não foi possível buscar nas fontes.", "error");
      } finally {
        els.sourceSearchBtn.disabled = false;
        els.sourceSearchBtn.textContent = "Buscar e atualizar";
      }
    }

    async function loadStats() {
      try {
        const data = await apiFetch("/estatisticas");
        const modalities = data.por_modalidade || {};
        const areas = data.por_area || {};

        els.statTotal.textContent = data.total_vagas ?? 0;
        els.statPresencial.textContent = modalities.presencial ?? 0;
        els.statRemoto.textContent = modalities.remoto ?? 0;
        els.statHibrido.textContent = modalities.hibrido ?? 0;

        const entries = Object.entries(areas)
          .sort((a, b) => b[1] - a[1]);

        els.areaChips.innerHTML = entries.length
          ? entries.map(([area, count]) =>
              `<span class="chip"><strong>${escapeHtml(labelize(area))}</strong> · ${count}</span>`
            ).join("")
          : `<span class="chip">Nenhuma vaga cadastrada ainda.</span>`;
      } catch (error) {
        els.areaChips.innerHTML =
          `<span class="chip">Erro ao carregar estatísticas: ${escapeHtml(error.message)}</span>`;
      }
    }

    async function loadJobs() {
      const params = new URLSearchParams({
        page: String(state.page),
        page_size: String(state.pageSize),
      });

      if (els.searchInput.value.trim()) {
        params.set("busca", els.searchInput.value.trim());
      }

      if (els.areaInput.value.trim()) {
        params.set("area", els.areaInput.value.trim());
      }

      if (els.modalitySelect.value) {
        params.set("modalidade", els.modalitySelect.value);
      }

      els.jobs.innerHTML = `
        <div class="empty">
          <div class="spinner"></div>
          <p>Carregando vagas...</p>
        </div>
      `;

      try {
        const data = await apiFetch(`/vagas?${params.toString()}`);
        state.total = data.total || 0;
        state.pages = data.pages || 0;

        if (!data.items || data.items.length === 0) {
          els.jobs.innerHTML = `
            <div class="empty">
              <p>Nenhuma vaga encontrada com esses filtros.</p>
              <p>Se o banco estiver vazio, as vagas precisam ser importadas pela API.</p>
            </div>
          `;
        } else {
          els.jobs.innerHTML = data.items.map(renderJob).join("");
        }

        renderPagination(data);
      } catch (error) {
        els.jobs.innerHTML = `
          <div class="empty error">
            <p>Erro ao carregar vagas.</p>
            <p>${escapeHtml(error.message)}</p>
            <button type="button" id="jobs-retry">Tentar novamente</button>
          </div>
        `;

        const retry = document.getElementById("jobs-retry");
        retry?.addEventListener("click", loadJobs);
        els.pagination.innerHTML = "";
      }
    }

    function renderJob(job) {
      const modality = job.modality || "nao_informado";
      const city = [job.city, job.state].filter(Boolean).join(" / ")
        || job.location
        || "—";

      const published = job.published_at
        ? `Publicada em ${formatDate(job.published_at)}`
        : "Data de publicação não informada";

      return `
        <article class="job">
          <div class="job-top">
            <span class="badge ${escapeHtml(modality)}">${escapeHtml(labelize(modality))}</span>
            <span class="badge area">${escapeHtml(labelize(job.area))}</span>
          </div>
          <h3>${escapeHtml(job.title)}</h3>
          <p class="company">
            <span class="material-symbols-outlined" aria-hidden="true">apartment</span>
            ${escapeHtml(job.company || "Empresa não informada")}
          </p>
          <p class="meta">
            <span class="material-symbols-outlined" aria-hidden="true">location_on</span>
            ${escapeHtml(city)}
          </p>
          <p class="meta">
            <span class="material-symbols-outlined" aria-hidden="true">event</span>
            ${escapeHtml(published)}
          </p>
          ${job.salary ? `
            <p class="salary">
              <span class="material-symbols-outlined" aria-hidden="true">payments</span>
              ${escapeHtml(job.salary)}
            </p>
          ` : ""}
          <div class="job-foot">
            <span class="source">${escapeHtml(job.source || "fonte")}</span>
            <div class="job-actions">
              <button type="button" data-details-id="${job.id}">
                <span class="material-symbols-outlined" aria-hidden="true">visibility</span>
                Detalhes
              </button>
              <a class="btn-link" href="${escapeHtml(job.url)}"
                target="_blank" rel="noopener noreferrer">
                Ver vaga
                <span class="material-symbols-outlined" aria-hidden="true">open_in_new</span>
              </a>
            </div>
          </div>
        </article>
      `;
    }

    function renderPagination(data) {
      const page = data.page || 1;
      const pages = data.pages || 1;

      els.pagination.innerHTML = `
        <button type="button" data-page="${page - 1}" ${page <= 1 ? "disabled" : ""}>
          <span class="material-symbols-outlined" aria-hidden="true">chevron_left</span>
          Anterior
        </button>
        <span class="page-info">
          Página&nbsp;<strong>${page}</strong>&nbsp;de&nbsp;${pages}
          <span class="page-dot">•</span>
          ${data.total ?? 0} vagas
        </span>
        <button type="button" data-page="${page + 1}" ${page >= pages ? "disabled" : ""}>
          Próxima
          <span class="material-symbols-outlined" aria-hidden="true">chevron_right</span>
        </button>
      `;
    }

    function renderDetails(job) {
      const modality = job.modality || "nao_informado";
      const city = [job.city, job.state].filter(Boolean).join(" / ")
        || job.location
        || "—";

      els.modalTitle.textContent = job.title || "Detalhes da vaga";
      els.modalSubtitle.textContent =
        job.company || "Empresa não informada";

      const items = [
        ["Modalidade", labelize(modality)],
        ["Área", labelize(job.area)],
        ["Local", city],
        ["Salário", job.salary || "Não informado"],
        ["Publicada em", formatDate(job.published_at)],
        ["Importada em", formatDate(job.imported_at)],
        ["Fonte", job.source || "—"],
      ];

      els.modalBody.innerHTML = `
        <div class="detail-grid">
          ${items.map(([label, value]) => `
            <div class="detail-item">
              <span class="label">${escapeHtml(label)}</span>
              <span class="value">${escapeHtml(value)}</span>
            </div>
          `).join("")}
        </div>
        <h4 class="description-title">Descrição da vaga</h4>
        <div class="description">${escapeHtml(job.description || "Sem descrição cadastrada.")}</div>
        <div class="job-foot modal-foot">
          <span class="source">${escapeHtml(job.source || "fonte")}</span>
          <a class="btn-link" href="${escapeHtml(job.url)}"
            target="_blank" rel="noopener noreferrer">
            Abrir vaga original
            <span class="material-symbols-outlined" aria-hidden="true">open_in_new</span>
          </a>
        </div>
      `;
    }

    async function openDetails(id) {
      els.modal.classList.remove("hidden");
      els.modalTitle.textContent = "Carregando vaga...";
      els.modalSubtitle.textContent = "";
      els.modalBody.innerHTML = `
        <div class="empty">
          <div class="spinner"></div>
          <p>Buscando detalhes...</p>
        </div>
      `;

      try {
        const job = await apiFetch(`/vagas/${encodeURIComponent(id)}`);
        renderDetails(job);
      } catch (error) {
        els.modalTitle.textContent = "Erro ao carregar a vaga";
        els.modalSubtitle.textContent = "";
        els.modalBody.innerHTML = `
          <div class="empty error">
            <p>${escapeHtml(error.message)}</p>
          </div>
        `;
      }
    }

    function closeModal() {
      els.modal.classList.add("hidden");
    }

    els.connectBtn.addEventListener("click", connect);
    els.refreshBtn.addEventListener("click", () => {
      if (!state.connected) {
        connect();
        return;
      }

      Promise.allSettled([loadAll(), loadSources()]);
      showToast("Dados atualizados.", "success");
    });

    els.retryBtn.addEventListener("click", connect);

    els.changeUrlBtn.addEventListener("click", () => {
      hideOverlay();
      els.configPanel.open = true;
      els.baseInput.focus();
      els.configPanel.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    });

    els.sourceSearch.addEventListener("submit", searchSources);

    els.filters.addEventListener("submit", (event) => {
      event.preventDefault();
      state.page = 1;
      loadJobs();
    });

    els.clearBtn.addEventListener("click", () => {
      els.searchInput.value = "";
      els.areaInput.value = "";
      els.modalitySelect.value = "";
      state.page = 1;
      loadJobs();
    });

    els.pagination.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-page]");

      if (!button || button.disabled) return;

      const page = Number(button.dataset.page);

      if (!Number.isFinite(page) || page < 1) return;

      state.page = page;
      loadJobs();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });

    els.jobs.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-details-id]");

      if (!button) return;

      openDetails(button.dataset.detailsId);
    });

    els.modalClose.addEventListener("click", closeModal);

    els.modal.addEventListener("click", (event) => {
      if (event.target === els.modal) closeModal();
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeModal();
    });

    const savedBase = localStorage.getItem("estagios_api_base");
    els.baseInput.value = savedBase || DEFAULT_BASE;

    connect();
