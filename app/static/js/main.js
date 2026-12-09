// Script front-end aplikasi Koperasi Simpan Pinjam
document.addEventListener("DOMContentLoaded", () => {
  const parseAngkaRupiah = (raw) => {
    if (!raw) return 0;
    const digits = String(raw).replace(/[^\d]/g, "");
    return digits ? Number(digits) : 0;
  };

  const formatRibuanId = (num) => {
    if (num === null || num === undefined || num === "") return "";
    const n = typeof num === "number" ? Math.round(num) : parseAngkaRupiah(num);
    if (!n && String(num).trim() !== "0") return "";
    return n.toLocaleString("id-ID");
  };

  // Format otomatis input nominal uang ke format ribuan Rupiah Indonesia (contoh: 1.500.000)
  document.querySelectorAll("input.input-rupiah").forEach((inp) => {
    if (inp.value) {
      inp.value = formatRibuanId(inp.value);
    }
    inp.addEventListener("input", () => {
      const digits = inp.value.replace(/[^\d]/g, "");
      if (!digits) {
        inp.value = "";
        return;
      }
      inp.value = Number(digits).toLocaleString("id-ID");
    });
  });

  // Konfirmasi aksi sensitif (nonaktif, tolak, validasi)
  document.querySelectorAll("[data-confirm]").forEach((el) => {
    el.addEventListener("click", (evt) => {
      const msg = el.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) {
        evt.preventDefault();
      }
    });
  });

  // Auto-isi suku bunga, batas tenor, & simulasi angsuran Flat saat memilih Produk Pinjaman
  const productSelect = document.getElementById("loan_product_id");
  if (productSelect) {
    const rateInput = document.getElementById("interest_rate");
    const amountInput = document.getElementById("principal_amount");
    const tenorInput = document.getElementById("tenor_months");
    const hintEl = document.getElementById("loan_product_hint");
    const simBox = document.getElementById("loan_simulation_box");

    const formatRp = (num) => `Rp ${Math.round(num).toLocaleString("id-ID")}`;

    const updateSimulation = () => {
      if (!simBox || !amountInput || !tenorInput || !rateInput) return;
      const principal = parseAngkaRupiah(amountInput.value);
      const tenor = Number(tenorInput.value || 0);
      const rate = Number(rateInput.value || 0);
      if (principal > 0 && tenor >= 1) {
        const monthlyPrincipal = principal / tenor;
        const monthlyInterest = principal * (rate / 100);
        const monthlyTotal = monthlyPrincipal + monthlyInterest;
        const totalInterest = monthlyInterest * tenor;
        const grandTotal = principal + totalInterest;

        document.getElementById("sim_principal").textContent = formatRp(monthlyPrincipal);
        document.getElementById("sim_interest").textContent = formatRp(monthlyInterest);
        document.getElementById("sim_monthly").textContent = formatRp(monthlyTotal);
        document.getElementById("sim_interest_total").textContent = formatRp(totalInterest);
        document.getElementById("sim_total").textContent = formatRp(grandTotal);
        simBox.style.display = "grid";
      } else {
        simBox.style.display = "none";
      }
    };

    const syncProductHints = (clampTenor = false) => {
      const opt = productSelect.options[productSelect.selectedIndex];
      if (!opt || !opt.value) return;

      const rate = opt.dataset.rate;
      const minAmt = Number(opt.dataset.minAmount || 0);
      const maxAmt = Number(opt.dataset.maxAmount || 0);
      const minTenor = Number(opt.dataset.minTenor || 1);
      const maxTenor = Number(opt.dataset.maxTenor || 120);
      const adminFee = opt.dataset.adminFee;

      if (rateInput && rate) rateInput.value = rate;
      if (tenorInput) {
        tenorInput.min = minTenor;
        tenorInput.max = maxTenor;
        const currentTenor = Number(tenorInput.value || 0);
        if (clampTenor || !currentTenor || currentTenor < minTenor || currentTenor > maxTenor) {
          tenorInput.value = minTenor;
        }
      }
      if (hintEl) {
        hintEl.textContent = `Ketentuan Produk: Tenor ${minTenor}-${maxTenor} bulan | Bunga ${String(rate).replace(".", ",")}% per bulan (Flat) | Plafon ${formatRp(minAmt)} s/d ${formatRp(maxAmt)} | Biaya Admin ${String(adminFee).replace(".", ",")}%`;
      }
      updateSimulation();
    };

    productSelect.addEventListener("change", () => syncProductHints(true));

    if (tenorInput) {
      tenorInput.addEventListener("input", () => {
        const currentOpt = productSelect.options[productSelect.selectedIndex];
        const val = Number(tenorInput.value || 0);
        if (currentOpt && val > 0) {
          const curName = currentOpt.dataset.name;
          const minT = Number(currentOpt.dataset.minTenor || 1);
          const maxT = Number(currentOpt.dataset.maxTenor || 120);
          if (val < minT || val > maxT) {
            for (let i = 0; i < productSelect.options.length; i++) {
              const candidate = productSelect.options[i];
              if (
                candidate.dataset.name === curName &&
                val >= Number(candidate.dataset.minTenor) &&
                val <= Number(candidate.dataset.maxTenor)
              ) {
                productSelect.selectedIndex = i;
                if (rateInput) rateInput.value = candidate.dataset.rate;
                tenorInput.min = candidate.dataset.minTenor;
                tenorInput.max = candidate.dataset.maxTenor;
                if (hintEl) {
                  hintEl.textContent = `Ketentuan Produk: Tenor ${candidate.dataset.minTenor}-${candidate.dataset.maxTenor} bulan | Bunga ${String(candidate.dataset.rate).replace(".", ",")}% per bulan (Flat) | Plafon ${formatRp(Number(candidate.dataset.minAmount))} s/d ${formatRp(Number(candidate.dataset.maxAmount))} | Biaya Admin ${String(candidate.dataset.adminFee).replace(".", ",")}%`;
                }
                break;
              }
            }
          }
        }
        updateSimulation();
      });
    }

    if (amountInput) {
      amountInput.addEventListener("input", updateSimulation);
    }

    syncProductHints(true);
  }

  // Auto-isi nominal default saat memilih Master Jenis Simpanan
  const savingsSelect = document.getElementById("savings_type");
  if (savingsSelect) {
    savingsSelect.addEventListener("change", () => {
      const opt = savingsSelect.options[savingsSelect.selectedIndex];
      const amountInput = document.getElementById("deposit_amount");
      if (opt && opt.dataset.defaultAmount && Number(opt.dataset.defaultAmount) > 0 && amountInput && !amountInput.value) {
        amountInput.value = formatRibuanId(Number(opt.dataset.defaultAmount));
      }
    });
  }

  const paymentMethod = document.getElementById("payment_method");
  const paymentProof = document.getElementById("proof_file");
  if (paymentMethod && paymentProof) {
    const updateProofRequirement = () => {
      paymentProof.required = paymentMethod.value === "transfer";
    };

    paymentMethod.addEventListener("change", updateProofRequirement);
    updateProofRequirement();
  }

  // Logika Drawer Sidebar Mobile (<= 960px)
  const sidebarToggle = document.getElementById("sidebar-toggle");
  const openSidebarTriggers = document.querySelectorAll("[data-open-sidebar]");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");
  const sidebarClose = document.getElementById("sidebar-close");
  const sidebarNavLinks = document.querySelectorAll(".sidebar-nav a");

  const setSidebarOpen = (isOpen) => {
    const open = Boolean(isOpen);
    document.body.classList.toggle("sidebar-open", open);
    if (sidebarToggle) {
      sidebarToggle.setAttribute("aria-expanded", String(open));
    }
    openSidebarTriggers.forEach((btn) => {
      btn.setAttribute("aria-expanded", String(open));
    });
    if (sidebarBackdrop) {
      sidebarBackdrop.setAttribute("aria-hidden", String(!open));
    }
  };

  const toggleSidebar = () => {
    setSidebarOpen(!document.body.classList.contains("sidebar-open"));
  };

  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", toggleSidebar);
  }

  openSidebarTriggers.forEach((btn) => {
    btn.addEventListener("click", toggleSidebar);
  });

  if (sidebarBackdrop) {
    sidebarBackdrop.addEventListener("click", () => setSidebarOpen(false));
  }

  if (sidebarClose) {
    sidebarClose.addEventListener("click", () => setSidebarOpen(false));
  }

  document.addEventListener("keydown", (evt) => {
    if (evt.key === "Escape" && document.body.classList.contains("sidebar-open")) {
      setSidebarOpen(false);
    }
  });

  sidebarNavLinks.forEach((link) => {
    link.addEventListener("click", () => {
      if (window.innerWidth <= 960) {
        setSidebarOpen(false);
      }
    });
  });

  window.addEventListener("resize", () => {
    if (window.innerWidth > 960 && document.body.classList.contains("sidebar-open")) {
      setSidebarOpen(false);
    }
  });

  // Transformasi Tabel Responsif Otomatis (.data-table -> .has-mobile-cards + data-label)
  document.querySelectorAll("table.data-table").forEach((table) => {
    const headerCells = Array.from(table.querySelectorAll("thead th"));
    if (headerCells.length === 0) return;

    table.classList.add("has-mobile-cards");
    const labels = headerCells.map((th) => {
      const text = (th.textContent || "").replace(/\s+/g, " ").trim();
      return text || "Aksi";
    });

    table.querySelectorAll("tbody tr").forEach((row) => {
      const cells = Array.from(row.children).filter((el) => el.tagName === "TD");
      cells.forEach((td, idx) => {
        if (td.classList.contains("empty-cell") || td.hasAttribute("colspan")) {
          return;
        }
        if (!td.getAttribute("data-label")) {
          td.setAttribute("data-label", labels[idx] || "Aksi");
        }
      });
    });
  });

  // Dukungan Kartu Lipat/Buka Khusus Mobile (.mobile-collapsible / .card[data-mobile-collapsible] pada <= 640px)
  const collapsibleCards = document.querySelectorAll(".card[data-mobile-collapsible], .card.mobile-collapsible");
  if (collapsibleCards.length > 0) {
    const mqMobile = window.matchMedia("(max-width: 640px)");
    const chevronDownSvg =
      '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"></polyline></svg>';
    const chevronUpSvg =
      '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="18 15 12 9 6 15"></polyline></svg>';

    const controllers = [];

    collapsibleCards.forEach((card) => {
      const header = card.querySelector(".card-header");
      if (!header) return;

      card.classList.add("mobile-collapsible");

      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "collapse-toggle-btn no-print";

      const defaultCollapsed = card.getAttribute("data-collapsed-default") === "true";
      let mobileCollapsedState = defaultCollapsed;

      const renderToggleBtn = (collapsed) => {
        toggleBtn.setAttribute("aria-expanded", String(!collapsed));
        toggleBtn.innerHTML = collapsed
          ? `<span>Buka</span> ${chevronDownSvg}`
          : `<span>Lipat</span> ${chevronUpSvg}`;
      };

      const applyStateForViewport = (isMobile) => {
        if (isMobile) {
          toggleBtn.hidden = false;
          toggleBtn.style.removeProperty("display");
          card.classList.toggle("is-collapsed", mobileCollapsedState);
          renderToggleBtn(mobileCollapsedState);
        } else {
          card.classList.remove("is-collapsed");
          toggleBtn.hidden = true;
          toggleBtn.style.display = "none";
          renderToggleBtn(false);
        }
      };

      toggleBtn.addEventListener("click", () => {
        mobileCollapsedState = !card.classList.contains("is-collapsed");
        card.classList.toggle("is-collapsed", mobileCollapsedState);
        renderToggleBtn(mobileCollapsedState);
      });

      header.appendChild(toggleBtn);
      controllers.push(applyStateForViewport);
      applyStateForViewport(mqMobile.matches);
    });

    const onViewportChange = (e) => {
      const isMobile = typeof e.matches === "boolean" ? e.matches : window.innerWidth <= 640;
      controllers.forEach((sync) => sync(isMobile));
    };

    if (typeof mqMobile.addEventListener === "function") {
      mqMobile.addEventListener("change", onViewportChange);
    } else if (typeof mqMobile.addListener === "function") {
      mqMobile.addListener(onViewportChange);
    }
  }
});
