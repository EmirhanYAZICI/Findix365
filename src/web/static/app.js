/* Findix24 Local ERP & CRM Workstation SPA — Clean English UI */
(function () {
  "use strict";

  const state = {
    view: "dashboard",
    subTab: "",
    hubCat: "crm",
    crmMode: "kanban",
    crmStageFilter: "All",
    crmGroupFilter: "All",
    mapStageFilter: "All",
    crmSortKey: "score",
    crmSortDir: -1,
    selectedLeads: new Set(),
    drawerLead: null,
    bootstrap: null,
    scrapePollTimer: null,
    queuePollTimer: null,
    competitorPollTimer: null,
    chatHistory: [],
    loadedChatUrl: "",
    mailPreviewHtml: "",
    authMode: "login",
    lastCompareData: null,
    lastSeoData: null,
    lastGeoData: null,
    lastDomainData: null,
    lastTrafficData: null,
    lastTrendsData: null,
    logoCacheKey: "",
    logoVersion: 1,
    searchTimer: null,
    teamChannel: "general",
    teamPollTimer: null,
    lastTeamHealth: null,
    invTab: "stock",
    lastTrendyolDryRun: null,
    lastPeopleIntel: null,
    intTier: "all",
    tourIndex: 0,
    tourActive: false,
    settingsTab: "company",
    lastLogoStats: null,
    lastPerfStats: null,
    lastOptimizeRes: null,
    erpTab: "overview",
    erpData: null,
  };

  function tr(key, fallback) {
    if (window.FindixI18n && typeof window.FindixI18n.t === "function") {
      return window.FindixI18n.t(key, fallback);
    }
    return fallback != null ? fallback : key;
  }

  function currentLang() {
    return window.FindixI18n ? window.FindixI18n.getLang() : "tr";
  }

  function formatUsd(val) {
    const n = Number(val || 0);
    if (!Number.isFinite(n)) return "$0";
    return "$" + n.toLocaleString(currentLang() === "tr" ? "tr-TR" : "en-US", { maximumFractionDigits: 0 });
  }

  const NAV_GROUPS = [
    {
      labelKey: "grp_workspace",
      label: "WORKSPACE",
      items: [
        { id: "dashboard", titleKey: "nav_dashboard", title: "Overview", badgeKey: "" },
        { id: "hub", titleKey: "nav_hub", title: "Tool Hub", badgeKey: "" },
        { id: "team", titleKey: "nav_team", title: "Team Chat", badgeKey: "" },
        { id: "inventory", titleKey: "nav_inventory", title: "Inventory & Sync", badgeKey: "" },
        { id: "crm", titleKey: "nav_crm", title: "CRM Pipeline", badgeKey: "leads" },
        { id: "quotes", titleKey: "nav_quotes", title: "Quotes", badgeKey: "" },
        { id: "erp", titleKey: "nav_erp", title: "ERP Suite", badgeKey: "" },
        { id: "tasks", titleKey: "nav_tasks", title: "Tasks", badgeKey: "tasks" },
      ],
    },
    {
      labelKey: "grp_discovery",
      label: "DISCOVERY & MAP",
      items: [
        { id: "scrape", titleKey: "nav_scrape", title: "Lead Discovery", badgeKey: "" },
        { id: "map", titleKey: "nav_map", title: "3D Territory Map", badgeKey: "" },
      ],
    },
    {
      labelKey: "grp_outreach",
      label: "OUTREACH",
      items: [
        { id: "mail", titleKey: "nav_mail", title: "Mail Studio", badgeKey: "" },
        { id: "queue", titleKey: "nav_queue", title: "Outbox & IMAP", badgeKey: "queue" },
      ],
    },
    {
      labelKey: "grp_intelligence",
      label: "INTELLIGENCE",
      items: [
        { id: "seo", titleKey: "nav_seo", title: "SEO & GEO Lab", badgeKey: "" },
        { id: "compare", titleKey: "nav_compare", title: "Company Compare", badgeKey: "" },
        { id: "domain", titleKey: "nav_domain", title: "Domain & Traffic", badgeKey: "" },
        { id: "competitors", titleKey: "nav_competitors", title: "Regional Audit", badgeKey: "" },
        { id: "chat", titleKey: "nav_chat", title: "AI Site Chat", badgeKey: "" },
      ],
    },
    {
      labelKey: "grp_system",
      label: "SYSTEM",
      items: [
        { id: "integrations", titleKey: "nav_integrations", title: "Integrations", badgeKey: "" },
        { id: "settings", titleKey: "nav_settings", title: "Settings", badgeKey: "" },
      ],
    },
  ];

  const VIEW_SUBTABS = {
    dashboard: [
      { id: "overview", labelKey: "sub_summary", label: "Executive Summary", target: "dashboard" },
      { id: "team", labelKey: "sub_team", label: "Team Chat", target: "team" },
      { id: "crm", labelKey: "sub_crm", label: "CRM Pipeline", target: "crm" },
      { id: "tasks", labelKey: "sub_tasks", label: "Follow-Up Tasks", target: "tasks" },
    ],
    team: [
      { id: "team", labelKey: "sub_channels_dispatch", label: "Channels & Dispatch", target: "team" },
      { id: "tasks", labelKey: "sub_tasks", label: "Follow-Up Tasks", target: "tasks" },
      { id: "crm", labelKey: "sub_crm", label: "CRM Pipeline", target: "crm" },
    ],
    inventory: [
      { id: "stock", labelKey: "sub_inv_stock", label: "Stock & Custom Fields", action: () => setInvTab("stock") },
      { id: "channels", labelKey: "sub_inv_channels", label: "Websites & Trendyol", action: () => setInvTab("channels") },
      { id: "logo", labelKey: "sub_inv_logo", label: "Logo ERP Bridge", action: () => setInvTab("logo") },
      { id: "ledger", labelKey: "sub_inv_ledger", label: "Movement Ledger", action: () => setInvTab("ledger") },
    ],
    crm: [
      { id: "kanban", labelKey: "sub_kanban", label: "Kanban Board", action: () => setCrmMode("kanban") },
      { id: "table", labelKey: "sub_list", label: "List View", action: () => setCrmMode("table") },
      { id: "queue", labelKey: "sub_queue", label: "Outbox Queue", target: "queue" },
    ],
    mail: [
      { id: "composer", labelKey: "sub_composer", label: "Campaign Studio", target: "mail" },
      { id: "queue", labelKey: "sub_drip", label: "Drip Queue & IMAP", target: "queue" },
    ],
    seo: [
      { id: "seo", labelKey: "sub_seo", label: "SEO & GEO Audit", target: "seo" },
      { id: "compare", labelKey: "sub_compare", label: "Company Compare", target: "compare" },
      { id: "domain", labelKey: "sub_domain", label: "Domain & Traffic", target: "domain" },
      { id: "competitors", labelKey: "sub_competitors", label: "Regional Competitors", target: "competitors" },
      { id: "chat", labelKey: "sub_chat", label: "AI Site Chat", target: "chat" },
    ],
    compare: [
      { id: "seo", labelKey: "sub_seo", label: "SEO & GEO Audit", target: "seo" },
      { id: "compare", labelKey: "sub_compare", label: "Company Compare", target: "compare" },
      { id: "domain", labelKey: "sub_domain", label: "Domain & Traffic", target: "domain" },
      { id: "competitors", labelKey: "sub_competitors", label: "Regional Competitors", target: "competitors" },
    ],
    domain: [
      { id: "seo", labelKey: "sub_seo", label: "SEO & GEO Audit", target: "seo" },
      { id: "compare", labelKey: "sub_compare", label: "Company Compare", target: "compare" },
      { id: "domain", labelKey: "sub_domain", label: "Domain & Traffic", target: "domain" },
      { id: "competitors", labelKey: "sub_competitors", label: "Regional Competitors", target: "competitors" },
    ],
    competitors: [
      { id: "seo", labelKey: "sub_seo", label: "SEO & GEO Audit", target: "seo" },
      { id: "compare", labelKey: "sub_compare", label: "Company Compare", target: "compare" },
      { id: "domain", labelKey: "sub_domain", label: "Domain & Traffic", target: "domain" },
      { id: "competitors", labelKey: "sub_competitors", label: "Regional Competitors", target: "competitors" },
    ],
  };

  const HUB_CATEGORIES = [
    {
      id: "crm",
      title: "CRM & Pipeline",
      desc: "Organize prospects, qualify scores, track timelines, and manage follow-up tasks locally.",
      color: "#0e4a9e",
      tools: [
        { title: "Kanban & Pipeline Board", desc: "Move accounts smoothly from New to Won with instant SQLite persistence.", view: "crm" },
        { title: "Customizable Stock & Sync", desc: "Manage multi-channel SKUs, Logo ERP XML/REST, Trendyol stock, and website webhooks.", view: "inventory" },
        { title: "Team Chat & WA Dispatch", desc: "Coordinate employees, auto-group teams, and send tasks straight to WhatsApp groups.", view: "team" },
        { title: "Follow-Up Task Manager", desc: "Track scheduled calls, deadlines, and priority outreach actions.", view: "tasks" },
        { title: "Executive Overview", desc: "Review pipeline counts, score tiers, and recent outbound activity.", view: "dashboard" },
        { title: "3D OpenFreeMap Territory", desc: "Inspect lead clusters on vector terrain and build shortest field routes.", view: "map" },
      ],
    },
    {
      id: "discovery",
      title: "Discovery & Mapping",
      desc: "Collect verified local business prospects and inspect geographic territories without paid map keys.",
      color: "#08306b",
      tools: [
        { title: "Google Maps Scraper", desc: "Discover prospects by niche and city with website email crawling.", view: "scrape" },
        { title: "OpenStreetMap Discovery", desc: "Run zero-key Overpass & Nominatim area queries by bounding box.", view: "scrape" },
        { title: "OpenFreeMap 3D Viewer", desc: "Switch Liberty, Positron, Dark, Bright, and Fiord styles cleanly.", view: "map" },
        { title: "Regional Competitor Map", desc: "Audit nearby businesses in the target city and export a PDF brief.", view: "competitors" },
      ],
    },
    {
      id: "outreach",
      title: "Email & Deliverability",
      desc: "Compose spintax B2B proposals, check DNS SPF/DMARC health, and monitor IMAP bounces.",
      color: "#059669",
      tools: [
        { title: "Mail Studio", desc: "Preview Clean Logo, Plain Text, and Newsletter HTML layouts live.", view: "mail" },
        { title: "Anti-Spam Outbox Queue", desc: "Human-paced SMTP drip queue with daily limits and 7-day cooldown.", view: "queue" },
        { title: "Manual Handoff & .EML", desc: "Inspect and export RFC-822 drafts for your local mail client.", view: "queue" },
        { title: "IMAP Reply & Bounce Sync", desc: "Auto-detect bounced domains and incoming prospect replies.", view: "queue" },
      ],
    },
    {
      id: "intelligence",
      title: "SEO, GEO & AI Lab",
      desc: "Benchmark domain authority, AI-citation readiness, traffic sources, and market strategy.",
      color: "#1251b5",
      tools: [
        { title: "SEO & GEO Readiness Audit", desc: "Score Schema markup, llms.txt, structure, and trust signals.", view: "seo" },
        { title: "Side-by-Side Compare", desc: "Benchmark two websites head-to-head for speed, GEO, and SERP.", view: "compare" },
        { title: "Domain Age & Authority", desc: "Inspect Wayback age, CommonCrawl footprint, OpenPageRank, and CMS.", view: "domain" },
        { title: "AI Site Assistant", desc: "Load any public landing page and interrogate its offer with OpenRouter.", view: "chat" },
      ],
    },
  ];

  function $(id) {
    return document.getElementById(id);
  }

  function esc(val) {
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeExternalUrl(rawUrl) {
    const s = String(rawUrl == null ? "" : rawUrl).trim();
    return /^https?:\/\//i.test(s) ? s : "";
  }

  function replaceCompanyTokens(text, companyName) {
    const cname = String(companyName || "Our Team");
    return String(text == null ? "" : text)
      .replace(/\{\{COMPANY_NAME\}\}/g, cname)
      .replace(/\{COMPANY_NAME\}/g, cname);
  }

  function formatTemplateBody(tpl, companyName) {
    if (!tpl) return "";
    const introTxt = replaceCompanyTokens(tpl.intro || "", companyName);
    const bulletsTxt = (tpl.bullets || []).map((b) => "- " + replaceCompanyTokens(b, companyName)).join("\n");
    const closingTxt = replaceCompanyTokens(tpl.closing || "", companyName);
    return [introTxt, bulletsTxt, closingTxt].filter(Boolean).join("\n\n").trim();
  }

  function navSvg(id) {
    const map = {
      dashboard: '<rect x="3" y="3" width="7" height="9"></rect><rect x="14" y="3" width="7" height="5"></rect><rect x="14" y="12" width="7" height="9"></rect><rect x="3" y="16" width="7" height="5"></rect>',
      hub: '<circle cx="12" cy="12" r="3"></circle><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4"></path>',
      crm: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path>',
      quotes: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="8" y1="13" x2="16" y2="13"></line><line x1="8" y1="17" x2="13" y2="17"></line>',
      erp: '<rect x="2" y="3" width="20" height="6" rx="1"></rect><rect x="2" y="13" width="9" height="8" rx="1"></rect><rect x="13" y="13" width="9" height="8" rx="1"></rect>',
      tasks: '<polyline points="9 11 12 14 22 4"></polyline><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path>',
      scrape: '<circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line>',
      map: '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"></polygon>',
      mail: '<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path><polyline points="22,6 12,13 2,6"></polyline>',
      queue: '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline>',
      seo: '<path d="M12 20V10M18 20V4M6 20v-4"></path>',
      compare: '<rect x="3" y="3" width="8" height="18"></rect><rect x="13" y="3" width="8" height="18"></rect>',
      domain: '<circle cx="12" cy="12" r="10"></circle><line x1="2" y1="12" x2="22" y2="12"></line>',
      competitors: '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle>',
      chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>',
      team: '<path d="M17 11a4 4 0 0 0-8 0"></path><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>',
      inventory: '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path><polyline points="3.27 6.96 12 12.01 20.73 6.96"></polyline><line x1="12" y1="22.08" x2="12" y2="12"></line>',
      integrations: '<path d="M12 22v-5"></path><path d="M9 8V2"></path><path d="M15 8V2"></path><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"></path>',
      settings: '<circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>',
    };
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${map[id] || map.dashboard}</svg>`;
  }

  function showToast(msg, variant) {
    const stack = $("toastStack");
    if (!stack) return;
    let level = "info";
    if (variant === true || variant === "error") level = "error";
    else if (variant === "success") level = "success";

    const iconMap = {
      success: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><polyline points="20 6 9 17 4 12"></polyline></svg>',
      error: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>',
      info: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>',
    };

    const toast = document.createElement("div");
    toast.className = `bx-toast toast-${level}`;
    toast.setAttribute("role", level === "error" ? "alert" : "status");
    toast.innerHTML = `
      <span class="toast-badge" aria-hidden="true">${iconMap[level]}</span>
      <span class="toast-msg">${esc(msg)}</span>
      <button type="button" class="toast-close" aria-label="Dismiss notification">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
      </button>
    `;
    toast.querySelector(".toast-close").onclick = () => toast.remove();
    stack.appendChild(toast);
    while (stack.children.length > 4) {
      stack.firstElementChild.remove();
    }
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, 4200);
  }

  async function apiGet(url) {
    const res = await fetch(url, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || data.message || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || data.message || `HTTP ${res.status}`);
    return data;
  }

  function activeProfile() {
    const bs = state.bootstrap || {};
    return (bs.profiles || {})[bs.active_company] || {};
  }

  function defaultSiteDomain() {
    const raw = (activeProfile().website || "").trim();
    if (!raw) return "https://example.com";
    return raw.startsWith("http") ? raw : `https://${raw}`;
  }

  const STAGE_TR = {
    "New": "Yeni",
    "Interested": "İlgili",
    "In Discussion": "Görüşmede",
    "Proposal Sent": "Teklif Gönderildi",
    "Follow-Up": "Takip",
    "Won": "Kazanıldı",
    "Lost": "Kaybedildi",
  };
  function stageLabel(stage) {
    const s = stage || "New";
    return currentLang() === "tr" ? (STAGE_TR[s] || s) : s;
  }

  function scoreBadge(score) {
    const n = Number(score || 0);
    const isTr = currentLang() === "tr";
    if (n >= 70) return `<span class="badge badge-hot">${isTr ? "Sıcak" : "Hot"} (${n})</span>`;
    if (n >= 40) return `<span class="badge badge-info">${isTr ? "Ilık" : "Warm"} (${n})</span>`;
    return `<span class="badge badge-muted">${isTr ? "Soğuk" : "Cold"} (${n})</span>`;
  }

  function stageBadge(stage) {
    const colors = (state.bootstrap && state.bootstrap.stage_colors) || {};
    const color = colors[stage] || "#6b7d96";
    return `<span class="badge" style="color:${color}">${esc(stageLabel(stage))}</span>`;
  }

  function filteredLeads() {
    const q = ($("globalSearch").value || "").trim().toLowerCase();
    const leads = (state.bootstrap && state.bootstrap.leads) || [];
    return leads.filter((l) => {
      if (!q) return true;
      return (
        (l.business_name || "").toLowerCase().includes(q) ||
        (l.email || "").toLowerCase().includes(q) ||
        (l.website || "").toLowerCase().includes(q) ||
        (l.address || "").toLowerCase().includes(q) ||
        (l.stage || "").toLowerCase().includes(q)
      );
    });
  }

  function applyStaticI18n() {
    const lang = currentLang();
    if (document.documentElement) document.documentElement.lang = lang;
    const isTr = lang === "tr";
    const btnTr = $("btnLangTr");
    const btnEn = $("btnLangEn");
    if (btnTr) btnTr.classList.toggle("active", isTr);
    if (btnEn) btnEn.classList.toggle("active", !isTr);
    if ($("newLeadTitle")) $("newLeadTitle").textContent = isTr ? "Yeni CRM Kaydı Ekle" : "Add CRM Lead";
    if ($("btnCancelNewLead")) $("btnCancelNewLead").textContent = isTr ? "Vazgeç" : "Cancel";
    if ($("btnCloseDrawer")) $("btnCloseDrawer").textContent = isTr ? "Kapat" : "Close";
    if ($("authDialogTitle")) $("authDialogTitle").textContent = isTr ? "Yerel Kullanıcı Girişi" : "Local Workspace Operator";
    if ($("authDialogSub")) $("authDialogSub").textContent = isTr ? "Yerel SQLite kullanıcı hesabıyla giriş yapın veya yeni kullanıcı ekleyin." : "Sign in or register a local SQLite operator account.";
    if ($("authTabLogin")) $("authTabLogin").textContent = isTr ? "Giriş Yap" : "Sign In";
    if ($("authTabRegister")) $("authTabRegister").textContent = isTr ? "Kullanıcı Oluştur" : "Create Operator";
    if ($("btnCloseAuth")) $("btnCloseAuth").textContent = isTr ? "Kapat" : "Close";

    if ($("btnStartTour")) $("btnStartTour").textContent = tr("btn_tour", "Tour");
    if ($("btnOpenHub")) $("btnOpenHub").textContent = tr("btn_tool_hub", "Tool Hub");
    if ($("btnQuickNewLead")) $("btnQuickNewLead").textContent = tr("btn_new_lead", "+ New Lead");
    if ($("btnOpenSettings")) $("btnOpenSettings").textContent = tr("btn_settings", "Settings");
    if ($("globalSearch")) $("globalSearch").placeholder = tr("search_placeholder", "Search leads, emails, domains...");
    if ($("sbBtnRefresh")) $("sbBtnRefresh").textContent = tr("sb_sync", "Sync");
    if ($("sbBtnQueue")) $("sbBtnQueue").textContent = tr("sb_outbox", "Outbox Queue");
    if ($("sbBtnCompare")) $("sbBtnCompare").textContent = tr("sb_compare", "Compare Sites");
    if ($("sbBtnMap")) $("sbBtnMap").textContent = tr("sb_map", "3D Map");
    const subEl = document.querySelector(".bx-brand-sub");
    if (subEl) subEl.textContent = tr("app_subtitle", "Local B2B Workstation");
    const mapSpan = document.querySelector("#btnNavOpenMap span");
    if (mapSpan) mapSpan.textContent = tr("btn_map_shortcut", "OpenFreeMap 3D");
    if ($("btnFullscreen")) {
      const isFull = Boolean(document.fullscreenElement) || $("appShell").classList.contains("fx-focus-fullscreen");
      $("btnFullscreen").title = isFull ? tr("btn_exit_fullscreen", "Exit Fullscreen") : tr("btn_fullscreen", "Fullscreen");
    }
    if ($("tourBackBtn")) $("tourBackBtn").textContent = tr("tour_back", "Back");
    if ($("tourSkipBtn")) $("tourSkipBtn").textContent = tr("tour_skip", "Skip Tour");
  }

  function applyPerfPrefs() {
    const prefs = (state.bootstrap && state.bootstrap.ui_prefs && state.bootstrap.ui_prefs.perf_prefs) || {};
    document.body.classList.toggle("fx-compact", Boolean(prefs.compact_tables));
    document.body.classList.toggle("fx-no-anim", Boolean(prefs.disable_animations || prefs.low_memory_mode));
    if (prefs.low_memory_mode && state.chatHistory.length > 20) {
      state.chatHistory = state.chatHistory.slice(-20);
    }
  }

  function updateChrome() {
    applyStaticI18n();
    applyPerfPrefs();
    const bs = state.bootstrap;
    if (!bs) return;
    const auth = bs.auth || {};
    const opBtn = $("btnOperator");
    if (opBtn) {
      if (auth.signed_in_user) {
        opBtn.textContent = auth.signed_in_user.display_name || auth.signed_in_user.username;
      } else {
        opBtn.textContent = auth.auth_required ? tr("btn_sign_in", "Sign In") : tr("btn_operators", "Operators");
      }
    }
    if (auth.auth_required && !auth.authenticated) {
      $("sbCompany").textContent = "Locked Workspace";
      $("sbLeads").textContent = "Sign in required";
      $("sbQueue").textContent = "Local Auth";
      $("sbImap").textContent = "Protected";
      return;
    }

    const comp = bs.active_company || "Acme Group";
    const prof = activeProfile();
    const logoKey = `${comp}:${state.logoVersion}`;
    if (state.logoCacheKey !== logoKey) {
      state.logoCacheKey = logoKey;
      const logoSrc = `/api/company-logo?company=${encodeURIComponent(comp)}&v=${state.logoVersion}`;
      if ($("topbarLogo")) $("topbarLogo").src = logoSrc;
      if ($("sidebarLogo")) $("sidebarLogo").src = logoSrc;
    }
    if ($("sidebarCompanyName")) $("sidebarCompanyName").textContent = prof.display_name || comp;
    $("sbCompany").textContent = prof.display_name || comp;
    $("sbBrandDot").style.background = prof.color || "#22c55e";

    const sel = $("companySwitch");
    sel.innerHTML = Object.keys(bs.profiles || {})
      .map((name) => `<option value="${esc(name)}" ${name === comp ? "selected" : ""}>${esc(name)}</option>`)
      .join("");

    const stageSel = $("nlStage");
    stageSel.innerHTML = (bs.stages || [])
      .map((s) => `<option value="${esc(s)}">${esc(s)}</option>`)
      .join("");

    const qs = bs.queue_status || {};
    const qCounts = qs.counts || {};
    $("sbLeads").textContent = `${(bs.leads || []).length} ${tr("sb_leads_suffix", "leads")}`;
    $("sbQueue").textContent = `${tr("sb_queue_prefix", "Queue")}: ${qCounts.pending || 0} ${tr("sb_pending", "pending")}`;
    const im = bs.imap_status || {};
    $("sbImap").textContent = im.auto_polling ? tr("sb_imap_auto", "IMAP: Auto") : `IMAP: ${im.bounces_marked || 0} ${tr("sb_imap_bounces", "bounces")}`;

    renderSidebar();
    renderSubnav();
  }

  function renderSidebar() {
    const bs = state.bootstrap || {};
    const counts = {
      leads: (bs.leads || []).length,
      tasks: bs.open_task_count || 0,
      queue: (bs.queue_status && bs.queue_status.counts && bs.queue_status.counts.pending) || 0,
    };
    const html = NAV_GROUPS.map((g) => {
      const itemsHtml = g.items
        .map((it) => {
          const active = state.view === it.id ? "active" : "";
          const badgeVal = it.badgeKey ? counts[it.badgeKey] || 0 : 0;
          const badgeHtml = it.badgeKey && badgeVal > 0 ? `<span class="bx-nav-badge">${badgeVal}</span>` : "";
          const labelTxt = it.titleKey ? tr(it.titleKey, it.title) : it.title;
          return `<button type="button" class="bx-nav-item ${active}" data-nav="${it.id}" title="${esc(labelTxt)}">
            <span class="nav-ic">${navSvg(it.id)}</span>
            <span>${esc(labelTxt)}</span>
            ${badgeHtml}
          </button>`;
        })
        .join("");
      const gLabel = g.labelKey ? tr(g.labelKey, g.label) : g.label;
      return `<div class="bx-nav-group-label">${esc(gLabel)}</div>${itemsHtml}`;
    }).join("");

    const nav = $("sidebarNav");
    nav.innerHTML = html;
    nav.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => navigate(btn.dataset.nav));
    });
  }

  function renderSubnav() {
    const item = NAV_GROUPS.flatMap((g) => g.items).find((i) => i.id === state.view);
    $("topPageTitle").textContent = item ? (item.titleKey ? tr(item.titleKey, item.title) : item.title) : tr("nav_dashboard", "Workspace");

    const tabs = VIEW_SUBTABS[state.view] || [];
    const subNav = $("fxSubNav");
    const tabsBox = $("fxSubNavTabs");
    if (!tabs.length) {
      subNav.style.display = "none";
      if (tabsBox) tabsBox.innerHTML = "";
      return;
    }
    subNav.style.display = "flex";
    tabsBox.innerHTML = tabs
      .map((t, idx) => {
        const isActive =
          (state.view === "crm" && t.id === state.crmMode) ||
          (state.view === "inventory" && t.id === state.invTab) ||
          (t.target && t.target === state.view) ||
          (!t.target && !t.action && idx === 0);
        const tabLabel = t.labelKey ? tr(t.labelKey, t.label) : t.label;
        return `<button type="button" class="fx-subtab ${isActive ? "active" : ""}" data-tab-idx="${idx}">${esc(tabLabel)}</button>`;
      })
      .join("");
    tabsBox.querySelectorAll(".fx-subtab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = tabs[Number(btn.dataset.tabIdx)];
        if (t.action) t.action();
        else if (t.target) navigate(t.target);
      });
    });
  }

  function setCrmMode(mode) {
    state.crmMode = mode;
    renderSubnav();
    renderView();
  }

  function setInvTab(tab) {
    state.invTab = tab;
    renderSubnav();
    renderView();
  }

  function navigate(viewId) {
    state.view = viewId;
    if (viewId !== "team" && state.teamPollTimer) {
      clearInterval(state.teamPollTimer);
      state.teamPollTimer = null;
    }
    renderSidebar();
    renderSubnav();
    renderView();
  }

  function renderView() {
    const root = $("viewRoot");
    if (!state.bootstrap) {
      root.innerHTML = `<div class="card"><p>Loading workstation...</p></div>`;
      return;
    }
    const auth = state.bootstrap.auth || {};
    if (auth.auth_required && !auth.authenticated) {
      root.innerHTML = `
        <div class="card" style="max-width:460px;margin:48px auto;text-align:center">
          <h2 class="card-title">Workspace Login Required</h2>
          <p class="status-note">Local operator authentication is enabled for this Findix 24 database. Sign in to view leads, pipelines, and mail tools.</p>
          <button id="lockedSignInBtn" class="btn btn-primary" type="button" style="margin-top:12px">Open Operator Sign In</button>
        </div>
      `;
      $("lockedSignInBtn").onclick = () => openAuthModal("login", true);
      return;
    }
    const views = {
      dashboard: renderDashboard,
      hub: renderHub,
      team: renderTeam,
      inventory: renderInventory,
      crm: renderCrm,
      quotes: renderQuotes,
      erp: renderErp,
      tasks: renderTasks,
      scrape: renderScrape,
      map: renderMap,
      mail: renderMail,
      queue: renderQueue,
      seo: renderSeo,
      compare: renderCompare,
      domain: renderDomain,
      competitors: renderCompetitors,
      chat: renderChat,
      integrations: renderIntegrations,
      settings: renderSettings,
    };
    (views[state.view] || renderDashboard)(root);
  }

  // ── 1. Dashboard ────────────────────────────────────────────
  function renderDashboard(root) {
    const bs = state.bootstrap;
    const leads = filteredLeads();
    const hotCount = leads.filter((l) => Number(l.score || 0) >= 70).length;
    const emailReady = leads.filter((l) => (l.email || "").trim()).length;
    const qCounts = (bs.queue_status && bs.queue_status.counts) || {};
    const openTasks = (bs.tasks || []).filter((t) => t.status !== "Completed");

    const stageCounts = (bs.stages || []).map((st) => ({
      stage: st,
      count: leads.filter((l) => (l.stage || "New") === st).length,
      color: (bs.stage_colors || {})[st] || "#64748b",
    }));
    const maxCount = Math.max(1, ...stageCounts.map((s) => s.count));

    root.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">${esc(tr("kpi_total_leads", "Total Leads"))}</div>
          <div class="kpi-value">${leads.length}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">${esc(tr("kpi_hot_leads", "Hot Leads (70+)"))}</div>
          <div class="kpi-value">${hotCount}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">${esc(tr("kpi_verified_email", "With Verified Email"))}</div>
          <div class="kpi-value">${emailReady}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">${esc(tr("kpi_sent_today", "Sent Today"))}</div>
          <div class="kpi-value">${bs.sent_today || 0}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">${esc(tr("kpi_queued_outbox", "Queued Outbox"))}</div>
          <div class="kpi-value">${qCounts.pending || 0}</div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${esc(tr("dash_pipeline_dist", "Pipeline Stage Distribution"))}</h3>
            <button id="dashGoCrm" class="btn btn-secondary btn-sm" type="button">${esc(tr("dash_open_crm", "Open CRM Board"))}</button>
          </div>
          <div>
            ${stageCounts
              .map((s) => {
                const pct = Math.round((s.count / maxCount) * 100);
                return `<div class="meter-row">
                  <div class="meter-head"><span>${esc(stageLabel(s.stage))}</span><strong>${s.count}</strong></div>
                  <div class="meter-track"><div class="meter-fill" style="width:${pct}%;background:${s.color}"></div></div>
                </div>`;
              })
              .join("")}
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${esc(tr("dash_priority_tasks", "Priority Follow-Up Tasks"))}</h3>
            <div class="toolbar-row">
              <button id="dashGoTeam" class="btn btn-secondary btn-sm" type="button">${esc(tr("nav_team", "Team Chat"))}</button>
              <button id="dashGoTasks" class="btn btn-secondary btn-sm" type="button">${esc(tr("dash_manage_tasks", "Manage Tasks"))} (${openTasks.length})</button>
            </div>
          </div>
          ${
            openTasks.length
              ? `<div class="rec-list">${openTasks
                  .slice(0, 6)
                  .map(
                    (t) => `<div class="approval-item">
                      <div>
                        <div class="approval-title">${esc(t.title)}</div>
                        <div class="approval-meta">${esc(t.company || "General")} ${t.due_date ? "- Due " + esc(t.due_date) : ""}</div>
                      </div>
                      <span class="badge ${t.priority === "High" ? "badge-danger" : (t.priority === "Low" ? "badge-muted" : "badge-info")}">${esc(t.priority || "Normal")}</span>
                    </div>`
                  )
                  .join("")}</div>`
              : `<div class="empty-box">${esc(tr("dash_no_tasks", "No pending tasks."))}</div>`
          }
        </div>
      </div>

      <div class="card" style="margin-top:16px">
        <div class="card-head">
          <h3 class="card-title">${esc(tr("dash_top_prospects", "Top Qualified Prospects"))}</h3>
          <div class="toolbar-row">
            <button id="dashGoMail" class="btn btn-primary btn-sm" type="button">${esc(tr("dash_open_mail", "Open Mail Studio"))}</button>
            <button id="dashGoMap" class="btn btn-secondary btn-sm" type="button">${esc(tr("dash_open_map", "Open 3D Territory Map"))}</button>
          </div>
        </div>
        <div class="table-wrap">
          <table class="bx-table">
            <thead>
              <tr>
                <th>${esc(tr("th_business", "Business"))}</th>
                <th>${esc(tr("th_stage", "Stage"))}</th>
                <th>${esc(tr("th_score", "Score"))}</th>
                <th>${esc(tr("th_email", "Email"))}</th>
                <th>${esc(tr("th_website", "Website"))}</th>
                <th>${esc(tr("th_action", "Action"))}</th>
              </tr>
            </thead>
            <tbody>
              ${
                leads
                  .slice()
                  .sort((a, b) => (b.score || 0) - (a.score || 0))
                  .slice(0, 8)
                  .map(
                    (l) => `<tr>
                      <td><strong>${esc(l.business_name)}</strong></td>
                      <td>${stageBadge(l.stage)}</td>
                      <td>${scoreBadge(l.score)}</td>
                      <td>${esc(l.email || "-")}</td>
                      <td>${esc(l.website || "-")}</td>
                      <td><button type="button" class="btn btn-secondary btn-sm dash-open-lead" data-bname="${esc(l.business_name)}">${esc(tr("crm_inspect", "Inspect"))}</button></td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="6">${esc(tr("dash_empty_leads", "No leads found yet."))}</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    $("dashGoCrm").onclick = () => navigate("crm");
    $("dashGoTeam").onclick = () => navigate("team");
    $("dashGoTasks").onclick = () => navigate("tasks");
    $("dashGoMail").onclick = () => navigate("mail");
    $("dashGoMap").onclick = () => navigate("map");
    root.querySelectorAll(".dash-open-lead").forEach((b) => {
      b.onclick = () => openDrawer(b.dataset.bname);
    });
  }

  // ── 2. Mega-Menu Tool Hub ─────────────────────────────────
  function renderHub(root) {
    const activeCat = HUB_CATEGORIES.find((c) => c.id === state.hubCat) || HUB_CATEGORIES[0];
    root.innerHTML = `
      <div class="hub-shell">
        <div class="hub-cats">
          ${HUB_CATEGORIES.map(
            (cat) => `<button type="button" class="hub-cat-pill ${cat.id === activeCat.id ? "active" : ""}" data-hubcat="${cat.id}">
              <span class="hub-icon-tile" style="background:${cat.color}">${navSvg(cat.id === "crm" ? "crm" : cat.id === "discovery" ? "map" : cat.id === "outreach" ? "mail" : "seo")}</span>
              <span><strong>${esc(cat.title)}</strong></span>
              <span class="hub-chevron">&rsaquo;</span>
            </button>`
          ).join("")}
          <button type="button" id="hubSettingsBtn" class="hub-all-link">${currentLang() === "tr" ? "Ayarlar ve API Bağlantıları →" : "Settings &amp; API Connections &rarr;"}</button>
        </div>
        <div class="hub-detail">
          <div class="hub-detail-head">
            <span class="hub-icon-tile" style="background:${activeCat.color}">${navSvg(activeCat.id === "crm" ? "crm" : activeCat.id === "discovery" ? "map" : activeCat.id === "outreach" ? "mail" : "seo")}</span>
            <h2 class="hub-detail-title">${esc(activeCat.title)}</h2>
          </div>
          <p class="hub-detail-sub">${esc(activeCat.desc)}</p>
          <div class="hub-grid">
            ${activeCat.tools
              .map(
                (t, idx) => `<button type="button" class="hub-tile" data-tool-idx="${idx}">
                  <div class="hub-tile-title">${esc(t.title)}</div>
                  <div class="hub-tile-desc">${esc(t.desc)}</div>
                </button>`
              )
              .join("")}
          </div>
          <div class="hub-section-divider">
            <strong>Quick Shortcuts:</strong>
            <button type="button" id="hubQuickNew" class="btn btn-primary btn-sm">+ New Lead</button>
            <button type="button" id="hubQuickQueue" class="btn btn-secondary btn-sm">Inspect Outbox Queue</button>
            <button type="button" id="hubQuickCompare" class="btn btn-secondary btn-sm">Run Site Comparison</button>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll("[data-hubcat]").forEach((b) => {
      b.onclick = () => {
        state.hubCat = b.dataset.hubcat;
        renderHub(root);
      };
    });
    root.querySelectorAll("[data-tool-idx]").forEach((b) => {
      b.onclick = () => {
        const tool = activeCat.tools[Number(b.dataset.toolIdx)];
        if (tool.action) tool.action();
        else if (tool.view) navigate(tool.view);
      };
    });
    $("hubSettingsBtn").onclick = () => navigate("settings");
    $("hubQuickNew").onclick = () => $("btnQuickNewLead").click();
    $("hubQuickQueue").onclick = () => navigate("queue");
    $("hubQuickCompare").onclick = () => navigate("compare");
  }

  // ── 3. CRM Pipeline (Kanban + Table) ────────────────────────
  function renderCrm(root) {
    const bs = state.bootstrap;
    const all = filteredLeads();
    const selCount = state.selectedLeads.size;

    const groups = Array.from(new Set(all.map((l) => (l.group_name || "").trim()).filter(Boolean))).sort();
    const toolbar = `
      <div class="crm-toolbar">
        <div class="segmented">
          <button type="button" class="${state.crmMode === "kanban" ? "active" : ""}" id="crmModeKanban">${esc(tr("crm_kanban", "Kanban"))}</button>
          <button type="button" class="${state.crmMode === "table" ? "active" : ""}" id="crmModeTable">${esc(tr("crm_list", "List"))}</button>
        </div>
        <div class="toolbar-row">
          <select id="crmStageFilterSel" aria-label="Filter leads by stage">
            <option value="All">${esc(tr("crm_all_stages", "All Stages"))}</option>
            ${(bs.stages || []).map((s) => `<option value="${esc(s)}" ${state.crmStageFilter === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
          </select>
          <select id="crmGroupFilterSel" aria-label="Filter leads by group">
            <option value="All">${esc(tr("crm_all_groups", "All Groups"))}</option>
            ${groups.map((g) => `<option value="${esc(g)}" ${state.crmGroupFilter === g ? "selected" : ""}>${esc(g)}</option>`).join("")}
          </select>
          <button id="crmSelectGroupBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("crm_select_group", "Select Group"))}</button>
          <button id="crmAddBtn" class="btn btn-primary btn-sm" type="button">${esc(tr("btn_new_lead", "+ New Lead"))}</button>
          <div class="export-group" role="group" aria-label="Export options">
            <button id="crmExportXlsx" class="btn btn-secondary btn-sm" type="button">XLSX</button>
            <button id="crmExportCsv" class="btn btn-secondary btn-sm" type="button">CSV</button>
            <button id="crmExportVcf" class="btn btn-secondary btn-sm" type="button">vCard</button>
            <button id="crmExportJson" class="btn btn-secondary btn-sm" type="button">JSON</button>
            <button id="crmExportAds" class="btn btn-secondary btn-sm" type="button">Ads CSV</button>
            <button id="crmExportDb" class="btn btn-secondary btn-sm" type="button">DB Backup</button>
          </div>
        </div>
      </div>
      ${
        selCount > 0
          ? `<div class="bulk-bar">
              <span class="bulk-bar-info">${selCount} ${esc(tr("crm_selected_suffix", "lead(s) selected"))}</span>
              <div class="toolbar-row">
                <select id="bulkTargetStage">
                  ${(bs.stages || []).map((s) => `<option value="${esc(s)}">${esc(stageLabel(s))}</option>`).join("")}
                </select>
                <button id="bulkMoveBtn" class="btn btn-primary btn-sm" type="button">${esc(tr("crm_move_stage", "Move Stage"))}</button>
                <button id="bulkEnqueueBtn" class="btn btn-teal btn-sm" type="button">${esc(tr("crm_enqueue_mail", "Enqueue Mail"))}</button>
                <button id="bulkDeleteBtn" class="btn btn-danger btn-sm" type="button">${esc(tr("crm_delete", "Delete"))}</button>
                <button id="bulkClearSelBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("crm_clear", "Clear"))}</button>
              </div>
            </div>`
          : ""
      }
    `;

    const visible = all.filter(
      (l) =>
        (state.crmStageFilter === "All" || (l.stage || "New") === state.crmStageFilter) &&
        (state.crmGroupFilter === "All" || (l.group_name || "").trim() === state.crmGroupFilter)
    );

    if (state.crmMode === "kanban") {
      const stages = state.crmStageFilter === "All" ? bs.stages || [] : [state.crmStageFilter];
      root.innerHTML = `
        ${toolbar}
        <div class="kanban-board">
          ${stages
            .map((st) => {
              const items = visible.filter((l) => (l.stage || "New") === st);
              const color = (bs.stage_colors || {})[st] || "#6b7d96";
              const totalValue = items.reduce((acc, row) => acc + (Number(row.estimated_value) || 0), 0);
              return `<div class="kanban-col" data-drop-stage="${esc(st)}">
                <div class="kanban-col-head-bx" style="background:${color}">
                  <span class="kanban-stage-title">${esc(stageLabel(st))}</span>
                  <span class="kanban-count">${items.length}</span>
                </div>
                <div class="kanban-stage-meta">
                  <div class="kanban-stage-sum">${esc(formatUsd(totalValue))}</div>
                  <button type="button" class="kanban-quick-deal" data-quick-stage="${esc(st)}">${esc(tr("crm_quick_deal", "+ Quick Deal"))}</button>
                </div>
                <div class="kanban-list">
                  ${
                    items
                      .map((l) => {
                        const dealAmt = Number(l.estimated_value || 0);
                        const mailLink = l.email ? `<a class="kanban-mini-ic" href="mailto:${esc(l.email)}" title="${esc(l.email)}" onclick="event.stopPropagation()">@</a>` : "";
                        const telLink = l.phone ? `<a class="kanban-mini-ic" href="tel:${esc(l.phone)}" title="${esc(l.phone)}" onclick="event.stopPropagation()">T</a>` : "";
                        return `<div class="kanban-card" draggable="true" data-bname="${esc(l.business_name)}">
                          <div class="kanban-card-title">${esc(l.business_name)}</div>
                          ${dealAmt > 0 ? `<div class="kanban-deal-val">${esc(formatUsd(dealAmt))}</div>` : ""}
                          <div class="kanban-card-meta">${esc(l.email || l.phone || l.address || tr("crm_no_contact", "No contact info"))}</div>
                          <div class="kanban-card-foot">
                            ${scoreBadge(l.score)}
                            <div class="kanban-card-actions">${mailLink}${telLink}</div>
                          </div>
                        </div>`;
                      })
                      .join("") || `<div class="empty-box" style="padding:14px">${esc(tr("crm_empty_stage", "Empty stage"))}</div>`
                  }
                </div>
              </div>`;
            })
            .join("")}
        </div>
      `;
      root.querySelectorAll("[data-quick-stage]").forEach((btn) => {
        btn.onclick = (ev) => {
          ev.stopPropagation();
          $("newLeadForm").reset();
          if ($("nlStage")) $("nlStage").value = btn.dataset.quickStage;
          $("newLeadDialog").showModal();
        };
      });
      root.querySelectorAll(".kanban-card").forEach((card) => {
        card.onclick = () => openDrawer(card.dataset.bname);
        card.ondragstart = (ev) => ev.dataTransfer.setData("text/plain", card.dataset.bname);
      });
      root.querySelectorAll("[data-drop-stage]").forEach((col) => {
        col.ondragover = (ev) => {
          ev.preventDefault();
          col.classList.add("drag-over");
        };
        col.ondragleave = () => col.classList.remove("drag-over");
        col.ondrop = async (ev) => {
          ev.preventDefault();
          col.classList.remove("drag-over");
          const bname = ev.dataTransfer.getData("text/plain");
          if (bname) await moveLeadStage(bname, col.dataset.dropStage);
        };
      });
    } else {
      const sorted = visible.slice().sort((a, b) => {
        const av = a[state.crmSortKey] ?? "";
        const bv = b[state.crmSortKey] ?? "";
        if (typeof av === "number" || typeof bv === "number") return (Number(av) - Number(bv)) * state.crmSortDir;
        return String(av).localeCompare(String(bv)) * state.crmSortDir;
      });
      root.innerHTML = `
        ${toolbar}
        <div class="card">
          <div class="table-wrap">
            <table class="bx-table">
              <thead>
                <tr>
                  <th class="chk-col"><input type="checkbox" id="chkAllLeads" /></th>
                  <th><button class="sort-btn" data-sort="business_name">${esc(tr("th_business", "Business"))}</button></th>
                  <th><button class="sort-btn" data-sort="stage">${esc(tr("th_stage", "Stage"))}</button></th>
                  <th><button class="sort-btn" data-sort="score">${esc(tr("th_score", "Score"))}</button></th>
                  <th>${esc(tr("th_email", "Email"))}</th>
                  <th>${esc(tr("th_phone", "Phone"))}</th>
                  <th>${esc(tr("th_website", "Website"))}</th>
                  <th>${esc(tr("th_actions", "Actions"))}</th>
                </tr>
              </thead>
              <tbody>
                ${sorted
                  .map((l) => {
                    const checked = state.selectedLeads.has(l.business_name) ? "checked" : "";
                    return `<tr class="${checked ? "row-selected" : ""}">
                      <td><input type="checkbox" class="chk-lead" data-bname="${esc(l.business_name)}" ${checked} /></td>
                      <td><strong>${esc(l.business_name)}</strong><div class="approval-meta">${esc(l.address || "")}</div></td>
                      <td>${stageBadge(l.stage)}</td>
                      <td>${scoreBadge(l.score)}</td>
                      <td>${esc(l.email || "-")}</td>
                      <td>${esc(l.phone || "-")}</td>
                      <td>${esc(l.website || "-")}</td>
                      <td><button type="button" class="btn btn-secondary btn-sm btn-row-open" data-bname="${esc(l.business_name)}">${esc(tr("crm_details", "Details"))}</button></td>
                    </tr>`;
                  })
                  .join("") || `<tr><td colspan="8">No CRM leads match the current filter.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
      const chkAll = $("chkAllLeads");
      if (chkAll) {
        chkAll.onchange = () => {
          if (chkAll.checked) sorted.forEach((l) => state.selectedLeads.add(l.business_name));
          else state.selectedLeads.clear();
          renderCrm(root);
        };
      }
      root.querySelectorAll(".chk-lead").forEach((c) => {
        c.onchange = () => {
          if (c.checked) state.selectedLeads.add(c.dataset.bname);
          else state.selectedLeads.delete(c.dataset.bname);
          renderCrm(root);
        };
      });
      root.querySelectorAll("[data-sort]").forEach((b) => {
        b.onclick = () => {
          if (state.crmSortKey === b.dataset.sort) state.crmSortDir *= -1;
          else {
            state.crmSortKey = b.dataset.sort;
            state.crmSortDir = b.dataset.sort === "score" ? -1 : 1;
          }
          renderCrm(root);
        };
      });
      root.querySelectorAll(".btn-row-open").forEach((b) => {
        b.onclick = () => openDrawer(b.dataset.bname);
      });
    }

    $("crmModeKanban").onclick = () => setCrmMode("kanban");
    $("crmModeTable").onclick = () => setCrmMode("table");
    $("crmStageFilterSel").onchange = (e) => {
      state.crmStageFilter = e.target.value;
      renderCrm(root);
    };
    if ($("crmGroupFilterSel")) {
      $("crmGroupFilterSel").onchange = (e) => {
        state.crmGroupFilter = e.target.value;
        renderCrm(root);
      };
    }
    if ($("crmSelectGroupBtn")) {
      $("crmSelectGroupBtn").onclick = () => {
        visible.forEach((l) => state.selectedLeads.add(l.business_name));
        showToast(currentLang() === "tr" ? `${visible.length} kayıt seçildi.` : `Selected ${visible.length} lead(s).`, "info");
        renderCrm(root);
      };
    }
    $("crmAddBtn").onclick = () => $("btnQuickNewLead").click();
    $("crmExportXlsx").onclick = () => window.open("/api/export/crm.xlsx", "_blank");
    $("crmExportCsv").onclick = () => window.open("/api/export/crm.csv", "_blank");
    $("crmExportVcf").onclick = () => window.open("/api/export/contacts.vcf", "_blank");
    $("crmExportJson").onclick = () => window.open("/api/export/crm.json", "_blank");
    $("crmExportAds").onclick = () => window.open("/api/export/ads.csv", "_blank");
    $("crmExportDb").onclick = () => window.open("/api/export/database.db", "_blank");

    if (selCount > 0) {
      $("bulkClearSelBtn").onclick = () => {
        state.selectedLeads.clear();
        renderCrm(root);
      };
      $("bulkMoveBtn").onclick = async () => {
        const target = $("bulkTargetStage").value;
        const res = await apiPost("/api/leads/bulk-stage", {
          names: Array.from(state.selectedLeads),
          stage: target,
        });
        state.bootstrap.leads = res.leads;
        state.selectedLeads.clear();
        showToast(`Moved ${res.updated} leads to ${target}.`);
        updateChrome();
        renderCrm(root);
      };
      $("bulkDeleteBtn").onclick = async () => {
        const res = await apiPost("/api/leads/delete", {
          names: Array.from(state.selectedLeads),
        });
        state.bootstrap.leads = res.leads;
        state.selectedLeads.clear();
        showToast(`Deleted ${res.deleted} leads.`);
        updateChrome();
        renderCrm(root);
      };
      $("bulkEnqueueBtn").onclick = async () => {
        const chosen = (state.bootstrap.leads || []).filter(
          (l) => state.selectedLeads.has(l.business_name) && (l.email || "").trim()
        );
        if (!chosen.length) {
          showToast("Selected leads do not have email addresses.", true);
          return;
        }
        const res = await apiPost("/api/mail/queue/enqueue", { items: chosen });
        state.bootstrap.queue_status = res.queue || (await apiGet("/api/mail/queue/status"));
        const rep = res.added_report || {};
        showToast(`Enqueued ${rep.added || 0} leads into Outbox.`);
        updateChrome();
      };
    }
  }

  async function moveLeadStage(businessName, newStage) {
    try {
      const res = await apiPost("/api/leads/stage", { business_name: businessName, stage: newStage });
      state.bootstrap.leads = res.leads;
      showToast(`${businessName} -> ${newStage}`);
      updateChrome();
      renderView();
    } catch (e) {
      showToast(e.message, true);
    }
  }

  async function openDrawer(businessName) {
    const lead = (state.bootstrap.leads || []).find((l) => l.business_name === businessName);
    if (!lead) return;
    state.drawerLead = lead;
    $("drawerBackdrop").hidden = false;
    $("crmDrawer").hidden = false;
    $("drawerTitle").textContent = lead.business_name;
    $("drawerCompanyTag").textContent = `${lead.group_name || "CRM"} | ${scoreBadge(lead.score).replace(/<[^>]+>/g, "")}`;

    $("drawerStageBar").innerHTML = (state.bootstrap.stages || [])
      .map(
        (st) =>
          `<button type="button" class="stage-pill ${(lead.stage || "New") === st ? "active" : ""}" data-dstage="${esc(st)}">${esc(stageLabel(st))}</button>`
      )
      .join("");
    $("drawerStageBar").querySelectorAll("[data-dstage]").forEach((btn) => {
      btn.onclick = async () => {
        await moveLeadStage(lead.business_name, btn.dataset.dstage);
        openDrawer(lead.business_name);
      };
    });

    let timeline = [];
    try {
      const tl = await apiGet(`/api/leads/timeline?business_name=${encodeURIComponent(lead.business_name)}`);
      timeline = tl.timeline || [];
    } catch (_) {}

    const isTr = currentLang() === "tr";
    $("drawerBody").innerHTML = `
      <div class="form-grid">
        <label>${isTr ? "E-posta" : "Email"}<input id="drEmail" type="email" value="${esc(lead.email || "")}" /></label>
        <label>${isTr ? "Telefon" : "Phone"}<input id="drPhone" type="text" value="${esc(lead.phone || "")}" /></label>
        <label>${isTr ? "Web Sitesi" : "Website"}<input id="drWeb" type="text" value="${esc(lead.website || "")}" /></label>
        <label>${isTr ? "Adres" : "Address"}<input id="drAddr" type="text" value="${esc(lead.address || "")}" /></label>
        <label>${isTr ? "Tahmini Değer (₺)" : "Est. Value"}<input id="drValue" type="number" min="0" step="100" value="${esc(lead.estimated_value || 0)}" /></label>
        <label>${isTr ? "Etiketler" : "Tags"}<input id="drTags" type="text" value="${esc(lead.tags || "")}" placeholder="${isTr ? "vip, kurumsal" : "vip, commercial"}" /></label>
      </div>
      <label class="full-label">
        ${isTr ? "Müşteri Notları" : "Account Notes"}
        <textarea id="drNotes" rows="3">${esc(lead.notes || "")}</textarea>
      </label>
      <div class="toolbar-row" style="margin:12px 0">
        <button id="drSaveBtn" class="btn btn-primary btn-sm" type="button">${isTr ? "Kaydet" : "Save Changes"}</button>
        <button id="drAssignTeamBtn" class="btn btn-teal btn-sm" type="button">${isTr ? "Ekip Sohbetinde Ata" : "Assign in Team Chat"}</button>
        <button id="drWaBtn" class="btn btn-success btn-sm" type="button">${isTr ? "WhatsApp Mesajı" : "WhatsApp Link"}</button>
        <button id="drFocusMapBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Haritada Göster" : "Locate on Map"}</button>
        <button id="drDelBtn" class="btn btn-danger btn-sm" type="button">${isTr ? "Sil" : "Delete"}</button>
      </div>
      <div class="card card-subtle" style="margin-top:12px">
        <h4 class="card-title" style="margin-bottom:8px">${isTr ? "Etkinlik Geçmişi" : "Activity Timeline"}</h4>
        ${
          timeline.length
            ? timeline
                .map(
                  (t) => `<div class="timeline-item">
                    <div class="timeline-time">${esc(t.created_at || "")} - ${esc(t.event_type || "")}</div>
                    <div class="timeline-text">${esc(t.detail || "")}</div>
                  </div>`
                )
                .join("")
            : `<p class="approval-meta">${isTr ? "Henüz etkinlik kaydı yok." : "No timeline events recorded yet."}</p>`
        }
      </div>
    `;

    $("drSaveBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/leads/update", {
          business_name: lead.business_name,
          stage: lead.stage || "New",
          email: $("drEmail").value,
          phone: $("drPhone").value,
          website: $("drWeb").value,
          address: $("drAddr").value,
          estimated_value: Number($("drValue").value || 0),
          tags: $("drTags").value,
          notes: $("drNotes").value,
        });
        state.bootstrap.leads = res.leads;
        showToast("Lead record updated.", "success");
        updateChrome();
        renderView();
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("drWaBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/whatsapp/link", {
          business_name: lead.business_name,
          phone: $("drPhone").value || lead.phone,
        });
        window.open(res.url, "_blank");
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("drAssignTeamBtn").onclick = () => {
      closeDrawer();
      navigate("team");
      const inp = $("tmBodyInput");
      const leadSel = $("tmLead");
      if (leadSel) leadSel.value = lead.business_name;
      if (inp) {
        inp.value = `/task Follow up with ${lead.business_name} #high`;
        inp.focus();
      }
    };
    $("drFocusMapBtn").onclick = async () => {
      await apiPost("/api/map/focus", { name: lead.business_name, lat: lead.lat, lng: lead.lng });
      closeDrawer();
      navigate("map");
    };
    $("drDelBtn").onclick = async () => {
      const res = await apiPost("/api/leads/delete", { business_name: lead.business_name });
      state.bootstrap.leads = res.leads;
      closeDrawer();
      showToast("Lead deleted.");
      updateChrome();
      renderView();
    };
  }

  function closeDrawer() {
    $("drawerBackdrop").hidden = true;
    $("crmDrawer").hidden = true;
    state.drawerLead = null;
  }

  // ── 3B. Internal Team Chat & Single-Source WhatsApp Dispatch ─
  function stopTeamPolling() {
    if (state.teamPollTimer) {
      clearInterval(state.teamPollTimer);
      state.teamPollTimer = null;
    }
  }

  function startTeamPolling() {
    stopTeamPolling();
    state.teamPollTimer = setInterval(async () => {
      if (state.view !== "team" || document.hidden) return;
      try {
        const ch = encodeURIComponent(state.teamChannel || "general");
        const res = await apiGet(`/api/team/state?channel=${ch}`);
        state.bootstrap.team = res;
        const stream = $("teamMessageStream");
        if (stream) {
          stream.innerHTML = renderTeamMessagesHtml(res);
          bindTeamMessageEvents(stream);
        }
      } catch (_) {}
    }, 8000);
  }

  function renderTeamMessagesHtml(teamState) {
    const msgs = (teamState && teamState.messages) || [];
    if (!msgs.length) {
      return `<div class="empty-box">${esc(tr("team_empty_msgs", "No messages in this channel yet."))}</div>`;
    }
    const kindTone = (prio) => (prio === "High" ? "badge-danger" : (prio === "Low" ? "badge-muted" : "badge-info"));
    const stTone = (st) => (st === "Completed" ? "badge-ok" : (st === "In Progress" ? "badge-hot" : "badge-muted"));
    return msgs
      .map((m) => {
        const initials = (m.sender_name || m.sender_user || "OP")
          .split(/\s+/)
          .filter(Boolean)
          .slice(0, 2)
          .map((w) => w[0].toUpperCase())
          .join("") || "OP";
        const isAssign = m.message_type === "assignment" || m.task_id;
        const waShareUrl = m.wa_dispatch_text ? `https://api.whatsapp.com/send?text=${encodeURIComponent(m.wa_dispatch_text)}` : "";
        return `<div class="team-msg ${isAssign ? "is-assignment" : ""}">
          <div class="team-msg-avatar">${esc(initials)}</div>
          <div class="team-msg-content">
            <div class="team-msg-head">
              <span class="team-msg-sender">${esc(m.sender_name || m.sender_user)}</span>
              ${isAssign ? `<span class="badge ${kindTone(m.priority)}">Assignment ${m.task_id ? "#" + m.task_id : ""} (${esc(m.priority || "Normal")})</span>` : ""}
              ${m.assignee ? `<span class="badge badge-info">@${esc(m.assignee)}</span>` : ""}
              ${m.task_status ? `<span class="badge ${stTone(m.task_status)}">${esc(m.task_status)}</span>` : ""}
              ${m.due_date ? `<span class="badge badge-muted">Due ${esc(m.due_date)}</span>` : ""}
              ${m.lead_name ? `<span class="badge badge-ok">${esc(m.lead_name)}</span>` : ""}
              <span class="team-msg-time">${esc(m.created_at || "")}</span>
            </div>
            <div class="team-msg-body">${esc(m.body)}</div>
            ${
              (m.task_id || m.wa_dispatch_text)
                ? `<div class="team-dispatch-row">
                    ${
                      m.task_id
                        ? `<select class="tm-task-sel" data-tid="${m.task_id}" aria-label="Task status">
                            ${["Pending", "In Progress", "Completed"]
                              .map((st) => `<option value="${st}" ${(m.task_status || "Pending") === st ? "selected" : ""}>${st}</option>`)
                              .join("")}
                          </select>`
                        : ""
                    }
                    ${m.wa_dispatch_text ? `<button type="button" class="btn btn-secondary btn-sm tm-copy-wa" data-msg="${esc(m.wa_dispatch_text)}">Copy WA Msg</button>` : ""}
                    ${safeExternalUrl(m.wa_dispatch_url) ? `<a href="${esc(safeExternalUrl(m.wa_dispatch_url))}" target="_blank" rel="noopener noreferrer" class="btn btn-teal btn-sm">Open Employee WA</a>` : ""}
                    ${safeExternalUrl(waShareUrl) ? `<a href="${esc(safeExternalUrl(waShareUrl))}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">Share to WA Group</a>` : ""}
                  </div>`
                : ""
            }
          </div>
        </div>`;
      })
      .join("");
  }

  function bindTeamMessageEvents(container) {
    if (!container) return;
    container.querySelectorAll(".tm-task-sel").forEach((sel) => {
      sel.onchange = async () => {
        try {
          const res = await apiPost("/api/tasks/status", { id: Number(sel.dataset.tid), status: sel.value });
          state.bootstrap.tasks = res.tasks;
          state.bootstrap.open_task_count = res.open_count;
          const refreshed = await apiGet(`/api/team/state?channel=${encodeURIComponent(state.teamChannel || "general")}`);
          state.bootstrap.team = refreshed;
          updateChrome();
          renderTeam($("viewRoot"));
          showToast(`Task #${sel.dataset.tid} set to ${sel.value}.`, "success");
        } catch (err) {
          showToast(err.message, true);
        }
      };
    });
    container.querySelectorAll(".tm-copy-wa").forEach((btn) => {
      btn.onclick = async () => {
        const text = btn.dataset.msg || "";
        try {
          await navigator.clipboard.writeText(text);
          showToast("WhatsApp dispatch text copied.", "success");
        } catch (_) {
          showToast("Copy ready: " + text.slice(0, 72));
        }
      };
    });
  }

  function renderTeam(root) {
    const bs = state.bootstrap;
    const team = bs.team || { channels: [], active_channel: "general", messages: [], operators: [] };
    const channels = team.channels || [];
    const activeSlug = team.active_channel || state.teamChannel || "general";
    state.teamChannel = activeSlug;
    const activeCh = channels.find((c) => c.slug === activeSlug) || channels[0] || { slug: "general", name: "General HQ", kind: "general", members: [], wa_group_link: "" };
    const operators = team.operators || (bs.auth && bs.auth.users) || [];
    const leads = bs.leads || [];
    const diag = state.lastTeamHealth;

    const kindLabel = (k) =>
      ({ general: "HQ", company: "Workspace", department: "Dept", whatsapp_bridge: "WA Bridge", custom: "Custom" }[k] || "Group");

    root.innerHTML = `
      <div class="team-shell">
        <div class="team-rail">
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">${esc(tr("team_channels", "Team Channels"))}</h3>
              <button id="tmAutoGroupBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("team_auto_group", "Auto-Group"))}</button>
            </div>
            <div class="team-channel-list">
              ${channels
                .map(
                  (c) => `<button type="button" class="team-ch-btn ${c.slug === activeSlug ? "active" : ""}" data-ch="${esc(c.slug)}">
                    <div class="team-ch-top">
                      <span class="team-ch-name">#${esc(c.name)}</span>
                      <span class="team-ch-kind">${esc(kindLabel(c.kind))}${c.message_count ? " / " + c.message_count : ""}</span>
                    </div>
                    <div class="team-ch-prev">${esc(c.last_message || c.description || "Ready for updates")}</div>
                  </button>`
                )
                .join("")}
            </div>
            <div style="margin-top:12px;padding-top:10px;border-top:1px solid #edf1f6">
              <div class="kpi-label" style="margin-bottom:6px">${esc(tr("team_create_group_lbl", "Create Channel / Group"))}</div>
              <input id="tmNewChName" type="text" placeholder="${esc(tr("team_ch_name_ph", "Channel name (e.g. Field Crew)"))}" style="width:100%;margin-bottom:6px" />
              <input id="tmNewChWa" type="url" placeholder="https://chat.whatsapp.com/..." style="width:100%;margin-bottom:6px" />
              <button id="tmAddChBtn" class="btn btn-primary btn-sm" style="width:100%" type="button">${esc(tr("team_create_group_btn", "+ Create Group"))}</button>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3 class="card-title">${esc(tr("team_health_title", "Line Health Check"))}</h3>
              <button id="tmHealthBtn" class="btn btn-teal btn-sm" type="button">${esc(tr("team_health_btn", "Run Check"))}</button>
            </div>
            <p class="approval-meta">${esc(tr("team_health_desc", "Verify SQLite chat persistence, auto-grouped teams, task sync, and WhatsApp dispatch formatting."))}</p>
            ${
              diag
                ? `<div style="margin-top:8px">
                    <div class="badge ${diag.ok ? "badge-ok" : "badge-danger"}">${diag.ok ? "ALL CHECKS PASSED" : "CHECK FAILED"} (${esc(diag.checked_at || "")})</div>
                    <div class="team-diag-list" style="grid-template-columns:1fr">
                      ${(diag.checks || [])
                        .map(
                          (ck) => `<div class="team-diag-item">
                            <div style="display:flex;justify-content:space-between;gap:6px">
                              <strong>${esc(ck.name)}</strong>
                              <span class="badge ${ck.ok ? "badge-ok" : "badge-danger"}">${ck.ok ? "OK" : "FAIL"}</span>
                            </div>
                            <div class="approval-meta">${esc(ck.detail)}</div>
                          </div>`
                        )
                        .join("")}
                    </div>
                  </div>`
                : ""
            }
          </div>
        </div>

        <div class="card team-main">
          <div class="team-header">
            <div>
              <h3 class="card-title">#${esc(activeCh.name)}</h3>
              <div class="approval-meta">${esc(activeCh.description || "Internal workspace channel")} | Members: ${(activeCh.members || []).length} | Company: ${esc(activeCh.company || bs.active_company)}</div>
            </div>
            <div class="toolbar-row">
              <button id="tmRefreshBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("team_refresh", "Sync"))}</button>
              ${safeExternalUrl(activeCh.wa_group_link) ? `<a href="${esc(safeExternalUrl(activeCh.wa_group_link))}" target="_blank" rel="noopener noreferrer" class="btn btn-teal btn-sm">${esc(tr("team_open_wa_group", "Open WA Group"))}</a>` : ""}
              ${activeCh.slug && activeCh.slug !== "general" ? `<button id="tmDeleteChBtn" class="btn btn-danger btn-sm" type="button">${esc(tr("team_delete", "Delete Channel"))}</button>` : ""}
            </div>
          </div>

          <div class="team-wa-bar">
            <span class="kpi-label" style="margin-right:4px">${esc(tr("team_wa_label", "WhatsApp Group Link"))}</span>
            <input id="tmWaGroupInput" type="url" value="${esc(activeCh.wa_group_link || "")}" placeholder="https://chat.whatsapp.com/YourEmployeeGroupInvite" style="flex:1;min-width:180px" />
            <button id="tmSaveWaBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("team_wa_save", "Save WA Link"))}</button>
          </div>

          <div id="teamMessageStream" class="team-stream" role="region" aria-live="polite">
            ${renderTeamMessagesHtml(team)}
          </div>

          <div class="team-composer">
            <div class="team-assign-grid">
              <label style="font-size:11.5px;color:var(--bx-text-2);font-weight:600">
                ${esc(tr("team_assign_op", "Assign Operator"))}
                <select id="tmAssignee">
                  <option value="">${esc(tr("team_broadcast", "General Broadcast"))}</option>
                  ${operators
                    .map((u) => `<option value="${esc(u.username)}">${esc(u.display_name || u.username)}${u.phone ? " (WA)" : ""}</option>`)
                    .join("")}
                </select>
              </label>
              <label style="font-size:11.5px;color:var(--bx-text-2);font-weight:600">
                ${esc(tr("team_priority", "Priority"))}
                <select id="tmPrio">
                  <option value="">${esc(tr("team_prio_auto", "Auto (from /task)"))}</option>
                  <option value="Normal">Normal</option>
                  <option value="High">High</option>
                  <option value="Low">Low</option>
                </select>
              </label>
              <label style="font-size:11.5px;color:var(--bx-text-2);font-weight:600">
                ${esc(tr("team_due", "Due Date"))}
                <input id="tmDue" type="date" />
              </label>
              <label style="font-size:11.5px;color:var(--bx-text-2);font-weight:600">
                ${esc(tr("team_linked_lead", "Linked CRM Lead"))}
                <select id="tmLead">
                  <option value="">${esc(tr("team_none", "None"))}</option>
                  ${leads.slice(0, 60).map((l) => `<option value="${esc(l.business_name)}">${esc(l.business_name)}</option>`).join("")}
                </select>
              </label>
            </div>
            <div class="toolbar-row">
              <input id="tmBodyInput" type="text" placeholder="${esc(tr("team_msg_placeholder", "Type update or '/task @user Confirm spec #high'..."))}" style="flex:1 1 220px" />
              <button id="tmSendBtn" class="btn btn-primary" type="button">${esc(tr("team_send_btn", "Send Message"))}</button>
              <button id="tmAssignBtn" class="btn btn-teal" type="button">${esc(tr("team_assign_btn", "Assign Task & WA"))}</button>
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll(".team-ch-btn").forEach((btn) => {
      btn.onclick = async () => {
        try {
          state.teamChannel = btn.dataset.ch;
          state.bootstrap.team = await apiGet(`/api/team/state?channel=${encodeURIComponent(state.teamChannel)}`);
          renderTeam(root);
        } catch (err) {
          showToast(err.message, true);
        }
      };
    });

    $("tmAutoGroupBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/team/auto-group", { channel: activeSlug });
        state.bootstrap.team = res.team;
        showToast(`Auto-grouped ${res.sync.synced_count} channels.`, "success");
        renderTeam(root);
      } catch (err) {
        showToast(err.message, true);
      }
    };

    $("tmAddChBtn").onclick = async () => {
      const name = $("tmNewChName").value.trim();
      if (!name) return showToast("Enter a channel name.", true);
      try {
        const res = await apiPost("/api/team/channels", {
          name,
          kind: "custom",
          wa_group_link: $("tmNewChWa").value.trim(),
        });
        state.teamChannel = res.channel.slug;
        state.bootstrap.team = res.team;
        showToast(`Created #${res.channel.name}.`, "success");
        renderTeam(root);
      } catch (err) {
        showToast(err.message, true);
      }
    };

    $("tmSaveWaBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/team/channels", {
          slug: activeSlug,
          wa_group_link: $("tmWaGroupInput").value.trim(),
        });
        state.bootstrap.team = res.team;
        showToast("WhatsApp group link saved for #" + activeCh.name, "success");
        renderTeam(root);
      } catch (err) {
        showToast(err.message, true);
      }
    };

    $("tmHealthBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/team/health-check", { channel_slug: activeSlug });
        state.lastTeamHealth = res.report;
        state.bootstrap.team = res.team;
        showToast(res.ok ? "Channel & dispatch diagnostics passed." : "Channel check reported issues.", res.ok ? "success" : true);
        renderTeam(root);
      } catch (err) {
        showToast(err.message, true);
      }
    };

    $("tmRefreshBtn").onclick = async () => {
      try {
        state.bootstrap.team = await apiGet(`/api/team/state?channel=${encodeURIComponent(activeSlug)}`);
        renderTeam(root);
      } catch (err) {
        showToast(err.message, true);
      }
    };

    if ($("tmDeleteChBtn")) {
      $("tmDeleteChBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/team/channels/delete", { slug: activeSlug });
          state.teamChannel = "general";
          state.bootstrap.team = res.team;
          showToast(`Removed #${activeCh.name}.`, "success");
          renderTeam(root);
        } catch (err) {
          showToast(err.message, true);
        }
      };
    }

    async function submitTeamPost(assignMode) {
      const txt = $("tmBodyInput").value.trim();
      if (!txt) return showToast("Write a message or task instruction first.", true);
      try {
        const payload = {
          channel_slug: activeSlug,
          body: txt,
          assignee: $("tmAssignee").value,
          due_date: $("tmDue").value,
          lead_name: $("tmLead").value,
          create_task: assignMode,
          include_whatsapp: assignMode || Boolean(activeCh.wa_group_link),
        };
        if ($("tmPrio").value) payload.priority = $("tmPrio").value;
        const res = await apiPost("/api/team/send", payload);
        state.bootstrap.team = res.team;
        state.bootstrap.tasks = res.tasks;
        state.bootstrap.open_task_count = res.open_count;
        updateChrome();
        renderTeam(root);
        showToast(
          res.task_id
            ? `Task #${res.task_id} assigned & WhatsApp dispatch ready.`
            : "Message posted to #" + activeCh.name,
          "success"
        );
      } catch (err) {
        showToast(err.message, true);
      }
    }

    $("tmSendBtn").onclick = () => submitTeamPost(false);
    $("tmAssignBtn").onclick = () => submitTeamPost(true);
    $("tmBodyInput").onkeydown = (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey) {
        ev.preventDefault();
        submitTeamPost(false);
      }
    };

    const streamEl = $("teamMessageStream");
    bindTeamMessageEvents(streamEl);
    if (streamEl) streamEl.scrollTop = streamEl.scrollHeight;
    startTeamPolling();
  }

  // ── 3C. Customizable Inventory, Websites, Trendyol & Logo ERP ─
  function renderInventory(root) {
    const inv = (state.bootstrap && state.bootstrap.inventory) || { custom_fields: [], items: [], channels: [], movements: [], summary: {} };
    const cfields = inv.custom_fields || [];
    const items = inv.items || [];
    const channels = inv.channels || [];
    const movements = inv.movements || [];
    const summary = inv.summary || {};
    const tab = state.invTab || "stock";

    const kpiHtml = `
      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">${esc(tr("inv_total_skus", "Total SKUs"))}</div><div class="kpi-value">${summary.total_skus ?? items.length}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(tr("inv_master_units", "Master Units"))}</div><div class="kpi-value">${summary.total_units ?? 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(tr("inv_low_stock", "Low Stock Alerts"))}</div><div class="kpi-value">${summary.low_stock_skus ?? 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(tr("inv_sales_channels", "Sales Channels"))}</div><div class="kpi-value">${summary.active_channels ?? channels.length}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(tr("inv_pending_sync", "Pending Channel Sync"))}</div><div class="kpi-value">${summary.pending_syncs ?? 0}</div></div>
      </div>
      <div class="crm-toolbar">
        <div class="segmented">
          <button type="button" class="inv-tab-btn ${tab === "stock" ? "active" : ""}" data-itab="stock">${esc(tr("sub_inv_stock", "Stock & Custom Fields"))}</button>
          <button type="button" class="inv-tab-btn ${tab === "channels" ? "active" : ""}" data-itab="channels">${esc(tr("sub_inv_channels", "Websites & Trendyol"))}</button>
          <button type="button" class="inv-tab-btn ${tab === "logo" ? "active" : ""}" data-itab="logo">${esc(tr("sub_inv_logo", "Logo ERP Bridge"))}</button>
          <button type="button" class="inv-tab-btn ${tab === "ledger" ? "active" : ""}" data-itab="ledger">${esc(tr("sub_inv_ledger", "Movement Ledger"))} (${movements.length})</button>
        </div>
        <div class="export-group">
          <a href="/api/export/inventory.xlsx" class="btn btn-secondary btn-sm">${esc(tr("inv_export_xlsx", "Stock XLSX"))}</a>
          <a href="/api/export/inventory.csv" class="btn btn-secondary btn-sm">${esc(tr("inv_export_csv", "Stock CSV"))}</a>
          <a href="/api/export/stock-movements.csv" class="btn btn-secondary btn-sm">${esc(tr("inv_export_ledger", "Ledger CSV"))}</a>
          <a href="/api/export/logo-items.xml" class="btn btn-secondary btn-sm">${esc(tr("inv_export_logo", "Logo XML"))}</a>
        </div>
      </div>
    `;

    let bodyHtml = "";
    if (tab === "stock") {
      bodyHtml = `
        <div class="card" style="margin-bottom:14px">
          <div class="card-head">
            <h3 class="card-title">Channel-Linked Stock Deduction &amp; Order Entry</h3>
            <span class="approval-meta">Deducting stock on any connected channel automatically recalculates Website, Trendyol &amp; CRM allocations</span>
          </div>
          <div class="team-assign-grid">
            <label>SKU *
              <select id="mvSku">
                ${items.map((it) => `<option value="${esc(it.sku)}">${esc(it.sku)} — ${esc(it.name)} (On hand: ${it.quantity})</option>`).join("") || `<option value="">Add an SKU first</option>`}
              </select>
            </label>
            <label>Sales Channel
              <select id="mvChannel">
                <option value="direct">B2B Direct / CRM</option>
                ${channels.map((c) => `<option value="${esc(c.slug)}">${esc(c.name)} (${esc(c.channel_type)})</option>`).join("")}
              </select>
            </label>
            <label>Movement Type
              <select id="mvType">
                <option value="SALE">Sale / Deduct Stock</option>
                <option value="WEBSITE_ORDER">Website Checkout Order</option>
                <option value="TRENDYOL_ORDER">Trendyol Marketplace Order</option>
                <option value="RESTOCK">Restock / Purchase Receipt</option>
                <option value="RETURN">Customer Return</option>
              </select>
            </label>
            <label>Quantity &amp; Order Ref
              <div class="toolbar-row">
                <input id="mvQty" type="number" min="1" value="1" style="width:85px" />
                <input id="mvRef" type="text" placeholder="ORD-1024" style="flex:1;min-width:90px" />
                <button id="mvApplyBtn" class="btn btn-teal btn-sm" type="button" ${items.length ? "" : "disabled"}>Apply</button>
              </div>
            </label>
          </div>
        </div>

        <div class="grid-2" style="margin-bottom:14px">
          <div class="card">
            <div class="card-head"><h3 class="card-title">Add / Update SKU</h3></div>
            <div class="form-grid">
              <label>SKU Code *<input id="invSku" type="text" placeholder="e.g. FX-PANEL-01" /></label>
              <label>Barcode / EAN (Trendyol &amp; Logo)<input id="invBarcode" type="text" placeholder="8690001000012" /></label>
              <label>Product Name *<input id="invName" type="text" placeholder="Acoustic Aluminum Panel 120cm" /></label>
              <label>Category / Logo STGRPCODE<input id="invCat" type="text" value="General" /></label>
              <label>Warehouse<input id="invWh" type="text" value="Main Warehouse" /></label>
              <label>Master Quantity<input id="invQty" type="number" min="0" value="25" /></label>
              <label>Sale Price<input id="invPrice" type="number" min="0" step="0.01" value="149.00" /></label>
              <label>Min Alert Threshold<input id="invMin" type="number" min="0" value="5" /></label>
              ${cfields
                .map(
                  (f) => `<label>${esc(f.label)}<input class="inv-custom-inp" data-ckey="${esc(f.key)}" type="${f.type === "number" ? "number" : "text"}" placeholder="Custom value" /></label>`
                )
                .join("")}
            </div>
            <button id="invSaveBtn" class="btn btn-primary" type="button">Save Product &amp; Sync Channels</button>
          </div>

          <div class="card">
            <div class="card-head">
              <h3 class="card-title">Customize Product Attributes</h3>
              <button id="cfSaveBtn" class="btn btn-secondary btn-sm" type="button">Save Schema</button>
            </div>
            <p class="approval-meta" style="margin-bottom:10px">Define custom inventory attributes (size, material, color, serial spec) matching your exact ERP workflow.</p>
            <div id="cfRows">
              ${cfields
                .map(
                  (f, idx) => `<div class="toolbar-row" style="margin-bottom:6px">
                    <input class="cf-label" data-idx="${idx}" type="text" value="${esc(f.label)}" placeholder="Attribute Label" style="flex:1" />
                    <select class="cf-type" data-idx="${idx}">
                      <option value="text" ${f.type === "text" ? "selected" : ""}>Text</option>
                      <option value="number" ${f.type === "number" ? "selected" : ""}>Number</option>
                    </select>
                    <button type="button" class="btn btn-danger btn-sm cf-del-btn" data-idx="${idx}">Del</button>
                  </div>`
                )
                .join("")}
            </div>
            <div class="toolbar-row" style="margin-top:8px">
              <input id="cfNewLabel" type="text" placeholder="New attribute (e.g. Color Finish)" style="flex:1" />
              <select id="cfNewType"><option value="text">Text</option><option value="number">Number</option></select>
              <button id="cfAddBtn" class="btn btn-teal btn-sm" type="button">+ Add Field</button>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3 class="card-title">Live Inventory &amp; Channel Stock Allocation</h3></div>
          <div class="table-wrap">
            <table class="bx-table">
              <thead>
                <tr>
                  <th>SKU / Barcode</th>
                  <th>Product Name</th>
                  <th>Warehouse</th>
                  <th>Master Qty</th>
                  <th>Linked Channels Stock</th>
                  ${cfields.map((f) => `<th>${esc(f.label)}</th>`).join("")}
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                ${items
                  .map(
                    (it) => `<tr>
                      <td><div class="inv-mono">${esc(it.sku)}</div><div class="approval-meta">${esc(it.barcode || "-")}</div></td>
                      <td><strong>${esc(it.name)}</strong><div class="approval-meta">${esc(it.category)} | Sale: ${Number(it.sale_price || 0).toFixed(2)}</div></td>
                      <td>${esc(it.warehouse)}</td>
                      <td><strong>${it.quantity} ${esc(it.unit)}</strong></td>
                      <td>${
                        (it.channel_links || [])
                          .map((l) => `<span class="inv-channel-pill">${esc(l.channel_name || l.channel_slug)}: <span class="badge ${l.sync_status === "synced" ? "badge-ok" : "badge-info"}">${l.channel_qty}</span></span>`)
                          .join("") || `<span class="badge badge-muted">No channels linked yet</span>`
                      }</td>
                      ${cfields.map((f) => `<td>${esc((it.attributes || {})[f.key] ?? "-")}</td>`).join("")}
                      <td><span class="badge ${it.low_stock ? "badge-danger" : "badge-ok"}">${it.low_stock ? "Low Stock" : "In Stock"}</span></td>
                      <td><button type="button" class="btn btn-danger btn-sm inv-del-btn" data-sku="${esc(it.sku)}">Del</button></td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="${7 + cfields.length}">Add an SKU above or import Logo Yazilim items to start tracking stock across channels.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (tab === "channels") {
      const originBase = window.location.origin;
      bodyHtml = `
        <div class="grid-2" style="margin-bottom:14px">
          <div class="card">
            <div class="card-head"><h3 class="card-title">Connect Website, Admin Panel or Marketplace</h3></div>
            <div class="form-grid">
              <label>Channel Name *<input id="chName" type="text" placeholder="e.g. Company Storefront or Trendyol TR" /></label>
              <label>Connector Type
                <select id="chType">
                  <option value="website">Web Sitesi / Webhook</option>
                  <option value="woocommerce">WooCommerce Store REST</option>
                  <option value="trendyol">Trendyol Seller API</option>
                  <option value="hepsiburada">Hepsiburada Merchant API</option>
                  <option value="n11">n11 Seller API</option>
                  <option value="shopier">Shopier REST / Webhook</option>
                  <option value="logo_erp">Logo Objects REST API</option>
                  <option value="custom_api">Özel Admin Store API</option>
                </select>
              </label>
              <label>Website or API Base URL<input id="chUrl" type="url" placeholder="https://mystore.com or https://apigw.trendyol.com" /></label>
              <label>Seller ID / Firm No (Trendyol / Logo)<input id="chSeller" type="text" placeholder="e.g. 123456" /></label>
              <label>Stock Sync Rule
                <select id="chMode">
                  <option value="shared">Shared Pool (Real-Time Equal Stock)</option>
                  <option value="buffer">Shared Minus Safety Buffer</option>
                  <option value="dedicated">Dedicated Channel Allocation</option>
                </select>
              </label>
              <label>Safety Buffer (Units Kept Offline)<input id="chBuffer" type="number" min="0" value="0" /></label>
              <label>API Key / Token (Saved Gitignored)<input id="chApiKey" type="password" placeholder="Optional API Key" /></label>
              <label>API Secret (Saved Gitignored)<input id="chApiSecret" type="password" placeholder="Optional API Secret" /></label>
            </div>
            <button id="chAddBtn" class="btn btn-primary" type="button">Save &amp; Link Channel</button>
          </div>

          <div class="card">
            <div class="card-head"><h3 class="card-title">Inbound Website Order Webhook</h3></div>
            <p class="status-note">Send real checkout orders from your website admin panel (WordPress, Next.js, PHP, Shopify/Trendyol worker) directly into Findix 24 to deduct stock across every linked marketplace atomically.</p>
            <div class="inv-webhook-box" style="margin-top:10px">
              <div><strong>Endpoint:</strong> <span class="inv-mono">POST ${esc(originBase)}/api/webhooks/channel-order</span></div>
              <div style="margin-top:4px"><strong>Header:</strong> <span class="inv-mono">X-Findix-Token: &lt;channel webhook token&gt;</span></div>
              <div style="margin-top:4px"><strong>JSON Body:</strong> <span class="inv-mono">{"order_ref":"WEB-101","items":[{"sku":"FX-01","qty":2}]}</span></div>
            </div>
            ${
              state.lastTrendyolDryRun
                ? `<div class="manual-preview-box" style="margin-top:10px">
                    <div class="badge badge-info">Last Trendyol Dry-Run Payload (${state.lastTrendyolDryRun.count || 0} items)</div>
                    <pre style="margin:0;font-size:11.5px;overflow:auto;max-height:130px">${esc(JSON.stringify(state.lastTrendyolDryRun, null, 2))}</pre>
                  </div>`
                : ""
            }
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3 class="card-title">Connected Channels (${channels.length})</h3></div>
          <div class="table-wrap">
            <table class="bx-table">
              <thead>
                <tr>
                  <th>Channel</th>
                  <th>Endpoint / Seller</th>
                  <th>Sync Mode</th>
                  <th>Webhook Token</th>
                  <th>Credentials &amp; Last Check</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${channels
                  .map(
                    (c) => `<tr>
                      <td><strong>${esc(c.name)}</strong><div class="approval-meta">${esc(c.channel_type)} | SKUs: ${c.linked_skus || 0}</div></td>
                      <td><div>${esc(c.base_url || "Webhook / Local")}</div><div class="approval-meta">${c.seller_id ? "Seller/ID: " + esc(c.seller_id) : ""}</div></td>
                      <td><span class="badge badge-info">${esc(c.sync_mode)}${c.sync_mode === "buffer" ? " (-" + (c.safety_buffer || 0) + ")" : ""}</span></td>
                      <td><span class="inv-mono">${esc((c.webhook_token || "").slice(0, 12))}...</span> <button type="button" class="btn btn-secondary btn-sm ch-copy-tok" data-tok="${esc(c.webhook_token || "")}">Copy</button></td>
                      <td><div>${esc(c.credential_hint || "Not set")}</div><div class="approval-meta">${esc(c.last_status || c.last_sync_at || "Idle")}</div></td>
                      <td>
                        <div class="toolbar-row">
                          <button type="button" class="btn btn-secondary btn-sm ch-test-btn" data-slug="${esc(c.slug)}">Test</button>
                          ${["trendyol", "hepsiburada", "n11", "shopier"].includes(c.channel_type) ? `<button type="button" class="btn btn-secondary btn-sm ch-dry-btn" data-slug="${esc(c.slug)}">Dry-Run</button>` : ""}
                          <button type="button" class="btn btn-teal btn-sm ch-sync-btn" data-slug="${esc(c.slug)}">Sync Now</button>
                          <button type="button" class="btn btn-danger btn-sm ch-del-btn" data-slug="${esc(c.slug)}">Del</button>
                        </div>
                      </td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="6">No website or marketplace channels connected yet.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (tab === "logo") {
      bodyHtml = `
        <div class="grid-2">
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">Logo Yazilim ERP Bridge (Tiger 3 / GO 3)</h3>
              <span class="badge badge-ok">LG_XXX_ITEMS Schema</span>
            </div>
            <p class="status-note">Maps Logo Objects REST (<code>/api/v1.0/items</code>) and Logo XML/CSV exports directly into Findix 24 inventory and linked marketplaces.</p>
            <div class="kv-list" style="margin:12px 0">
              <div class="kv-key">Logo <code>code</code></div><div class="kv-val">SKU Code &amp; <code>logo_code</code></div>
              <div class="kv-key">Logo <code>name</code></div><div class="kv-val">Product Title</div>
              <div class="kv-key">Logo <code>producerCode</code></div><div class="kv-val">Barcode (Shared with Trendyol)</div>
              <div class="kv-key">Logo <code>stGrpCode / specCode</code></div><div class="kv-val">Category &amp; Custom Spec Attribute</div>
              <div class="kv-key">Logo <code>onHand / warehouse</code></div><div class="kv-val">Master Quantity &amp; Warehouse</div>
            </div>
            <a href="/api/export/logo-items.xml" class="btn btn-secondary btn-sm">Download Logo ITEMS XML Export</a>
          </div>

          <div class="card">
            <div class="card-head"><h3 class="card-title">Import Logo XML / JSON / CSV Items</h3></div>
            <label class="full-label">
              Paste Logo XML (<code>&lt;ITEMS&gt;&lt;ITEM&gt;...&lt;/ITEM&gt;&lt;/ITEMS&gt;</code>), REST JSON, or CSV rows
              <textarea id="logoRawTxt" rows="9" placeholder="CODE;NAME;PRODUCERCODE;STGRPCODE;SPECODE;ONHAND;SALEPRICE&#10;LG-101;Acoustic Oak Panel;8690001001015;PANELS;OAK-120;40;189.00"></textarea>
            </label>
            <div class="toolbar-row" style="margin-top:10px">
              <input id="logoWh" type="text" value="Logo Main Warehouse" placeholder="Target Warehouse" style="width:180px" />
              <button id="logoImpBtn" class="btn btn-primary" type="button">Map &amp; Import Into Inventory</button>
            </div>
          </div>
        </div>
      `;
    } else {
      bodyHtml = `
        <div class="card">
          <div class="card-head"><h3 class="card-title">Immutable Stock Movement Audit Ledger</h3></div>
          <div class="table-wrap">
            <table class="bx-table">
              <thead>
                <tr><th>Timestamp</th><th>SKU</th><th>Channel</th><th>Type</th><th>Delta</th><th>Before -&gt; After</th><th>Order Ref</th><th>Operator</th><th>Note</th></tr>
              </thead>
              <tbody>
                ${movements
                  .map(
                    (m) => `<tr>
                      <td>${esc(m.created_at)}</td>
                      <td><span class="inv-mono">${esc(m.sku)}</span></td>
                      <td>${esc(m.channel_slug || "-")}</td>
                      <td><span class="badge badge-info">${esc(m.movement_type)}</span></td>
                      <td><span class="badge ${m.delta_qty < 0 ? "badge-danger" : "badge-ok"}">${m.delta_qty > 0 ? "+" + m.delta_qty : m.delta_qty}</span></td>
                      <td>${m.balance_before} -&gt; <strong>${m.balance_after}</strong></td>
                      <td>${esc(m.order_ref || "-")}</td>
                      <td>${esc(m.operator || "-")}</td>
                      <td>${esc(m.note || "")}</td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="9">No stock movements recorded yet.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    root.innerHTML = kpiHtml + bodyHtml;

    root.querySelectorAll(".inv-tab-btn").forEach((b) => {
      b.onclick = () => setInvTab(b.dataset.itab);
    });

    if (tab === "stock") {
      $("invSaveBtn").onclick = async () => {
        const attrs = {};
        root.querySelectorAll(".inv-custom-inp").forEach((inp) => {
          if (inp.value.trim() !== "") attrs[inp.dataset.ckey] = inp.value.trim();
        });
        try {
          const res = await apiPost("/api/inventory/items", {
            sku: $("invSku").value,
            barcode: $("invBarcode").value,
            name: $("invName").value,
            category: $("invCat").value,
            warehouse: $("invWh").value,
            quantity: Number($("invQty").value || 0),
            sale_price: Number($("invPrice").value || 0),
            min_stock: Number($("invMin").value || 5),
            attributes: attrs,
          });
          state.bootstrap.inventory = res.inventory;
          showToast(`Saved SKU ${res.item.sku} and synchronized channels.`, "success");
          renderInventory(root);
        } catch (err) {
          showToast(err.message, true);
        }
      };

      $("mvApplyBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/inventory/order", {
            sku: $("mvSku").value,
            channel_slug: $("mvChannel").value,
            movement_type: $("mvType").value,
            qty: Number($("mvQty").value || 1),
            order_ref: $("mvRef").value,
          });
          state.bootstrap.inventory = res.inventory;
          showToast(res.message, "success");
          renderInventory(root);
        } catch (err) {
          showToast(err.message, true);
        }
      };

      root.querySelectorAll(".inv-del-btn").forEach((btn) => {
        btn.onclick = async () => {
          const res = await apiPost("/api/inventory/items/delete", { sku: btn.dataset.sku });
          state.bootstrap.inventory = res.inventory;
          showToast(`Deleted SKU ${btn.dataset.sku}.`);
          renderInventory(root);
        };
      });

      const collectFields = () => {
        const next = [];
        root.querySelectorAll(".cf-label").forEach((el) => {
          const idx = el.dataset.idx;
          const lbl = el.value.trim();
          const tpEl = root.querySelector(`.cf-type[data-idx="${idx}"]`);
          if (lbl) next.push({ label: lbl, type: tpEl ? tpEl.value : "text" });
        });
        return next;
      };

      $("cfAddBtn").onclick = async () => {
        const lbl = $("cfNewLabel").value.trim();
        if (!lbl) return showToast("Enter an attribute name.", true);
        const fields = collectFields();
        fields.push({ label: lbl, type: $("cfNewType").value });
        const res = await apiPost("/api/inventory/custom-fields", { fields });
        state.bootstrap.inventory = res.inventory;
        showToast("Custom stock attribute added.", "success");
        renderInventory(root);
      };

      $("cfSaveBtn").onclick = async () => {
        const res = await apiPost("/api/inventory/custom-fields", { fields: collectFields() });
        state.bootstrap.inventory = res.inventory;
        showToast("Custom stock schema updated.", "success");
        renderInventory(root);
      };

      root.querySelectorAll(".cf-del-btn").forEach((btn) => {
        btn.onclick = async () => {
          const rmIdx = String(btn.dataset.idx);
          const fields = [];
          root.querySelectorAll(".cf-label").forEach((el) => {
            if (String(el.dataset.idx) !== rmIdx && el.value.trim()) {
              const tpEl = root.querySelector(`.cf-type[data-idx="${el.dataset.idx}"]`);
              fields.push({ label: el.value.trim(), type: tpEl ? tpEl.value : "text" });
            }
          });
          const res = await apiPost("/api/inventory/custom-fields", { fields });
          state.bootstrap.inventory = res.inventory;
          renderInventory(root);
        };
      });
    } else if (tab === "channels") {
      $("chAddBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/inventory/channels", {
            name: $("chName").value,
            channel_type: $("chType").value,
            base_url: $("chUrl").value,
            seller_id: $("chSeller").value,
            sync_mode: $("chMode").value,
            safety_buffer: Number($("chBuffer").value || 0),
            api_key: $("chApiKey").value,
            api_secret: $("chApiSecret").value,
          });
          state.bootstrap.inventory = res.inventory;
          showToast(`Connected channel: ${res.channel.name}.`, "success");
          renderInventory(root);
        } catch (err) {
          showToast(err.message, true);
        }
      };

      root.querySelectorAll(".ch-copy-tok").forEach((btn) => {
        btn.onclick = async () => {
          try {
            await navigator.clipboard.writeText(btn.dataset.tok || "");
            showToast("Webhook token copied.", "success");
          } catch (_) {
            showToast("Token: " + (btn.dataset.tok || ""));
          }
        };
      });

      root.querySelectorAll(".ch-test-btn").forEach((btn) => {
        btn.onclick = async () => {
          try {
            const res = await apiPost("/api/inventory/channels/test", { slug: btn.dataset.slug });
            state.bootstrap.inventory = res.inventory;
            showToast(res.message, "success");
            renderInventory(root);
          } catch (err) {
            showToast(err.message, true);
          }
        };
      });

      root.querySelectorAll(".ch-dry-btn").forEach((btn) => {
        btn.onclick = async () => {
          try {
            const res = await apiPost("/api/inventory/sync-channel", { slug: btn.dataset.slug, dry_run: true });
            state.lastTrendyolDryRun = res.details;
            showToast(res.message, "success");
            renderInventory(root);
          } catch (err) {
            showToast(err.message, true);
          }
        };
      });

      root.querySelectorAll(".ch-sync-btn").forEach((btn) => {
        btn.onclick = async () => {
          try {
            const res = await apiPost("/api/inventory/sync-channel", { slug: btn.dataset.slug });
            state.bootstrap.inventory = res.inventory;
            showToast(res.message, "success");
            renderInventory(root);
          } catch (err) {
            showToast(err.message, true);
          }
        };
      });

      root.querySelectorAll(".ch-del-btn").forEach((btn) => {
        btn.onclick = async () => {
          const res = await apiPost("/api/inventory/channels/delete", { slug: btn.dataset.slug });
          state.bootstrap.inventory = res.inventory;
          renderInventory(root);
        };
      });
    } else if (tab === "logo") {
      $("logoImpBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/inventory/logo-import", {
            raw_text: $("logoRawTxt").value,
            warehouse: $("logoWh").value,
          });
          state.bootstrap.inventory = res.inventory;
          showToast(`Imported ${res.imported} Logo ERP item(s) and updated channel links.`, "success");
          setInvTab("stock");
        } catch (err) {
          showToast(err.message, true);
        }
      };
    }
  }

  // ── 4. Tasks ────────────────────────────────────────────────
  function renderTasks(root) {
    const isTr = currentLang() === "tr";
    const tasks = state.bootstrap.tasks || [];
    const stLbl = (s) => (isTr ? ({ Pending: "Bekliyor", "In Progress": "Devam Ediyor", Completed: "Tamamlandı" }[s] || s) : s);
    const prLbl = (p) => (isTr ? ({ Normal: "Normal", High: "Yüksek", Low: "Düşük" }[p] || p) : p);
    root.innerHTML = `
      <div class="grid-split">
        <div class="card">
          <div class="card-head"><h3 class="card-title">${isTr ? "Takip Görevi Oluştur" : "Create Follow-Up Task"}</h3></div>
          <div class="form-grid">
            <label>${isTr ? "Görev Başlığı *" : "Task Title *"}<input id="tkTitle" type="text" placeholder="${isTr ? "Teklif sunumunu gönder" : "Send commercial proposal deck"}" /></label>
            <label>${isTr ? "Müşteri / Firma" : "Account / Company"}<input id="tkCompany" type="text" placeholder="${isTr ? "Örnek Mimarlık Ltd." : "Example Architecture LLC"}" /></label>
            <label>${isTr ? "Bitiş Tarihi" : "Due Date"}<input id="tkDue" type="date" /></label>
            <label>${isTr ? "Öncelik" : "Priority"}
              <select id="tkPrio">
                <option value="Normal">${isTr ? "Normal" : "Normal"}</option>
                <option value="High">${isTr ? "Yüksek" : "High"}</option>
                <option value="Low">${isTr ? "Düşük" : "Low"}</option>
              </select>
            </label>
          </div>
          <label class="full-label">${isTr ? "Notlar" : "Notes"}<textarea id="tkNote" rows="2" placeholder="${isTr ? "İsteğe bağlı açıklama..." : "Optional context..."}"></textarea></label>
          <button id="tkAddBtn" class="btn btn-primary" style="margin-top:10px" type="button">${isTr ? "Görev Ekle" : "Add Task"}</button>
        </div>

        <div class="card">
          <div class="card-head"><h3 class="card-title">${isTr ? "Görev Panosu" : "Task Board"} (${tasks.length})</h3></div>
          <div class="rec-list">
            ${
              tasks
                .map(
                  (t) => `<div class="approval-item">
                    <div>
                      <div class="approval-title">${esc(t.title)}</div>
                      <div class="approval-meta">${esc(t.company || (isTr ? "Genel" : "General"))} ${t.due_date ? (isTr ? "- Son: " : "- Due ") + esc(t.due_date) : ""} | ${isTr ? "Öncelik:" : "Priority:"} ${esc(prLbl(t.priority))}${t.owner_user ? " | @" + esc(t.owner_user) : ""}</div>
                    </div>
                    <div class="toolbar-row">
                      <select class="tk-status-sel" data-tid="${t.id}">
                        ${["Pending", "In Progress", "Completed"]
                          .map((st) => `<option value="${st}" ${t.status === st ? "selected" : ""}>${esc(stLbl(st))}</option>`)
                          .join("")}
                      </select>
                      <button type="button" class="btn btn-danger btn-sm tk-del-btn" data-tid="${t.id}">${isTr ? "Sil" : "Del"}</button>
                    </div>
                  </div>`
                )
                .join("") || `<div class="empty-box">${isTr ? "Henüz görev oluşturulmadı." : "No tasks created yet."}</div>`
            }
          </div>
        </div>
      </div>
    `;

    $("tkAddBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/tasks", {
          title: $("tkTitle").value,
          company: $("tkCompany").value,
          due_date: $("tkDue").value,
          priority: $("tkPrio").value,
          note: $("tkNote").value,
        });
        state.bootstrap.tasks = res.tasks;
        state.bootstrap.open_task_count = res.open_count;
        showToast(isTr ? "Görev eklendi." : "Task added.", "success");
        updateChrome();
        renderTasks(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
    root.querySelectorAll(".tk-status-sel").forEach((s) => {
      s.onchange = async () => {
        try {
          const res = await apiPost("/api/tasks/status", { id: Number(s.dataset.tid), status: s.value });
          state.bootstrap.tasks = res.tasks;
          state.bootstrap.open_task_count = res.open_count;
          updateChrome();
          renderTasks(root);
        } catch (e) {
          showToast(e.message, true);
        }
      };
    });
    root.querySelectorAll(".tk-del-btn").forEach((b) => {
      b.onclick = async () => {
        const res = await apiPost("/api/tasks/delete", { id: Number(b.dataset.tid) });
        state.bootstrap.tasks = res.tasks;
        state.bootstrap.open_task_count = res.open_count;
        updateChrome();
        renderTasks(root);
      };
    });
  }

  // ── 4c. Commercial Quotes & Automated Proposal Builder ──────
  function renderQuotes(root) {
    const isTr = currentLang() === "tr";
    const bs = state.bootstrap || {};
    const leads = bs.leads || [];
    const invItems = (bs.inventory && bs.inventory.items) || [];
    const quotes = bs.quotes || [];
    if (!Array.isArray(state.quoteLines) || !state.quoteLines.length) {
      state.quoteLines = [{ sku: "", name: "", qty: 1, unit: "ADET", unit_price: 0, discount_pct: 0, vat_rate: 20 }];
    }
    const currSym = { TRY: "₺", USD: "$", EUR: "€" };
    const activeCurr = state.quoteCurr || "TRY";

    function calcTotals() {
      let sub = 0, disc = 0, vat = 0;
      state.quoteLines.forEach((ln) => {
        const g = Math.max(0, Number(ln.qty || 0)) * Math.max(0, Number(ln.unit_price || 0));
        const d = g * (Math.max(0, Math.min(100, Number(ln.discount_pct || 0))) / 100);
        const v = (g - d) * (Math.max(0, Number(ln.vat_rate || 0)) / 100);
        sub += g; disc += d; vat += v;
      });
      return { sub, disc, vat, grand: sub - disc + vat };
    }
    const t = calcTotals();
    const fmt = (n) => `${Number(n || 0).toLocaleString(isTr ? "tr-TR" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currSym[activeCurr] || "₺"}`;

    root.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "Yeni Ticari Teklif Oluştur" : "Create Commercial Quote"}</h3>
            <span class="badge badge-info">${esc(bs.active_company)}</span>
          </div>
          <div class="form-grid">
            <label>${isTr ? "CRM'den Müşteri Seç" : "Pick Customer from CRM"}
              <select id="qtLeadSel">
                <option value="">${isTr ? "Elle gir veya seç..." : "Enter manually or select..."}</option>
                ${leads.map((l) => `<option value="${esc(l.business_name)}">${esc(l.business_name)}</option>`).join("")}
              </select>
            </label>
            <label>${isTr ? "Para Birimi" : "Currency"}
              <select id="qtCurr">
                <option value="TRY" ${activeCurr === "TRY" ? "selected" : ""}>TRY (₺)</option>
                <option value="USD" ${activeCurr === "USD" ? "selected" : ""}>USD ($)</option>
                <option value="EUR" ${activeCurr === "EUR" ? "selected" : ""}>EUR (€)</option>
              </select>
            </label>
            <label>${isTr ? "Müşteri / Firma Adı *" : "Customer Name *"}<input id="qtCustName" type="text" placeholder="${isTr ? "Örn. Marmara Yapı A.Ş." : "Acme Corp"}" /></label>
            <label>${isTr ? "Müşteri VKN / TC" : "Customer Tax ID"}<input id="qtCustTax" type="text" placeholder="1234567890" /></label>
            <label>${isTr ? "E-posta" : "Email"}<input id="qtCustMail" type="email" /></label>
            <label>${isTr ? "Telefon" : "Phone"}<input id="qtCustPhone" type="text" /></label>
            <label>${isTr ? "Adres" : "Address"}<input id="qtCustAddr" type="text" /></label>
            <label>${isTr ? "Geçerlilik Tarihi" : "Valid Until"}<input id="qtValid" type="date" /></label>
          </div>

          <div class="toolbar-row" style="margin:10px 0 6px;justify-content:space-between">
            <strong style="font-size:12.5px">${isTr ? "Teklif Kalemleri" : "Line Items"}</strong>
            <div class="toolbar-row">
              ${invItems.length ? `<select id="qtInvPick" style="max-width:210px"><option value="">${isTr ? "Stoktan Ürün Ekle..." : "Add from Inventory..."}</option>${invItems.map((it) => `<option value="${esc(it.sku)}">${esc(it.sku)} - ${esc(it.name)} (${it.sale_price})</option>`).join("")}</select>` : ""}
              <button id="qtAddLineBtn" class="btn btn-secondary btn-sm" type="button">+ ${isTr ? "Satır Ekle" : "Add Line"}</button>
            </div>
          </div>

          <div class="table-wrap">
            <table class="bx-table">
              <thead><tr><th>${isTr ? "Kod" : "SKU"}</th><th>${isTr ? "Ürün / Hizmet" : "Item"}</th><th>${isTr ? "Miktar" : "Qty"}</th><th>${isTr ? "Birim Fiyat" : "Price"}</th><th>${isTr ? "İsk.%" : "Disc%"}</th><th>${isTr ? "KDV%" : "VAT%"}</th><th></th></tr></thead>
              <tbody id="qtLinesBody">
                ${state.quoteLines.map((ln, idx) => `<tr>
                  <td><input class="qt-in" data-i="${idx}" data-k="sku" type="text" value="${esc(ln.sku || "")}" style="width:74px" /></td>
                  <td><input class="qt-in" data-i="${idx}" data-k="name" type="text" value="${esc(ln.name || "")}" placeholder="${isTr ? "Hizmet / Ürün" : "Item name"}" style="min-width:140px" /></td>
                  <td><input class="qt-in" data-i="${idx}" data-k="qty" type="number" step="0.5" min="0.01" value="${esc(ln.qty)}" style="width:64px" /></td>
                  <td><input class="qt-in" data-i="${idx}" data-k="unit_price" type="number" step="0.01" min="0" value="${esc(ln.unit_price)}" style="width:88px" /></td>
                  <td><input class="qt-in" data-i="${idx}" data-k="discount_pct" type="number" step="1" min="0" max="100" value="${esc(ln.discount_pct)}" style="width:54px" /></td>
                  <td><input class="qt-in" data-i="${idx}" data-k="vat_rate" type="number" step="1" min="0" max="100" value="${esc(ln.vat_rate)}" style="width:54px" /></td>
                  <td><button type="button" class="btn btn-danger btn-sm qt-rm-btn" data-i="${idx}">×</button></td>
                </tr>`).join("")}
              </tbody>
            </table>
          </div>

          <div class="kv-list" style="margin-top:10px" id="qtTotalsBox">
            <div class="kv-key">${isTr ? "Ara Toplam" : "Subtotal"}</div><div class="kv-val" id="qtSub">${fmt(t.sub)}</div>
            <div class="kv-key">${isTr ? "İskonto" : "Discount"}</div><div class="kv-val" id="qtDisc">-${fmt(t.disc)}</div>
            <div class="kv-key">${isTr ? "KDV Toplamı" : "VAT"}</div><div class="kv-val" id="qtVat">${fmt(t.vat)}</div>
            <div class="kv-key"><strong>${isTr ? "GENEL TOPLAM" : "GRAND TOTAL"}</strong></div><div class="kv-val"><strong id="qtGrand">${fmt(t.grand)}</strong></div>
          </div>

          <div class="form-grid" style="margin-top:10px">
            <label>${isTr ? "Ödeme & Teslim Şartları" : "Payment Terms"}<input id="qtTerms" type="text" value="${isTr ? "%50 peşin, teslimde bakiye. Teslim süresi: 7 iş günü." : "50% advance, balance on delivery."}" /></label>
            <label>${isTr ? "Açıklama / Not" : "Notes"}<input id="qtNotes" type="text" placeholder="${isTr ? "Nakliye, garanti veya kurulum notu..." : "Shipping or warranty note..."}" /></label>
          </div>
          <p class="status-note" style="margin:8px 0">${isTr ? "MIT Ticari Uygunluk: Üretilen PDF belgeleri resmi ticari teklif/proforma niteliğindedir; 213 sayılı VUK kapsamında GİB e-Fatura veya e-Arşiv yerine geçmez." : "Commercial MIT notice: Generated PDFs are commercial quotes/proformas, not statutory tax invoices."}</p>
          <button id="qtSaveBtn" class="btn btn-primary" type="button">${isTr ? "Teklifi Kaydet" : "Save Quote"}</button>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "Kayıtlı Teklifler" : "Saved Quotes"} (${quotes.length})</h3>
          </div>
          <div class="table-wrap">
            <table class="bx-table">
              <thead><tr><th>${isTr ? "No" : "No"}</th><th>${isTr ? "Müşteri" : "Customer"}</th><th>${isTr ? "Tutar" : "Total"}</th><th>${isTr ? "Durum" : "Status"}</th><th>${isTr ? "İşlem" : "Actions"}</th></tr></thead>
              <tbody>
                ${quotes.map((q) => `<tr>
                  <td><strong style="white-space:nowrap">${esc(q.quote_no)}</strong><br/><span class="approval-meta" style="white-space:nowrap">${esc(String(q.created_at || "").slice(0, 10))}</span></td>
                  <td>${esc(q.customer_name)}</td>
                  <td style="white-space:nowrap"><strong>${Number(q.grand_total || 0).toLocaleString(isTr ? "tr-TR" : "en-US", { minimumFractionDigits: 2 })} ${esc(currSym[q.currency] || q.currency)}</strong></td>
                  <td>
                    <select class="qt-st-sel" data-qid="${q.id}">
                      ${["Taslak", "Gönderildi", "Onaylandı", "Reddedildi", "Süresi Doldu"].map((st) => `<option value="${st}" ${q.status === st ? "selected" : ""}>${st}</option>`).join("")}
                    </select>
                  </td>
                  <td>
                    <div style="display:flex;gap:4px">
                      <a href="/api/quotes/pdf?id=${q.id}" target="_blank" class="btn btn-teal btn-sm">PDF</a>
                      <button type="button" class="btn btn-danger btn-sm qt-del-btn" data-qid="${q.id}">${isTr ? "Sil" : "Del"}</button>
                    </div>
                  </td>
                </tr>`).join("") || `<tr><td colspan="5">${isTr ? "Henüz kaydedilmiş teklif yok." : "No quotes saved yet."}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    const refreshLiveTotals = () => {
      const nt = calcTotals();
      if ($("qtSub")) $("qtSub").textContent = fmt(nt.sub);
      if ($("qtDisc")) $("qtDisc").textContent = `-${fmt(nt.disc)}`;
      if ($("qtVat")) $("qtVat").textContent = fmt(nt.vat);
      if ($("qtGrand")) $("qtGrand").textContent = fmt(nt.grand);
    };
    $("qtCurr").onchange = () => { state.quoteCurr = $("qtCurr").value; renderQuotes(root); };
    $("qtLeadSel").onchange = () => {
      const l = leads.find((x) => x.business_name === $("qtLeadSel").value);
      if (!l) return;
      $("qtCustName").value = l.business_name || "";
      $("qtCustMail").value = l.email || "";
      $("qtCustPhone").value = l.phone || "";
      $("qtCustAddr").value = l.address || "";
    };
    if ($("qtInvPick")) {
      $("qtInvPick").onchange = () => {
        const it = invItems.find((x) => x.sku === $("qtInvPick").value);
        if (!it) return;
        state.quoteLines.push({ sku: it.sku, name: it.name, qty: 1, unit: it.unit || "ADET", unit_price: Number(it.sale_price || 0), discount_pct: 0, vat_rate: 20 });
        renderQuotes(root);
      };
    }
    $("qtAddLineBtn").onclick = () => {
      state.quoteLines.push({ sku: "", name: "", qty: 1, unit: "ADET", unit_price: 0, discount_pct: 0, vat_rate: 20 });
      renderQuotes(root);
    };
    root.querySelectorAll(".qt-in").forEach((el) => {
      el.oninput = () => {
        const idx = Number(el.dataset.i);
        const k = el.dataset.k;
        state.quoteLines[idx][k] = ["qty", "unit_price", "discount_pct", "vat_rate"].includes(k) ? Number(el.value || 0) : el.value;
        refreshLiveTotals();
      };
    });
    root.querySelectorAll(".qt-rm-btn").forEach((btn) => {
      btn.onclick = () => {
        state.quoteLines.splice(Number(btn.dataset.i), 1);
        if (!state.quoteLines.length) state.quoteLines.push({ sku: "", name: "", qty: 1, unit: "ADET", unit_price: 0, discount_pct: 0, vat_rate: 20 });
        renderQuotes(root);
      };
    });
    $("qtSaveBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/quotes", {
          customer_name: $("qtCustName").value,
          customer_tax_id: $("qtCustTax").value,
          customer_email: $("qtCustMail").value,
          customer_phone: $("qtCustPhone").value,
          customer_address: $("qtCustAddr").value,
          currency: $("qtCurr").value,
          valid_until: $("qtValid").value,
          payment_terms: $("qtTerms").value,
          notes: $("qtNotes").value,
          items: state.quoteLines,
        });
        state.bootstrap.quotes = res.quotes;
        state.quoteLines = [{ sku: "", name: "", qty: 1, unit: "ADET", unit_price: 0, discount_pct: 0, vat_rate: 20 }];
        showToast(res.message || "Teklif kaydedildi.", "success");
        renderQuotes(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
    root.querySelectorAll(".qt-st-sel").forEach((sel) => {
      sel.onchange = async () => {
        try {
          const res = await apiPost("/api/quotes/status", { id: Number(sel.dataset.qid), status: sel.value });
          state.bootstrap.quotes = res.quotes;
          if (res.leads) state.bootstrap.leads = res.leads;
          showToast(res.message || "Durum güncellendi.", "success");
          updateChrome();
          renderQuotes(root);
        } catch (e) {
          showToast(e.message, true);
        }
      };
    });
    root.querySelectorAll(".qt-del-btn").forEach((btn) => {
      btn.onclick = async () => {
        if (!window.confirm(isTr ? "Bu teklifi silmek istiyor musunuz?" : "Delete this quote?")) return;
        try {
          const res = await apiPost("/api/quotes/delete", { id: Number(btn.dataset.qid) });
          state.bootstrap.quotes = res.quotes;
          showToast(isTr ? "Teklif silindi." : "Quote deleted.", "success");
          renderQuotes(root);
        } catch (e) {
          showToast(e.message, true);
        }
      };
    });
  }

  // ── 5. Lead Discovery (Overpass Pro + OSM + Google Maps) ────
  const QUICK_SECTORS = [
    { label: "Mimarlık Ofisi", q: "Mimarlık ofisi İstanbul | 25", sub: "İç mimar & tasarım" },
    { label: "Makina / CNC", q: "Makina CNC fabrika İstanbul | 25", sub: "Sanayi & üretim" },
    { label: "Lojistik & Nakliye", q: "Lojistik depo İstanbul | 25", sub: "Kargo & taşımacılık" },
    { label: "İnşaat & Taahhüt", q: "İnşaat müteahhit Ankara | 25", sub: "Yapı & proje" },
    { label: "Otel & Turizm", q: "Otel konaklama Antalya | 25", sub: "Turizm tesisleri" },
    { label: "Sağlık / Klinik", q: "Klinik diş İstanbul | 25", sub: "Özel sağlık merkezleri" },
    { label: "Otomotiv & Servis", q: "Otomotiv servis yedek parça Bursa | 25", sub: "Bayi & servis" },
    { label: "Mobilya & Dekor", q: "Mobilya dekorasyon İzmir | 25", sub: "Showroom & üretim" },
  ];

  function _scrapeTableRowsHtml(items) {
    const isTr = currentLang() === "tr";
    if (!items.length) {
      return `<tr><td colspan="5">${isTr ? "Aday firmaları görmek için bir sektör araması başlatın." : "Run a discovery query to populate candidates here."}</td></tr>`;
    }
    return items
      .map(
        (it) => `<tr>
          <td><strong>${esc(it.business_name)}</strong>${it.group_name ? `<br/><span class="approval-meta">${esc(it.group_name)}</span>` : ""}</td>
          <td>${scoreBadge(it.score)}</td>
          <td>${esc(it.email && it.email !== "Not found" ? it.email : "-")}</td>
          <td>${esc(it.phone && it.phone !== "Unavailable" ? it.phone : "-")}</td>
          <td>${esc(it.website || "-")}</td>
        </tr>`
      )
      .join("");
  }

  function renderScrape(root) {
    const isTr = currentLang() === "tr";
    const st = state.bootstrap.scrape_status || {};
    const appSt = state.bootstrap.app_settings || {};
    const defaultRegion = `${(appSt.search_country || "TR").toUpperCase()}:${(appSt.search_lang || "tr").toLowerCase()}`;
    const items = st.items || [];
    const prefill = state.pendingScrapeQuery || "Mimarlık ofisi İstanbul | 25";
    state.pendingScrapeQuery = "";

    root.innerHTML = `
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${esc(tr("sc_title", "B2B Müşteri Keşfi"))}</h3>
            <span class="badge badge-ok">Overpass Pro + 6 İşçi</span>
          </div>
          <label class="full-label">
            ${esc(tr("sc_queries_lbl", "Sıralı Sorgular & Firma Sayısı (Sorgu | Adet, satır satır)"))}
            <textarea id="scQueries" rows="4" placeholder="Mimarlık ofisi İstanbul | 25&#10;Makina CNC Bursa | 20&#10;Architecture studio Berlin | 15">${esc(prefill)}</textarea>
          </label>
          <div class="form-grid" style="margin-top:10px">
            <label>${esc(tr("sc_region_lbl", "Hedef Ülke / Dil"))}
              <select id="scRegion">
                ${[
                  ["TR:tr", "Türkiye (TR / tr)"],
                  ["DE:de", "Almanya / Germany (DE / de)"],
                  ["GB:en", "İngiltere / UK (GB / en)"],
                  ["US:en", "ABD / USA (US / en)"],
                  ["AE:en", "BAE / Dubai (AE / en)"],
                  ["FR:fr", "Fransa / France (FR / fr)"],
                  ["NL:nl", "Hollanda / Netherlands (NL / nl)"],
                  ["IT:it", "İtalya / Italy (IT / it)"],
                  ["ES:es", "İspanya / Spain (ES / es)"],
                ].map(([v, l]) => `<option value="${v}" ${defaultRegion === v ? "selected" : ""}>${l}</option>`).join("")}
              </select>
            </label>
            <label>${esc(tr("sc_engine_lbl", "Keşif Motoru"))}
              <select id="scEngine">
                <option value="overpass" selected>OSM Overpass Pro (${isTr ? "Hızlı / Ücretsiz" : "Fast / Free"})</option>
                <option value="osm">OpenStreetMap Nominatim</option>
                <option value="maps">Google Maps (Selenium)</option>
              </select>
            </label>
            <label>${esc(tr("sc_quota_lbl", "Varsayılan Adet"))}
              <input id="scQuota" type="number" min="1" max="100" value="25" />
            </label>
          </div>
          <label class="check-line"><input id="scAutoSave" type="checkbox" checked /> ${esc(tr("sc_autosave_lbl", "Bulunan firmaları otomatik olarak SQLite CRM'e kaydet"))}</label>
          <div class="toolbar-row" style="margin-top:12px">
            <button id="scStartBtn" class="btn btn-primary" type="button" ${st.running ? "disabled" : ""}>${esc(tr("sc_start_btn", "Keşfi Başlat"))}</button>
            <button id="scStopBtn" class="btn btn-danger" type="button" ${st.running ? "" : "disabled"}>${esc(tr("sc_stop_btn", "Durdur"))}</button>
          </div>
          <p class="status-note" id="scStatusLine" style="margin-top:10px">${esc((!st.status || st.status === "Idle") ? (isTr ? "Hazır" : "Idle") : st.status)}</p>
          <div style="margin-top:12px;padding-top:10px;border-top:1px solid #edf1f6">
            <div style="font-size:11.5px;font-weight:700;color:var(--bx-muted);margin-bottom:6px">${isTr ? "Tek Tık Sektör Şablonları" : "Quick Sector Presets"}</div>
            <div class="sector-chip-grid">
              ${QUICK_SECTORS.map((s) => `<button type="button" class="sector-chip sc-quick-sector" data-q="${esc(s.q)}"><strong>${esc(s.label)}</strong><span>${esc(s.sub)}</span></button>`).join("")}
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${esc(tr("sc_results_title", "Bulunan Aday Firmalar"))} (<span id="scResultsCount">${items.length}</span>)</h3>
            <button id="scPushMapBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("sc_view_map_btn", "3D Haritada Gör"))}</button>
          </div>
          <div class="table-wrap">
            <table class="bx-table">
              <thead><tr><th>${esc(tr("th_business", "İşletme"))}</th><th>${esc(tr("th_score", "Skor"))}</th><th>${esc(tr("th_email", "E-posta"))}</th><th>${esc(tr("th_phone", "Telefon"))}</th><th>${esc(tr("th_website", "Web Sitesi"))}</th></tr></thead>
              <tbody id="scResultsBody">${_scrapeTableRowsHtml(items)}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll(".sc-quick-sector").forEach((btn) => {
      btn.onclick = () => {
        const ta = $("scQueries");
        if (ta) ta.value = btn.dataset.q;
        if ($("scEngine")) $("scEngine").value = "overpass";
      };
    });
    $("scStartBtn").onclick = async () => {
      try {
        const regVal = ($("scRegion") && $("scRegion").value) || "TR:tr";
        const [searchCountry, searchLang] = regVal.split(":");
        const res = await apiPost("/api/scrape/start", {
          queries: $("scQueries").value,
          engine: $("scEngine").value,
          count: Number($("scQuota").value || 25),
          search_country: searchCountry || "TR",
          search_lang: searchLang || "tr",
          auto_save: $("scAutoSave").checked,
        });
        state.bootstrap.scrape_status = res.status;
        if ($("scStartBtn")) $("scStartBtn").disabled = true;
        if ($("scStopBtn")) $("scStopBtn").disabled = false;
        if ($("scStatusLine")) $("scStatusLine").textContent = res.status.status || "";
        startScrapePolling();
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("scStopBtn").onclick = async () => {
      await apiPost("/api/scrape/stop", {});
      showToast(isTr ? "Durdurma sinyali gönderildi." : "Stop signal sent to discovery worker.");
    };
    $("scPushMapBtn").onclick = () => navigate("map");
    if (st.running) startScrapePolling();
  }

  function startScrapePolling() {
    clearInterval(state.scrapePollTimer);
    state.scrapePollTimer = setInterval(async () => {
      if (state.view !== "scrape") {
        clearInterval(state.scrapePollTimer);
        return;
      }
      try {
        const st = await apiGet("/api/scrape/status");
        state.bootstrap.scrape_status = st;
        // Update ONLY status & results DOM so user textarea edits are never wiped!
        if ($("scStatusLine")) $("scStatusLine").textContent = st.status || "";
        if ($("scResultsCount")) $("scResultsCount").textContent = String((st.items || []).length);
        if ($("scResultsBody")) $("scResultsBody").innerHTML = _scrapeTableRowsHtml(st.items || []);
        if ($("scStartBtn")) $("scStartBtn").disabled = Boolean(st.running);
        if ($("scStopBtn")) $("scStopBtn").disabled = !st.running;
        if (!st.running) {
          clearInterval(state.scrapePollTimer);
          const bs = await apiGet("/api/bootstrap");
          state.bootstrap = bs;
          updateChrome();
        }
      } catch (_) {}
    }, 1800);
  }

  // ── 6. OpenFreeMap 3D Territory View + ERP Command Center ───
  function _parseRegionLabel(address) {
    const raw = String(address || "").trim();
    if (!raw || raw === "Unavailable") return "Belirtilmemiş";
    const parts = raw.split(",").map((p) => p.trim()).filter(Boolean);
    return parts.length >= 2 ? parts[parts.length - 1] : parts[0];
  }

  function renderMap(root) {
    const isTr = currentLang() === "tr";
    const bs = state.bootstrap || {};
    const allLeads = bs.leads || [];
    const leads = allLeads.filter((l) => state.mapStageFilter === "All" || (l.stage || "New") === state.mapStageFilter);
    const geoLeads = leads.filter((l) => l.lat != null && l.lng != null);
    const unlocatedCount = allLeads.length - allLeads.filter((l) => l.lat != null && l.lng != null).length;
    const coveragePct = allLeads.length ? Math.round(((allLeads.length - unlocatedCount) / allLeads.length) * 100) : 0;
    const totalVal = geoLeads.reduce((s, l) => s + Number(l.estimated_value || 0), 0);
    const avgScore = geoLeads.length ? Math.round(geoLeads.reduce((s, l) => s + Number(l.score || 0), 0) / geoLeads.length) : 0;
    const hotCount = geoLeads.filter((l) => Number(l.score || 0) >= 70).length;

    const byRegion = {};
    geoLeads.forEach((l) => {
      const reg = _parseRegionLabel(l.address);
      byRegion[reg] = byRegion[reg] || { region: reg, count: 0, hot: 0, value: 0, first: l };
      byRegion[reg].count += 1;
      if (Number(l.score || 0) >= 70) byRegion[reg].hot += 1;
      byRegion[reg].value += Number(l.estimated_value || 0);
    });
    const regionRows = Object.values(byRegion).sort((a, b) => b.count - a.count || b.value - a.value).slice(0, 8);

    root.innerHTML = `
      <div class="map-pipeline-card">
        <div class="map-pipeline-bar">
          <div class="toolbar-row">
            <select id="mapStageSel" aria-label="${isTr ? "Aşamaya göre filtrele" : "Filter map pins by stage"}">
              <option value="All">${esc(tr("map_all_stages", "All Stages"))}</option>
              ${(bs.stages || []).map((s) => `<option value="${esc(s)}" ${state.mapStageFilter === s ? "selected" : ""}>${esc(stageLabel(s))}</option>`).join("")}
            </select>
            <select id="mapFocusSel">
              <option value="">${esc(tr("map_focus_ph", "Select lead to focus..."))}</option>
              ${leads.map((l) => `<option value="${esc(l.business_name)}">${esc(l.business_name)}</option>`).join("")}
            </select>
            <button id="mapFocusBtn" class="btn btn-turquoise btn-sm" type="button">${esc(tr("map_focus_btn", "Focus"))}</button>
            <button id="mapRouteBtn" class="btn btn-teal btn-sm" type="button">${esc(tr("map_route_btn", "Nearest Route"))}</button>
            <button id="mapGeocodeBtn" class="btn btn-aqua-ghost btn-sm" type="button">${esc(tr("map_geocode_btn", "Geocode Missing"))}</button>
            <button id="mapEnqueueBtn" class="btn btn-aqua-ghost btn-sm" type="button">${esc(tr("map_enqueue_btn", "Enqueue Visible"))} (${geoLeads.length})</button>
          </div>
          <a href="/map-viewer?lang=${currentLang()}" target="_blank" class="btn btn-aqua-ghost btn-sm">${esc(tr("map_open_fs", "Open Fullscreen Map"))}</a>
        </div>
      </div>
      <iframe id="mapFrame" class="map-frame" src="/map-viewer?lang=${currentLang()}&amp;t=${Date.now()}" title="OpenFreeMap 3D Territory Viewer"></iframe>

      <div class="territory-command">
        <div class="territory-kpi-strip">
          <div class="territory-kpi"><div class="territory-kpi-lbl">${isTr ? "Konumlu Firma" : "Mapped Firms"}</div><div class="territory-kpi-val">${geoLeads.length}</div></div>
          <div class="territory-kpi sky"><div class="territory-kpi-lbl">${isTr ? "Konum Kapsama" : "Coverage"}</div><div class="territory-kpi-val">%${coveragePct}</div></div>
          <div class="territory-kpi teal"><div class="territory-kpi-lbl">${isTr ? "Sıcak Fırsat (70+)" : "Hot Leads"}</div><div class="territory-kpi-val">${hotCount}</div></div>
          <div class="territory-kpi"><div class="territory-kpi-lbl">${isTr ? "Bölgesel Ciro" : "Territory Value"}</div><div class="territory-kpi-val">${Math.round(totalVal).toLocaleString(isTr ? "tr-TR" : "en-US")} ₺</div></div>
          <div class="territory-kpi sky"><div class="territory-kpi-lbl">${isTr ? "Ort. Skor" : "Avg Score"}</div><div class="territory-kpi-val">${avgScore}</div></div>
        </div>

        <div class="territory-grid">
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">${isTr ? "Şehir / Bölge Fırsat Dağılımı" : "Regional Pipeline Breakdown"}</h3>
              <span class="approval-meta">${isTr ? "Eksik konum:" : "Unlocated:"} ${unlocatedCount}</span>
            </div>
            <div class="table-wrap">
              <table class="bx-table">
                <thead><tr><th>${isTr ? "Bölge / Şehir" : "Region"}</th><th>${isTr ? "Firma" : "Firms"}</th><th>${isTr ? "Sıcak" : "Hot"}</th><th>${isTr ? "Tahmini Değer" : "Est. Value"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead>
                <tbody>
                  ${regionRows.map((r) => `<tr>
                    <td><strong>${esc(r.region)}</strong></td>
                    <td>${r.count}</td>
                    <td><span class="badge badge-info">${r.hot}</span></td>
                    <td>${Math.round(r.value).toLocaleString(isTr ? "tr-TR" : "en-US")} ₺</td>
                    <td><button type="button" class="btn btn-secondary btn-sm map-reg-focus" data-name="${esc(r.first.business_name)}">${isTr ? "Odaklan" : "Focus"}</button></td>
                  </tr>`).join("") || `<tr><td colspan="5">${isTr ? "Henüz konumlu kayıt yok. Sağdaki sektör kartlarıyla hızlıca Overpass Pro keşfi başlatabilirsiniz." : "No mapped records yet. Use sector cards on the right to start Overpass discovery."}</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3 class="card-title">${isTr ? "Sektör Hızlı Keşif (Overpass Pro)" : "Quick Sector Discovery"}</h3>
            </div>
            <p class="status-note" style="margin-bottom:8px">${isTr ? "Bir sektör seçin; Müşteri Keşfi ekranı otomatik Overpass Pro (anahtarsız, 6 işçili paralel tarama) ile açılsın." : "Pick a sector to open Discovery pre-loaded with Overpass Pro."}</p>
            <div class="sector-chip-grid">
              ${QUICK_SECTORS.map((s) => `<button type="button" class="sector-chip map-sector-jump" data-q="${esc(s.q)}"><strong>${esc(s.label)}</strong><span>${esc(s.sub)}</span></button>`).join("")}
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll(".map-reg-focus").forEach((btn) => {
      btn.onclick = async () => {
        const lead = geoLeads.find((l) => l.business_name === btn.dataset.name);
        if (!lead) return;
        await apiPost("/api/map/focus", { name: lead.business_name, lat: lead.lat, lng: lead.lng });
        $("mapFrame").contentWindow.location.reload();
        $("mapFrame").scrollIntoView({ behavior: "smooth", block: "center" });
      };
    });
    root.querySelectorAll(".map-sector-jump").forEach((btn) => {
      btn.onclick = () => {
        state.pendingScrapeQuery = btn.dataset.q;
        navigate("scrape");
      };
    });

    $("mapStageSel").onchange = (e) => {
      state.mapStageFilter = e.target.value;
      renderMap(root);
    };
    $("mapFocusBtn").onclick = async () => {
      const name = $("mapFocusSel").value;
      const lead = leads.find((l) => l.business_name === name);
      if (!lead) return;
      await apiPost("/api/map/focus", { name: lead.business_name, lat: lead.lat, lng: lead.lng });
      $("mapFrame").contentWindow.location.reload();
    };
    $("mapRouteBtn").onclick = async () => {
      const res = await apiPost("/api/map/route", { names: geoLeads.map((l) => l.business_name) });
      showToast(currentLang() === "tr" ? `${res.count} durak için en kısa rota oluşturuldu (${res.total_km || 0} km).` : `Route planned across ${res.count} stops.`, "success");
      $("mapFrame").contentWindow.location.reload();
    };
    $("mapGeocodeBtn").onclick = async () => {
      await apiPost("/api/map/geocode-missing", { limit: 25 });
      showToast(currentLang() === "tr" ? "Eksik konumlar arka planda çözümleniyor." : "Background geocoding started.");
    };
    $("mapEnqueueBtn").onclick = async () => {
      const eligible = geoLeads.filter((l) => (l.email || "").trim());
      if (!eligible.length) return showToast(currentLang() === "tr" ? "E-postası olan konumlu kayıt bulunamadı." : "No geocoded leads with email found.", true);
      try {
        const res = await apiPost("/api/mail/queue/enqueue", { items: eligible });
        showToast(currentLang() === "tr" ? `${res.added_report ? res.added_report.added : eligible.length} kayıt mail kuyruğuna eklendi.` : `Enqueued ${eligible.length} mapped leads.`, "success");
        await refreshBootstrap();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  }

  // ── 7. Mail Studio ──────────────────────────────────────────
  function renderMail(root) {
    const isTr = currentLang() === "tr";
    const bs = state.bootstrap;
    const prof = activeProfile();
    const tpls = bs.sector_templates || {};
    const firstKey = Object.keys(tpls)[0] || "general";
    const curTpl = tpls[firstKey] || {};
    const initialBody = formatTemplateBody(curTpl, prof.display_name || (isTr ? "Ekibimiz" : "Our Team"));

    root.innerHTML = `
      <div class="grid-split">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "E-posta Editörü" : "Mail Composer"}</h3>
            <span class="badge badge-info">${isTr ? "Gönderen:" : "Sender:"} ${esc(prof.smtp_email || (isTr ? "Ayarlardan tanımlayın" : "Configure in Settings"))}</span>
          </div>
          <div class="form-grid">
            <label>${isTr ? "Sektör Şablonu" : "Sector Template"}
              <select id="mlSector">
                ${Object.values(tpls)
                  .map((t) => `<option value="${esc(t.key)}">${esc(t.label)}</option>`)
                  .join("")}
              </select>
            </label>
            <label>${isTr ? "Düzen Formatı" : "Layout Format"}
              <select id="mlFormat">
                ${(bs.mail_formats || []).map((f) => `<option value="${esc(f)}" ${prof.default_mail_format === f ? "selected" : ""}>${esc(f)}</option>`).join("")}
              </select>
            </label>
          </div>
          <label class="full-label">${isTr ? "Konu Satırı" : "Subject Line"}<input id="mlSubject" type="text" placeholder="${isTr ? "Otomatik spintax konu için boş bırakın" : "Leave blank for rotated spintax subject"}" /></label>
          <label class="full-label" style="margin-top:8px">
            ${isTr ? "E-posta İçeriği ({business_name} ve {seçenek1|seçenek2} desteklenir)" : "Email Body ({business_name} & {option1|option2} supported)"}
            <textarea id="mlBody" rows="9">${esc(initialBody)}</textarea>
          </label>
          <div class="toolbar-row" style="margin-top:10px">
            <label class="check-line"><input id="mlLogo" type="checkbox" checked /> ${isTr ? "Logo ekle" : "Attach inline logo"}</label>
            <label class="check-line"><input id="mlPers" type="checkbox" checked /> ${isTr ? "Akıllı hitap" : "Smart greeting"}</label>
            <button id="mlSaveTplBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Şablonu Kaydet" : "Save Template"}</button>
            <button id="mlResetTplBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Varsayılana Dön" : "Reset Template"}</button>
          </div>
          <div class="toolbar-row" style="margin-top:12px">
            <button id="mlPreviewBtn" class="btn btn-primary btn-sm" type="button">${isTr ? "Önizleme Oluştur" : "Render Preview"}</button>
            <button id="mlSpamBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Spam Riski Kontrolü" : "Spam Risk Check"}</button>
            <button id="mlReviseBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Metni İyileştir" : "Polish Draft"}</button>
            <button id="mlSmtpCheckBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "SMTP Test" : "Test SMTP"}</button>
            <button id="mlTestBtn" class="btn btn-teal btn-sm" type="button">${isTr ? "Test Maili Gönder" : "Send Test Email"}</button>
            <button id="mlEnqueueAllBtn" class="btn btn-success btn-sm" type="button">${isTr ? "Uygun Kayıtları Kuyruğa Al" : "Enqueue Eligible Leads"}</button>
          </div>
          <div id="mlDiagnostics" class="status-note" style="margin-top:10px"></div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "Canlı HTML Önizleme" : "Live HTML Preview"}</h3>
            <button id="mlDnsBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "SPF / DMARC Kontrol" : "Check Domain SPF/DMARC"}</button>
          </div>
          <iframe id="mlPreviewFrame" class="mail-preview-frame" title="${isTr ? "E-posta HTML önizleme" : "Email HTML preview"}"></iframe>
        </div>
      </div>
    `;

    $("mlSector").onchange = () => {
      const t = (state.bootstrap.sector_templates || tpls)[$("mlSector").value];
      if (!t) return;
      $("mlBody").value = formatTemplateBody(t, prof.display_name || "Our Team");
      runPreview();
    };

    $("mlSaveTplBtn").onclick = async () => {
      const sec = $("mlSector").value;
      const cur = (state.bootstrap.sector_templates || tpls)[sec] || {};
      const lines = $("mlBody").value.split(/\r?\n/);
      const bullets = lines.filter((ln) => ln.trim().startsWith("- ")).map((ln) => ln.trim().slice(2).trim());
      const nonBullets = lines.filter((ln) => ln.trim() && !ln.trim().startsWith("- ")).map((ln) => ln.trim());
      const intro = nonBullets[0] || $("mlBody").value.trim();
      const closing = nonBullets.length > 1 ? nonBullets.slice(1).join("\n") : (cur.closing || "");
      try {
        const res = await apiPost("/api/templates/save", {
          sector: sec,
          title: $("mlSubject").value.trim() || cur.title || cur.label || sec,
          intro,
          bullets,
          closing,
        });
        state.bootstrap.sector_templates = res.sector_templates;
        showToast("Template saved to local overrides.", "success");
      } catch (e) {
        showToast(e.message, true);
      }
    };

    $("mlResetTplBtn").onclick = async () => {
      const sec = $("mlSector").value;
      try {
        const res = await apiPost("/api/templates/reset", { sector: sec });
        state.bootstrap.sector_templates = res.sector_templates;
        const t = (res.sector_templates || {})[sec] || res.template;
        if (t) {
          $("mlBody").value = formatTemplateBody(t, prof.display_name || "Our Team");
        }
        showToast("Template restored to default.", "success");
        runPreview();
      } catch (e) {
        showToast(e.message, true);
      }
    };

    const runPreview = async () => {
      try {
        const res = await apiPost("/api/mail/preview", {
          sector: $("mlSector").value,
          mail_format: $("mlFormat").value,
          subject: $("mlSubject").value,
          body_text: $("mlBody").value,
          attach_logo: $("mlLogo").checked,
          personalize: $("mlPers").checked,
        });
        $("mlPreviewFrame").srcdoc = res.html || `<pre>${esc(res.plain_text)}</pre>`;
        $("mlDiagnostics").textContent = `Preview subject: ${res.subject}`;
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("mlPreviewBtn").onclick = runPreview;

    $("mlSpamBtn").onclick = async () => {
      const res = await apiPost("/api/mail/spam-check", {
        subject: $("mlSubject").value,
        body_text: $("mlBody").value,
      });
      const a = res.analysis || {};
      $("mlDiagnostics").textContent = `Spam Risk: ${a.level || "Low"} (Safety: ${a.safety_score ?? 0}/100) — ${(a.warnings || []).join("; ") || "Clean B2B phrasing."}`;
    };

    $("mlReviseBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/mail/revise", { text: $("mlBody").value });
        $("mlBody").value = res.revised_text || $("mlBody").value;
        showToast("Draft updated.");
        runPreview();
      } catch (e) {
        showToast(e.message, true);
      }
    };

    $("mlTestBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/mail/send-test", {
          mail_format: $("mlFormat").value,
          attach_logo: $("mlLogo").checked,
          body_text: $("mlBody").value,
        });
        showToast(res.message || "Test email sent.", "success");
      } catch (e) {
        showToast(e.message, true);
      }
    };

    $("mlSmtpCheckBtn").onclick = async () => {
      try {
        showToast("Testing SMTP connection & authentication...");
        const res = await apiPost("/api/mail/test-connection", {});
        $("mlDiagnostics").textContent = res.message;
        showToast(res.message, "success");
      } catch (e) {
        $("mlDiagnostics").textContent = `SMTP Error: ${e.message}`;
        showToast(e.message, true);
      }
    };

    $("mlDnsBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/mail/health-check", {});
        const d = res.dns || {};
        const checksTxt = (d.checks || []).map((c) => `${c.name}: ${c.ok ? "OK" : "Missing"}`).join(", ");
        $("mlDiagnostics").textContent = `Domain ${d.domain || "-"} (${d.status || "-"}): ${checksTxt || d.error || ""}`;
      } catch (e) {
        showToast(e.message, true);
      }
    };

    $("mlEnqueueAllBtn").onclick = async () => {
      const leads = (state.bootstrap.leads || []).filter((l) => (l.email || "").trim());
      if (!leads.length) {
        showToast("No CRM leads with email addresses found.", true);
        return;
      }
      const res = await apiPost("/api/mail/queue/enqueue", {
        items: leads,
        subject: $("mlSubject").value,
        body_text: $("mlBody").value,
        mail_format: $("mlFormat").value,
        attach_logo: $("mlLogo").checked,
        personalize: $("mlPers").checked,
      });
      state.bootstrap.queue_status = res.queue || (await apiGet("/api/mail/queue/status"));
      const rep = res.added_report || {};
      const skippedTotal = (rep.skipped_cooldown || 0) + (rep.skipped_duplicate || 0) + (rep.skipped_bounced || 0) + (rep.skipped_invalid || 0);
      showToast(`Added ${rep.added || 0} leads to outbox queue (skipped ${skippedTotal}).`);
      updateChrome();
    };

    runPreview();
  }

  // ── 8. Outbox Queue & IMAP Tracker ──────────────────────────
  function renderQueue(root) {
    const isTr = currentLang() === "tr";
    const qs = state.bootstrap.queue_status || {};
    const qCounts = qs.counts || {};
    const qCfg = qs.config || {};
    const qState = qs.state || {};
    const im = state.bootstrap.imap_status || {};
    const items = qs.items || [];

    root.innerHTML = `
      <div class="health-strip">
        <div class="health-metrics">
          <div class="health-metric-item"><strong>${qCounts.pending || 0}</strong> ${isTr ? "Kuyrukta" : "Queued"}</div>
          <div class="health-metric-item"><strong>${qCounts.sent || 0}</strong> ${isTr ? "Gönderildi" : "Sent"}</div>
          <div class="health-metric-item"><strong>${qCounts.failed || 0}</strong> ${isTr ? "Hatalı" : "Failed"}</div>
          <div class="health-metric-item"><strong>${qCounts.bounced || 0}</strong> ${isTr ? "Geri Dönen" : "Bounced"}</div>
          <div class="health-metric-item"><strong>${qCounts.sent_today || 0}/${qCfg.daily_limit || 80}</strong> ${isTr ? "Günlük Kota" : "Daily Quota"}</div>
        </div>
        <div class="toolbar-row">
          <button id="qStartAutoBtn" class="btn btn-primary btn-sm" type="button" ${qState.running ? "disabled" : ""}>${isTr ? "Oto Gönderim Başlat" : "Start Auto Drip"}</button>
          <button id="qPauseBtn" class="btn btn-secondary btn-sm" type="button" ${qState.running ? "" : "disabled"}>${isTr ? "Duraklat" : "Pause"}</button>
          <button id="qSendOneBtn" class="btn btn-teal btn-sm" type="button">${isTr ? "Sıradakini Gönder" : "Send Next One"}</button>
          <button id="qRetryBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Hatalıları Tekrar Dene" : "Retry Failed"}</button>
          <button id="qClearBtn" class="btn btn-danger btn-sm" type="button">${isTr ? "Tamamlananları Temizle" : "Clear Completed"}</button>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "Giden E-posta Kuyruğu" : "Outbox Queue"}</h3>
            <a href="/api/mail/queue/eml" class="btn btn-secondary btn-sm">${isTr ? "Sıradaki .EML İndir" : "Download Next .EML"}</a>
          </div>
          <div class="table-wrap">
            <table class="bx-table">
              <thead><tr><th>${esc(tr("th_business", "İşletme"))}</th><th>${esc(tr("th_email", "E-posta"))}</th><th>${isTr ? "Durum" : "Status"}</th><th>${isTr ? "Detay" : "Detail"}</th></tr></thead>
              <tbody>
                ${items
                  .map(
                    (it) => `<tr>
                      <td><strong>${esc(it.business_name)}</strong></td>
                      <td>${esc(it.email)}</td>
                      <td><span class="badge">${esc(it.status)}</span></td>
                      <td class="approval-meta">${esc(it.error_msg || it.scheduled_at || "")}</td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="4">${isTr ? "Kuyruk boş. CRM veya Mail Stüdyosundan kayıt ekleyebilirsiniz." : "Outbox queue is empty. Enqueue leads from CRM or Mail Studio."}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "IMAP Yanıt & Geri Dönüş Takibi" : "IMAP Reply & Bounce Tracker"}</h3>
            <button id="imCheckBtn" class="btn btn-primary btn-sm" type="button">${isTr ? "Gelen Kutusunu Tara" : "Check Inbox Now"}</button>
          </div>
          <div class="kv-list">
            <div class="kv-key">${isTr ? "Son Tarama" : "Last Poll"}</div><div class="kv-val">${esc(im.last_check || (isTr ? "Henüz taranmadı" : "Never"))}</div>
            <div class="kv-key">${isTr ? "Geri Dönen (Bounce)" : "Detected Bounces"}</div><div class="kv-val">${im.bounces_marked || 0}</div>
            <div class="kv-key">${isTr ? "Bulunan Yanıtlar" : "Detected Replies"}</div><div class="kv-val">${im.replies_found || 0}</div>
            <div class="kv-key">${isTr ? "Son Durum" : "Last Summary"}</div><div class="kv-val">${esc(im.last_summary === "Idle" && isTr ? "Hazır" : (im.last_summary || (isTr ? "Hazır" : "Idle")))}</div>
          </div>
          <div class="toolbar-row" style="margin-top:12px">
            <button id="imTestBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "IMAP Bağlantı Testi" : "Test IMAP Connection"}</button>
            <button id="imToggleBtn" class="btn btn-secondary btn-sm" type="button">${im.auto_polling ? (isTr ? "Oto Taramayı Kapat" : "Disable Auto-Poll") : (isTr ? "Oto Taramayı Aç" : "Enable Auto-Poll")}</button>
          </div>
        </div>
      </div>
    `;

    $("qStartAutoBtn").onclick = async () => {
      try {
        await apiPost("/api/mail/queue/start", { mode: "auto", batch_size: 10 });
        showToast("Auto drip worker started.");
        refreshBootstrap();
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("qPauseBtn").onclick = async () => {
      await apiPost("/api/mail/queue/pause", {});
      showToast("Outbox worker paused.");
      refreshBootstrap();
    };
    $("qSendOneBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/mail/queue/send-one", {});
        showToast(res.message || "Sent queued message.");
        refreshBootstrap();
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("qRetryBtn").onclick = async () => {
      await apiPost("/api/mail/queue/retry-failed", {});
      showToast("Re-queued failed deliveries.");
      refreshBootstrap();
    };
    $("qClearBtn").onclick = async () => {
      await apiPost("/api/mail/queue/clear", { only_completed: true });
      showToast("Cleared completed queue items.");
      refreshBootstrap();
    };
    $("imCheckBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/imap/check-now", {});
        state.bootstrap.imap_status = res.imap_status;
        showToast("Inbox scanned.");
        updateChrome();
        renderQueue(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("imTestBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/imap/test", {});
        showToast(res.message || "IMAP connected.");
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("imToggleBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/imap/toggle-auto", { enabled: !im.auto_polling });
        state.bootstrap.imap_status = res.imap_status;
        updateChrome();
        renderQueue(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
  }

  // ── 9. SEO & GEO Audit ──────────────────────────────────────
  function renderSeo(root) {
    const isTr = currentLang() === "tr";
    const defUrl = defaultSiteDomain();
    const s = state.lastSeoData;
    const g = state.lastGeoData;

    root.innerHTML = `
      <div class="card" style="margin-bottom:14px">
        <div class="card-head"><h3 class="card-title">${isTr ? "Teknik SEO & GEO Hazırlık Denetimi" : "Technical SEO & GEO Readiness Audit"}</h3></div>
        <div class="toolbar-row">
          <input id="seoUrlInput" type="url" value="${esc(defUrl)}" style="flex:1;min-width:260px" placeholder="https://sirket.com" />
          <button id="seoRunBtn" class="btn btn-primary" type="button">${isTr ? "SEO + GEO Analiz Et" : "Analyze SEO + GEO"}</button>
        </div>
      </div>
      <div class="grid-2">
        <div class="card">
          <h4 class="card-title">${isTr ? "Teknik SEO Sinyalleri" : "Technical SEO Signals"}</h4>
          ${
            s
              ? `<div class="kv-list" style="margin-top:10px">
                  <div class="kv-key">${isTr ? "Başlık" : "Title"}</div><div class="kv-val">${esc(s.title || "-")}</div>
                  <div class="kv-key">${isTr ? "Güven Skoru" : "Trust Score"}</div><div class="kv-val"><strong>${s.trust_score || 0}/100</strong></div>
                  <div class="kv-key">${isTr ? "Altyapı" : "Tech Stack"}</div><div class="kv-val">${esc((s.tech_stack || []).join(", ") || (isTr ? "Standart HTML" : "Standard HTML"))}</div>
                  <div class="kv-key">${isTr ? "Ana Başlıklar (H1)" : "Headings (H1)"}</div><div class="kv-val">${esc((s.h1 || []).slice(0, 3).join(" | ") || "-")}</div>
                  <div class="kv-key">${isTr ? "Sektör Tahmini" : "Sector Hint"}</div><div class="kv-val">${esc(s.sector || (isTr ? "Genel" : "General"))}</div>
                </div>`
              : `<p class="approval-meta">${isTr ? "Meta başlıklar, H1 yapısı, altyapı ve güven skorunu görmek için analiz başlatın." : "Run an audit to inspect meta headers, H1 structure, tech stack, and trust score."}</p>`
          }
        </div>
        <div class="card">
          <h4 class="card-title">${isTr ? "Yapay Zeka Aramaları & GEO Uyumu" : "AI Search & GEO Readiness"}</h4>
          ${
            g
              ? `<div class="kv-list" style="margin-top:10px">
                  <div class="kv-key">${isTr ? "GEO Skoru" : "GEO Score"}</div><div class="kv-val"><strong>${g.geo_score ?? 0}/100</strong> (${esc(g.grade || "-")})</div>
                  <div class="kv-key">${isTr ? "Şema Türleri" : "Schemas"}</div><div class="kv-val">${esc((g.schema_types || []).join(", ") || (isTr ? "Tespit edilmedi" : "None detected"))}</div>
                  <div class="kv-key">${isTr ? "Öneriler" : "Recommendations"}</div><div class="kv-val">${esc((g.recommendations || []).slice(0, 3).join(" | ") || (isTr ? "Temiz yapı" : "Clean structure"))}</div>
                </div>`
              : `<p class="approval-meta">${isTr ? "JSON-LD Şema, llms.txt dosyası ve yapay zeka kaynakça uyumunu ölçer." : "Evaluates JSON-LD Schema, llms.txt availability, answer density, and citation structure."}</p>`
          }
        </div>
      </div>
    `;

    $("seoRunBtn").onclick = async () => {
      const targetUrl = $("seoUrlInput").value.trim();
      try {
        showToast("Running SEO and GEO inspection...");
        const [seoRes, geoRes] = await Promise.all([
          apiPost("/api/seo/competitor", { url: targetUrl }),
          apiPost("/api/seo/geo", { url: targetUrl }),
        ]);
        state.lastSeoData = seoRes.data;
        state.lastGeoData = geoRes.data;
        renderSeo(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
  }

  // ── 10. Company Compare (Global CRM Pickers + Technical Analysis) ──
  function renderCompare(root) {
    const isTr = currentLang() === "tr";
    const c = state.lastCompareData;
    const webLeads = ((state.bootstrap && state.bootstrap.leads) || []).filter((l) => /^https?:\/\//i.test(l.website || ""));
    const defA = state.cmpPrefillA || defaultSiteDomain();
    const defB = state.cmpPrefillB || (webLeads[1] ? webLeads[1].website : "https://example.org");
    const winA = c && c.a && c.b && Number(c.a.overall_score || 0) > Number(c.b.overall_score || 0);
    const winB = c && c.a && c.b && Number(c.b.overall_score || 0) > Number(c.a.overall_score || 0);
    const delta = c && c.a && c.b ? Math.abs(Number(c.a.overall_score || 0) - Number(c.b.overall_score || 0)) : 0;
    const winnerText = c && c.a && c.b
      ? (winA ? `${c.a.domain} (+${delta} ${isTr ? "puan önde" : "pts ahead"})` : winB ? `${c.b.domain} (+${delta} ${isTr ? "puan önde" : "pts ahead"})` : (isTr ? "Eşit Skor" : "Tie"))
      : (isTr ? "Dengeli" : "Balanced");

    root.innerHTML = `
      <div class="card" style="margin-bottom:14px">
        <div class="card-head">
          <h3 class="card-title">${isTr ? "Karşılıklı Küresel Firma & Teknik Analiz" : "Side-by-Side Company Benchmark"}</h3>
          <span class="approval-meta">${isTr ? "Haritadan seçilen veya dünyadan çekilen herhangi iki firmayı kıyaslayın" : "Benchmark any two firms discovered worldwide"}</span>
        </div>
        <div class="form-grid">
          <label>${isTr ? "Firma A Web Sitesi" : "Company A URL"}<input id="cmpUrlA" type="url" value="${esc(defA)}" /></label>
          <label>${isTr ? "Firma B Web Sitesi" : "Company B URL"}<input id="cmpUrlB" type="url" value="${esc(defB)}" /></label>
          ${webLeads.length ? `
          <label>${isTr ? "CRM'den Firma A Seç" : "Pick A from CRM"}
            <select id="cmpPickA"><option value="">${isTr ? "Seçin..." : "Select..."}</option>${webLeads.map((l) => `<option value="${esc(l.website)}">${esc(l.business_name)} (${esc(l.website)})</option>`).join("")}</select>
          </label>
          <label>${isTr ? "CRM'den Firma B Seç" : "Pick B from CRM"}
            <select id="cmpPickB"><option value="">${isTr ? "Seçin..." : "Select..."}</option>${webLeads.map((l) => `<option value="${esc(l.website)}">${esc(l.business_name)} (${esc(l.website)})</option>`).join("")}</select>
          </label>` : ""}
        </div>
        <div class="toolbar-row">
          <input id="cmpKw" type="text" placeholder="${isTr ? "İsteğe bağlı hedef anahtar kelime" : "Optional target keyword"}" style="flex:1" />
          <button id="cmpRunBtn" class="btn btn-primary" type="button">${isTr ? "Teknik Analizi Başlat" : "Compare Websites"}</button>
        </div>
      </div>
      ${
        c && c.a && c.b
          ? `<div class="compare-hero">
              <div class="card compare-side ${winA ? "winner" : ""}">
                <div class="compare-domain">${esc(c.a.domain || (isTr ? "Firma A" : "Company A"))} ${winA ? `<span class="badge badge-ok">${isTr ? "Lider" : "Leader"}</span>` : ""}</div>
                <div class="compare-score-big">${c.a.overall_score ?? "-"}</div>
                <div class="seat-meter-track" style="margin-top:6px"><div class="seat-meter-fill" style="width:${Math.min(100, Number(c.a.overall_score || 0))}%"></div></div>
              </div>
              <div class="compare-vs">VS</div>
              <div class="card compare-side ${winB ? "winner" : ""}">
                <div class="compare-domain">${esc(c.b.domain || (isTr ? "Firma B" : "Company B"))} ${winB ? `<span class="badge badge-ok">${isTr ? "Lider" : "Leader"}</span>` : ""}</div>
                <div class="compare-score-big">${c.b.overall_score ?? "-"}</div>
                <div class="seat-meter-track" style="margin-top:6px"><div class="seat-meter-fill" style="width:${Math.min(100, Number(c.b.overall_score || 0))}%"></div></div>
              </div>
            </div>
            <div class="card">
              <h4 class="card-title" style="margin-bottom:10px">${isTr ? "Teknik Skor Tablosu:" : "Head-to-Head Scorecard:"} <span class="winner">${esc(winnerText)}</span></h4>
              <div class="table-wrap">
                <table class="bx-table">
                  <thead><tr><th>${isTr ? "Ölçüt" : "Metric"}</th><th>${esc(c.a.domain)}</th><th>${esc(c.b.domain)}</th><th>${isTr ? "Öne Çıkan" : "Winner"}</th></tr></thead>
                  <tbody>
                    ${(c.matrix || [])
                      .map(
                        (m) => `<tr>
                          <td><strong>${esc(m.metric)}</strong></td>
                          <td class="${m.winner === "a" ? "win-cell-a" : ""}">${esc(m.a)}</td>
                          <td class="${m.winner === "b" ? "win-cell-b" : ""}">${esc(m.b)}</td>
                          <td>${esc(m.winner === "a" ? c.a.domain : m.winner === "b" ? c.b.domain : (isTr ? "Eşit" : "Tie"))}</td>
                        </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
            </div>`
          : `<div class="empty-box">${esc((c && c.error) || (isTr ? "Otorite, hız, GEO uyumu ve SEO meta verilerini yan yana kıyaslamak için iki web sitesi girin veya haritadan 'Kıyasla A/B' seçin." : "Enter two domains or pick 'Compare A/B' from OpenFreeMap."))}</div>`
      }
    `;

    if ($("cmpPickA")) $("cmpPickA").onchange = () => { if ($("cmpPickA").value) $("cmpUrlA").value = $("cmpPickA").value; };
    if ($("cmpPickB")) $("cmpPickB").onchange = () => { if ($("cmpPickB").value) $("cmpUrlB").value = $("cmpPickB").value; };
    $("cmpRunBtn").onclick = async () => {
      try {
        showToast(isTr ? "İki firma teknik olarak kıyaslanıyor..." : "Comparing both domains...");
        const res = await apiPost("/api/compare/companies", {
          url_a: $("cmpUrlA").value,
          url_b: $("cmpUrlB").value,
          keyword: $("cmpKw").value,
        });
        state.lastCompareData = res.data;
        renderCompare(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
  }

  // ── 11. Domain & Open-Source People/Authority Intelligence ──
  function renderDomain(root) {
    const isTr = currentLang() === "tr";
    const d = state.lastDomainData;
    const p = (d && d.people_intel) || state.lastPeopleIntel;
    const tr = (d && d.traffic) || {};
    const crt = tr.crtsh || {};
    const tranco = tr.tranco || {};
    const bl = (d && d.backlinks) || {};

    root.innerHTML = `
      <div class="card" style="margin-bottom:14px">
        <div class="card-head">
          <h3 class="card-title">${isTr ? "Açık Kaynak Alan Adı & Kişi İstihbaratı" : "Open-Source Domain & People Intelligence"}</h3>
          <span class="approval-meta">${isTr ? "Canlı RDAP, Tranco 1M, crt.sh SSL kayıtları, CommonCrawl ve Schema.org JSON-LD verileri" : "Live RDAP, Tranco Top 1M, crt.sh CT logs, CommonCrawl & Schema.org JSON-LD extraction"}</span>
        </div>
        <div class="toolbar-row">
          <input id="domUrl" type="url" value="${esc(defaultSiteDomain())}" style="flex:1;min-width:220px" />
          <input id="domKw" type="text" placeholder="${isTr ? "Anahtar kelime (isteğe bağlı)" : "SERP keyword (optional)"}" style="width:240px" />
          <button id="domRunBtn" class="btn btn-primary" type="button">${isTr ? "Canlı Verileri İncele" : "Inspect Live Open Data"}</button>
          <button id="domPeopleBtn" class="btn btn-teal" type="button">${isTr ? "Kişi & İletişim Çıkar" : "Extract People & Contacts"}</button>
        </div>
      </div>
      ${
        d
          ? `<div class="kpi-grid">
              <div class="kpi-card"><div class="kpi-label">${isTr ? "Teknik Otorite" : "Technical Authority"}</div><div class="kpi-value">${(d.authority && d.authority.da_score) ?? 0}</div><p class="approval-meta">${esc((d.authority && d.authority.level) || "")}</p></div>
              <div class="kpi-card"><div class="kpi-label">${isTr ? "Alan Adı Yaşı" : "RDAP / Archive Age"}</div><div class="kpi-value">${(d.age && d.age.age_years) ?? 0} ${isTr ? "yıl" : "yrs"}</div><p class="approval-meta">${esc((d.age && d.age.first_seen) || (isTr ? "Bilinmiyor" : "Unknown"))} (${esc((d.age && d.age.source) || "")})</p></div>
              <div class="kpi-card"><div class="kpi-label">${isTr ? "CommonCrawl Kayıtları" : "CommonCrawl Blocks"}</div><div class="kpi-value">${bl.commoncrawl_urls ?? bl.estimated_backlinks ?? 0}</div><p class="approval-meta">CMS: ${esc(tr.cms || (isTr ? "Ölçüldü" : "Measured"))}</p></div>
              <div class="kpi-card"><div class="kpi-label">${isTr ? "crt.sh Alt Alan Adı" : "crt.sh Subdomains"}</div><div class="kpi-value">${bl.ct_subdomains ?? crt.subdomain_count ?? 0}</div><p class="approval-meta">${crt.cert_count || 0} ${isTr ? "SSL sertifikası" : "SSL certs"}</p></div>
              <div class="kpi-card"><div class="kpi-label">${isTr ? "Tranco 1M Sırası" : "Tranco 1M Rank"}</div><div class="kpi-value">${tranco.ranked ? "#" + tranco.rank : (isTr ? "Sırasız" : "Unranked")}</div><p class="approval-meta">Sitemap: ${tr.sitemap_urls || 0} URL</p></div>
            </div>
            <div class="card" style="margin-bottom:14px">
              <div class="card-head"><h3 class="card-title">${isTr ? "Doğrulanmış Açık Kaynak Sinyalleri" : "Verified Open-Source Signals"}</h3></div>
              <ul class="rec-list">${(bl.sources || []).map((s) => `<li>${esc(s)}</li>`).join("") || `<li>${isTr ? "Henüz dış sinyal kaydedilmedi." : "No external signals recorded yet."}</li>`}</ul>
            </div>`
          : `<div class="empty-box" style="margin-bottom:14px">${isTr ? "RDAP kayıt yaşı, Tranco sırası, crt.sh SSL alt alan adları, CommonCrawl verisi ve iletişim kişilerini incelemek için canlı sorgu çalıştırın." : "Run a live lookup to inspect RDAP registration age, Tranco rank, crt.sh SSL subdomains, CommonCrawl footprint, and verified team contacts."}</div>`
      }
      ${
        p && !p.error
          ? `<div class="osint-grid">
              <div class="card">
                <div class="card-head"><h3 class="card-title">Extracted People (${(p.people || []).length})</h3></div>
                ${
                  (p.people || []).length
                    ? (p.people || []).map((per) => `<div class="approval-item"><div><div class="approval-title">${esc(per.name)}</div><div class="approval-meta">${esc(per.role)}${per.email ? " | " + esc(per.email) : ""}</div></div><span class="badge badge-info">${esc(per.source)}</span></div>`).join("")
                    : `<p class="approval-meta">No Schema.org Person entries declared on public pages.</p>`
                }
              </div>
              <div class="card">
                <div class="card-head"><h3 class="card-title">Verified Public Contacts</h3></div>
                <div class="kv-list">
                  <div class="kv-key">Emails</div><div class="kv-val">${esc((p.emails || []).join(", ") || "None found")}</div>
                  <div class="kv-key">Phones</div><div class="kv-val">${esc((p.phones || []).join(", ") || "None found")}</div>
                  <div class="kv-key">RDAP Registrar</div><div class="kv-val">${esc((p.rdap && p.rdap.registrar) || "Privacy-redacted")}</div>
                </div>
                <div class="chip-list" style="margin-top:10px">
                  ${(p.socials || [])
                    .filter((s) => safeExternalUrl(s && s.url))
                    .map((s) => `<a href="${esc(safeExternalUrl(s.url))}" target="_blank" rel="noopener noreferrer" class="data-chip">${esc(s.platform)}</a>`)
                    .join("")}
                </div>
              </div>
              <div class="card">
                <div class="card-head"><h3 class="card-title">CRM Action &amp; Checked Pages</h3></div>
                <p class="approval-meta">Audited ${(p.checked_pages || []).length} live page(s) from ${esc(p.domain)}:</p>
                <div class="chip-list">${(p.checked_pages || []).map((u) => `<span class="data-chip">${esc(u)}</span>`).join("")}</div>
                <button id="domSaveLeadBtn" class="btn btn-teal btn-sm" style="margin-top:12px" type="button">Save Extracted Contact to CRM</button>
              </div>
            </div>`
          : ""
      }
    `;

    $("domRunBtn").onclick = async () => {
      try {
        showToast("Querying RDAP, crt.sh, Tranco & CommonCrawl...");
        const res = await apiPost("/api/domain/analyze", {
          url: $("domUrl").value,
          keyword: $("domKw").value,
        });
        state.lastDomainData = res.data;
        state.lastPeopleIntel = res.data.people_intel || null;
        renderDomain(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };

    $("domPeopleBtn").onclick = async () => {
      try {
        showToast("Extracting verified people, JSON-LD & public contacts...");
        const res = await apiPost("/api/intel/people", { url: $("domUrl").value });
        state.lastPeopleIntel = res;
        if (state.lastDomainData) state.lastDomainData.people_intel = res;
        renderDomain(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };

    if ($("domSaveLeadBtn") && p) {
      $("domSaveLeadBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/leads", {
            business_name: p.domain,
            email: (p.emails || [])[0] || "",
            phone: (p.phones || [])[0] || "",
            website: p.url || $("domUrl").value,
            stage: "New",
            source: "open_intel",
            notes: (p.people || []).map((per) => `${per.name} (${per.role})`).join("; "),
          });
          state.bootstrap.leads = res.leads;
          updateChrome();
          showToast(`Saved ${p.domain} with verified public contacts to CRM.`, "success");
        } catch (err) {
          showToast(err.message, true);
        }
      };
    }
  }

  // ── 12. Regional Competitor Audit ───────────────────────────
  function renderCompetitors(root) {
    const cs = state.bootstrap.competitor_status || {};
    const defaultCity = (state.bootstrap.app_settings && state.bootstrap.app_settings.default_city) || "Austin";
    const items = cs.items || [];

    root.innerHTML = `
      <div class="card" style="margin-bottom:14px">
        <div class="card-head"><h3 class="card-title">${esc(tr("rk_title", "Regional Competitor Discovery & PDF Report"))}</h3></div>
        <div class="toolbar-row">
          <input id="rkQuery" type="text" placeholder="${esc(tr("rk_query_ph", "Niche query"))}" value="${esc(cs.query || "")}" style="flex:1 1 200px;min-width:160px" />
          <input id="rkCity" type="text" placeholder="${esc(tr("rk_city_ph", "City"))}" value="${esc(cs.city || defaultCity)}" style="width:170px;min-width:130px" />
          <button id="rkStartBtn" class="btn btn-primary" type="button" ${cs.running ? "disabled" : ""}>${esc(tr("rk_start_btn", "Audit Competitors"))}</button>
          <a href="/api/competitors/pdf-download" target="_blank" class="btn btn-secondary">${esc(tr("rk_pdf_btn", "Export PDF"))}</a>
        </div>
        <p class="status-note" style="margin-top:8px">${esc(cs.status || "Idle")}</p>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table class="bx-table">
            <thead><tr><th>${esc(tr("rk_th_comp", "Competitor"))}</th><th>${esc(tr("rk_th_rating", "Rating"))}</th><th>${esc(tr("rk_th_web", "Website"))}</th><th>${esc(tr("rk_th_str", "Strengths"))}</th></tr></thead>
            <tbody>
              ${items
                .map(
                  (it) => `<tr>
                    <td><strong>${esc(it.company || "-")}</strong><div class="approval-meta">${esc(it.address || "")}</div></td>
                    <td>${esc(it.rating || "-")} (${esc(it.review_count || 0)})</td>
                    <td>${esc(it.website || "-")}</td>
                    <td>${esc((it.strengths || []).join(", ") || "-")}</td>
                  </tr>`
                )
                .join("") || `<tr><td colspan="4">${esc(tr("rk_empty", "Run a regional audit to inspect competitors and push pins to OpenFreeMap."))}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    $("rkStartBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/competitors/start", {
          query: $("rkQuery").value,
          city: $("rkCity").value,
        });
        state.bootstrap.competitor_status = res.status;
        startCompetitorPolling();
        renderCompetitors(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
    if (cs.running) startCompetitorPolling();
  }

  function startCompetitorPolling() {
    clearInterval(state.competitorPollTimer);
    state.competitorPollTimer = setInterval(async () => {
      try {
        const cs = await apiGet("/api/competitors/status");
        state.bootstrap.competitor_status = cs;
        if (!cs.running) clearInterval(state.competitorPollTimer);
        if (state.view === "competitors") renderCompetitors($("viewRoot"));
      } catch (_) {}
    }, 1800);
  }

  // ── 13. AI Site Chat ────────────────────────────────────────
  function renderChat(root) {
    const isTr = currentLang() === "tr";
    root.innerHTML = `
      <div class="card" style="margin-bottom:14px">
        <div class="card-head"><h3 class="card-title">${isTr ? "AI Web Sitesi Araştırma Asistanı" : "AI Website Research Assistant"}</h3></div>
        <div class="toolbar-row">
          <input id="chUrl" type="url" value="${esc(state.loadedChatUrl || defaultSiteDomain())}" style="flex:1" placeholder="https://hedeffirma.com" />
          <button id="chLoadBtn" class="btn btn-primary" type="button">${isTr ? "Site İçeriğini Yükle" : "Load Website Text"}</button>
        </div>
      </div>
      <div class="card">
        <div class="rec-list" id="chMessages" style="max-height:320px;overflow:auto;margin-bottom:12px">
          ${state.chatHistory
            .map(
              (m) => `<div class="approval-item">
                <div>
                  <div class="approval-meta">${m.role === "user" ? (isTr ? "SİZ" : "YOU") : (isTr ? "AI ASİSTAN" : "AI ASSISTANT")}</div>
                  <div class="timeline-text">${esc(m.content)}</div>
                </div>
              </div>`
            )
            .join("") || `<div class="empty-box">${isTr ? "Bir firma adresi yükleyin ve hizmetleri, hedef kitlesi veya satış stratejisi hakkında sorular sorun." : "Load a target company URL and ask strategic B2B sales or positioning questions."}</div>`}
        </div>
        <div class="toolbar-row">
          <input id="chAskInput" type="text" placeholder="${isTr ? "Bu firma ne hizmet veriyor, nasıl teklif sunmalıyız?" : "What services does this firm offer and how should we pitch them?"}" style="flex:1" />
          <button id="chAskBtn" class="btn btn-teal" type="button">${isTr ? "AI'a Sor" : "Ask AI"}</button>
        </div>
      </div>
    `;

    $("chLoadBtn").onclick = async () => {
      try {
        const res = await apiPost("/api/chat/load-site", { url: $("chUrl").value });
        state.loadedChatUrl = res.url;
        state.chatHistory = [];
        showToast(isTr ? `${res.title} sayfasından ${res.char_count} karakter yüklendi.` : `Loaded ${res.char_count} characters from ${res.title}`, "success");
        renderChat(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
    const sendAsk = async () => {
      const q = $("chAskInput").value.trim();
      if (!q) return;
      try {
        const res = await apiPost("/api/chat/ask", {
          url: state.loadedChatUrl || $("chUrl").value,
          history: state.chatHistory,
          question: q,
        });
        state.chatHistory.push({ role: "user", content: q });
        state.chatHistory.push({ role: "assistant", content: res.answer });
        renderChat(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };
    $("chAskBtn").onclick = sendAsk;
    $("chAskInput").onkeydown = (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        sendAsk();
      }
    };
  }

  // ── 13b. Integrations Catalog, Dedicated API Modal & Webhook Tester ──
  function openIntegrationModal(item) {
    const isTr = currentLang() === "tr";
    const dlg = $("integrationDialog");
    if (!dlg || !item) return;
    const statuses = (state.bootstrap && state.bootstrap.integration_statuses) || {};
    const st = statuses[item.id] || {};
    const fields = item.credential_fields || [];
    state.activeIntegration = item;

    $("intDialogTitle").textContent = item.name;
    $("intDialogSub").textContent = `${item.protocol || ""} — ${isTr ? (item.summary_tr || item.summary_en) : item.summary_en}`;
    $("btnCloseInt").textContent = isTr ? "Kapat" : "Close";
    $("btnTestInt").textContent = isTr ? "Bağlantıyı Test Et" : "Test Connection";
    $("btnSaveInt").textContent = isTr ? "Kaydet" : "Save";
    $("intDialogFeedback").style.display = "none";

    $("intDialogStatusBar").innerHTML = `
      <span>${isTr ? "Durum:" : "Status:"} <strong>${st.configured ? (isTr ? "Yapılandırıldı" : "Configured") : (isTr ? "Henüz kurulmadı" : "Not configured")}</strong>${st.hint ? ` (${esc(st.hint)})` : ""}</span>
      <span class="approval-meta">${isTr ? "Bilgiler yalnızca bu bilgisayarda yerel olarak saklanır, GitHub'a gönderilmez." : "Stored locally on this computer only, never pushed to GitHub."}</span>
    `;

    $("intDialogFields").innerHTML = fields.map((f) => {
      const label = isTr ? (f.label_tr || f.label_en) : (f.label_en || f.label_tr);
      const val = f.type === "password" ? "" : (st[f.key] != null && st[f.key] !== "" ? String(st[f.key]) : (f.default || ""));
      if (f.type === "select") {
        const opts = (f.options || []).map(([ov, ol]) => `<option value="${esc(ov)}">${esc(ol)}</option>`).join("");
        return `<label>${esc(label)}<select class="int-cred-inp" data-key="${esc(f.key)}">${opts}</select></label>`;
      }
      const ph = f.type === "password" && st.configured ? (isTr ? "Değiştirmek için yeni değer girin" : "Enter new value to replace") : (f.placeholder || "");
      return `<label>${esc(label)}<input class="int-cred-inp" data-key="${esc(f.key)}" type="${esc(f.type || "text")}" value="${esc(val)}" placeholder="${esc(ph)}" autocomplete="off" /></label>`;
    }).join("") || `<p class="status-note">${isTr ? "Bu bağlayıcı için ek anahtar gerekmiyor." : "No extra credentials required."}</p>`;

    if (!dlg.open) dlg.showModal();
  }

  function collectIntegrationFields() {
    const out = {};
    document.querySelectorAll(".int-cred-inp").forEach((el) => {
      out[el.dataset.key] = el.value || "";
    });
    return out;
  }

  function renderIntegrations(root) {
    const cat = (state.bootstrap && state.bootstrap.integrations_catalog) || { counts: { total: 0, ready: 0, bridge: 0, enterprise: 0 }, items: [] };
    const statuses = (state.bootstrap && state.bootstrap.integration_statuses) || {};
    const counts = cat.counts || {};
    const items = (cat.items || []).filter((it) => state.intTier === "all" || it.tier === state.intTier);
    const isTr = currentLang() === "tr";

    const connectedCount = Object.values(statuses).filter((s) => s && s.configured).length;
    const tierClass = (tier) => (tier === "ready" ? "badge-ok" : tier === "bridge" ? "badge-info" : "badge-muted");
    const tierLabel = (tier) => (tier === "ready" ? tr("tier_ready", "Ready") : tier === "bridge" ? tr("tier_bridge", "Webhook / Bridge") : tr("tier_enterprise", "Enterprise / Closed"));

    root.innerHTML = `
      <div class="int-summary-row">
        <div class="kpi-card"><div class="kpi-label">${esc(tr("int_filter_all", "All"))}</div><div class="kpi-value">${counts.total || 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(isTr ? "Bağlı / Kayıtlı" : "Configured")}</div><div class="kpi-value" style="color:var(--bx-ok)">${connectedCount}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(tr("int_filter_bridge", "Webhook"))}</div><div class="kpi-value" style="color:#436c9e">${counts.bridge || 0}</div></div>
      </div>

      <div class="card">
        <div class="card-head" style="flex-wrap:wrap;gap:10px">
          <div style="min-width:0">
            <h3 class="card-title">${esc(tr("int_title", "Integrations Catalog"))}</h3>
            <p class="status-note" style="margin:4px 0 0">${esc(tr("int_subtitle", ""))}</p>
          </div>
          <div class="segmented">
            <button type="button" class="int-tier-btn ${state.intTier === "all" ? "active" : ""}" data-tier="all">${esc(tr("int_filter_all", "All"))}</button>
            <button type="button" class="int-tier-btn ${state.intTier === "ready" ? "active" : ""}" data-tier="ready">${esc(tr("int_filter_ready", "Ready"))}</button>
            <button type="button" class="int-tier-btn ${state.intTier === "bridge" ? "active" : ""}" data-tier="bridge">${esc(tr("int_filter_bridge", "Webhook"))}</button>
          </div>
        </div>
        <div class="hook-explainer">
          <strong>${esc(tr("int_hook_title", "What is a Hook (Webhook)?"))}</strong> ${esc(tr("int_hook_body", ""))}
        </div>
        <div class="int-grid">
          ${items
            .map((it) => {
              const st = statuses[it.id] || {};
              return `<div class="int-card">
                <div class="int-card-head">
                  <div>
                    <div class="int-name">${esc(it.name)}</div>
                    <div class="int-proto">${esc(it.protocol || "")}</div>
                  </div>
                  <span class="badge ${st.configured ? "badge-ok" : tierClass(it.tier)}">${esc(st.configured ? tr("int_connected", "Connected") : tierLabel(it.tier))}</span>
                </div>
                <div class="int-desc">${esc(isTr ? (it.summary_tr || it.summary_en) : it.summary_en)}</div>
                <div class="int-card-foot">
                  <span class="approval-meta">${st.configured ? esc(st.hint || tr("int_connected", "Connected")) : (it.open_model ? (isTr ? "Açık / Yerel Uyumlu" : "Open / Local Ready") : esc(it.category || ""))}</span>
                  <div style="display:flex;gap:6px;flex-wrap:wrap">
                    <button type="button" class="btn btn-primary btn-sm int-cfg-btn" data-id="${esc(it.id)}">${esc(tr("int_configure", "Configure API"))}</button>
                    ${it.setup_view && it.setup_view !== "integrations" && it.setup_view !== "settings"
                      ? `<button type="button" class="btn btn-secondary btn-sm int-go-btn" data-view="${esc(it.setup_view)}">${isTr ? "Panele Git" : "Open"}</button>`
                      : ""}
                  </div>
                </div>
              </div>`;
            })
            .join("")}
        </div>
      </div>

      <div class="card" style="margin-top:16px">
        <div class="card-head">
          <h3 class="card-title">${esc(tr("int_webhook_title", "Slack / Microsoft Teams / Webhook Ping"))}</h3>
        </div>
        <p class="status-note" style="margin-bottom:10px">${esc(tr("int_webhook_note", ""))}</p>
        <div class="form-grid">
          <label>Webhook URL<input id="intWebhookUrl" type="url" placeholder="https://hooks.slack.com/services/..." /></label>
          <label>${isTr ? "Test Mesajı" : "Message"}<input id="intWebhookMsg" type="text" value="Findix 24 test alert: CRM &amp; team link verified." /></label>
        </div>
        <div class="toolbar-row" style="margin-top:8px">
          <button id="intWebhookSendBtn" class="btn btn-primary btn-sm" type="button">${esc(tr("int_webhook_btn", "Send Test Ping"))}</button>
          <span id="intWebhookStatus" class="status-note"></span>
        </div>
      </div>
    `;

    root.querySelectorAll(".int-tier-btn").forEach((b) => {
      b.onclick = () => {
        state.intTier = b.dataset.tier;
        renderIntegrations(root);
      };
    });
    root.querySelectorAll(".int-cfg-btn").forEach((b) => {
      b.onclick = () => {
        const picked = (cat.items || []).find((x) => x.id === b.dataset.id);
        if (picked) openIntegrationModal(picked);
      };
    });
    root.querySelectorAll(".int-go-btn").forEach((b) => {
      b.onclick = () => navigate(b.dataset.view);
    });
    $("intWebhookSendBtn").onclick = async () => {
      const url = ($("intWebhookUrl").value || "").trim();
      const msg = ($("intWebhookMsg").value || "").trim();
      if (!url) {
        showToast(isTr ? "Önce bir HTTPS webhook adresi girin." : "Enter an HTTPS webhook URL first.", true);
        return;
      }
      try {
        const res = await apiPost("/api/integrations/webhook-test", { url, message: msg });
        $("intWebhookStatus").textContent = res.message || "OK";
        showToast(res.message || "Webhook ping succeeded.", "success");
      } catch (e) {
        $("intWebhookStatus").textContent = e.message;
        showToast(e.message, true);
      }
    };
  }

  // ── 13b. Modular Enterprise ERP Suite ───────────────────────
  function renderErp(root) {
    const isTr = currentLang() === "tr";
    const bs = state.bootstrap || {};
    const invItems = (bs.inventory && bs.inventory.items) || [];
    const quotes = bs.quotes || [];
    const tab = state.erpTab || "overview";

    const fmtMoney = (n, cur) => {
      const sym = cur === "USD" ? "$" : cur === "EUR" ? "€" : "₺";
      return `${Number(n || 0).toLocaleString(isTr ? "tr-TR" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${sym}`;
    };

    const loadErp = async () => {
      try {
        state.erpData = await apiGet("/api/erp/summary");
        if (state.view === "erp") renderErp(root);
      } catch (e) {
        showToast(e.message, true);
      }
    };

    if (!state.erpData) {
      root.innerHTML = `<div class="card"><p class="status-note">${isTr ? "ERP verileri yükleniyor..." : "Loading ERP suite..."}</p></div>`;
      loadErp();
      return;
    }

    const d = state.erpData;
    const k = d.kpis || {};
    const tabs = [
      { id: "overview", label: isTr ? "ERP Özeti" : "ERP Overview" },
      { id: "parties", label: isTr ? "Cari & Tedarikçi" : "Accounts & Vendors" },
      { id: "po", label: isTr ? "Satın Alma" : "Procurement" },
      { id: "invoices", label: isTr ? "Faturalar" : "Invoices" },
      { id: "finance", label: isTr ? "Finans & Kasa" : "Finance & Cashbook" },
      { id: "hr_prod", label: isTr ? "İK & Üretim" : "HR & Production" },
    ];

    let panel = "";
    if (tab === "overview") {
      panel = `
        <div class="perf-kpi-grid">
          <div class="perf-kpi-card"><div class="perf-kpi-label">${isTr ? "Net Kasa" : "Net Cash"}</div><div class="perf-kpi-val">${fmtMoney(k.net_cash)}</div><div class="perf-kpi-sub">${isTr ? "Gelir" : "In"}: ${fmtMoney(k.total_income)} &middot; ${isTr ? "Gider" : "Out"}: ${fmtMoney(k.total_expense)}</div></div>
          <div class="perf-kpi-card"><div class="perf-kpi-label">${isTr ? "Bekleyen Alacak" : "Open Receivables"}</div><div class="perf-kpi-val">${fmtMoney(k.open_receivables)}</div><div class="perf-kpi-sub">${k.invoices_count || 0} ${isTr ? "fatura" : "invoices"}</div></div>
          <div class="perf-kpi-card"><div class="perf-kpi-label">${isTr ? "Açık Satın Alma" : "Open POs"}</div><div class="perf-kpi-val">${k.open_pos || 0}</div><div class="perf-kpi-sub">${fmtMoney(k.open_payables)} ${isTr ? "borç" : "payable"}</div></div>
          <div class="perf-kpi-card"><div class="perf-kpi-label">${isTr ? "Aktif Personel / Üretim" : "Staff / Work Orders"}</div><div class="perf-kpi-val">${k.active_employees || 0} / ${k.open_work_orders || 0}</div><div class="perf-kpi-sub">${isTr ? "Aylık bordro" : "Payroll"}: ${fmtMoney(k.monthly_payroll)}</div></div>
        </div>
        <div class="grid-2">
          <div class="card">
            <div class="card-head"><h3 class="card-title">${isTr ? "Kurumsal ERP Modülleri" : "Enterprise ERP Modules"}</h3><span class="badge badge-ok">${isTr ? "Geliştirilmeye Açık Çekirdek" : "Extensible Core"}</span></div>
            <div class="kv-list">
              <div class="kv-key">${isTr ? "Cari Hesaplar" : "Accounts & Vendors"}</div><div class="kv-val">${k.parties_count || 0} ${isTr ? "kayıt (VKN, IBAN, vade, limit)" : "records"}</div>
              <div class="kv-key">${isTr ? "Satın Alma (PO)" : "Procurement (PO)"}</div><div class="kv-val">${isTr ? "Mal kabul → otomatik stok + gider kaydı" : "Goods receipt -> stock + expense"}</div>
              <div class="kv-key">${isTr ? "Faturalar" : "Invoices"}</div><div class="kv-val">${isTr ? "Tekliften tek tıkla fatura → tahsilat kasaya işlenir" : "Quote to invoice -> cashbook"}</div>
              <div class="kv-key">${isTr ? "Finans & Kasa" : "Finance & Cashbook"}</div><div class="kv-val">${(d.finance_entries || []).length} ${isTr ? "hareket · CSV dışa aktarım" : "entries · CSV export"}</div>
              <div class="kv-key">${isTr ? "İK & Bordro" : "HR & Payroll"}</div><div class="kv-val">${k.active_employees || 0} ${isTr ? "personel · izin & maaş gideri" : "staff · leave & payroll"}</div>
              <div class="kv-key">${isTr ? "Üretim / İş Emri" : "Production / WO"}</div><div class="kv-val">${k.open_work_orders || 0} ${isTr ? "açık emir · tamamla → mamul stok girişi" : "open · complete -> stock in"}</div>
            </div>
          </div>
          <div class="card">
            <div class="card-head"><h3 class="card-title">${isTr ? "Son Finans Hareketleri" : "Recent Cashbook Entries"}</h3><button type="button" class="btn btn-secondary btn-sm" id="erpGoFinBtn">${isTr ? "Tümünü Gör" : "View All"}</button></div>
            ${(d.finance_entries || []).slice(0, 6).length ? `<div class="table-wrap"><table class="op-table"><thead><tr><th>${isTr ? "Tarih" : "Date"}</th><th>${isTr ? "Kategori" : "Category"}</th><th>${isTr ? "Tutar" : "Amount"}</th></tr></thead><tbody>${(d.finance_entries || []).slice(0, 6).map((f) => `<tr><td>${esc(f.entry_date)}</td><td>${esc(f.category)}</td><td><span class="badge ${f.entry_type === "income" ? "badge-ok" : "badge-danger"}">${f.entry_type === "income" ? "+" : "-"}${fmtMoney(f.amount, f.currency)}</span></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-box">${isTr ? "Henüz kasa hareketi yok. Fatura ödeyin, mal kabul yapın veya Finans sekmesinden ekleyin." : "No cashbook entries yet."}</div>`}
          </div>
        </div>`;
    } else if (tab === "parties") {
      panel = `
        <div class="card" style="margin-bottom:14px">
          <div class="card-head"><h3 class="card-title">${isTr ? "Yeni Cari / Tedarikçi Kartı" : "New Customer / Vendor Account"}</h3></div>
          <div class="team-assign-grid">
            <label>${isTr ? "Ünvan *" : "Name *"}<input id="erpPName" type="text" placeholder="${isTr ? "Örn. Atlas Makina A.Ş." : "Acme Supplies Ltd"}" /></label>
            <label>${isTr ? "Tür" : "Type"}<select id="erpPType"><option value="customer">${isTr ? "Müşteri" : "Customer"}</option><option value="supplier">${isTr ? "Tedarikçi" : "Supplier"}</option><option value="both">${isTr ? "Müşteri + Tedarikçi" : "Both"}</option></select></label>
            <label>${isTr ? "Vergi No / VKN" : "Tax ID"}<input id="erpPTax" type="text" placeholder="1234567890" /></label>
            <label>${isTr ? "Vade (Gün)" : "Payment Terms (Days)"}<input id="erpPTerms" type="number" value="30" /></label>
            <label>${isTr ? "Telefon" : "Phone"}<input id="erpPPhone" type="text" /></label>
            <label>${isTr ? "E-posta" : "Email"}<input id="erpPMail" type="email" /></label>
            <label>IBAN<input id="erpPIban" type="text" /></label>
            <div style="display:flex;align-items:flex-end"><button id="erpPAddBtn" class="btn btn-primary" style="width:100%" type="button">${isTr ? "+ Cari Kaydet" : "+ Save Account"}</button></div>
          </div>
        </div>
        <div class="card"><div class="table-wrap"><table class="op-table"><thead><tr><th>${isTr ? "Kod" : "Code"}</th><th>${isTr ? "Ünvan" : "Name"}</th><th>${isTr ? "Tür" : "Type"}</th><th>VKN</th><th>${isTr ? "Vade" : "Terms"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead><tbody>
          ${(d.parties || []).map((p) => `<tr><td>${esc(p.code)}</td><td><strong>${esc(p.name)}</strong><br/><span class="approval-meta">${esc(p.email || p.phone || "")}</span></td><td><span class="badge badge-info">${p.party_type === "supplier" ? (isTr ? "Tedarikçi" : "Vendor") : p.party_type === "both" ? (isTr ? "Her İkisi" : "Both") : (isTr ? "Müşteri" : "Customer")}</span></td><td>${esc(p.tax_id || "-")}</td><td>${p.payment_terms_days || 0}g</td><td><button type="button" class="btn btn-danger btn-sm erp-del-party" data-id="${p.id}">${isTr ? "Sil" : "Del"}</button></td></tr>`).join("") || `<tr><td colspan="6">${isTr ? "Kayıtlı cari hesap yok." : "No accounts yet."}</td></tr>`}
        </tbody></table></div></div>`;
    } else if (tab === "po") {
      panel = `
        <div class="card" style="margin-bottom:14px">
          <div class="card-head"><h3 class="card-title">${isTr ? "Yeni Satın Alma Siparişi (PO)" : "New Purchase Order (PO)"}</h3><span class="approval-meta">${isTr ? "Mal kabul yapıldığında stok otomatik artar ve gidere işlenir." : "Receiving increments stock and logs expense."}</span></div>
          <div class="team-assign-grid">
            <label>${isTr ? "Tedarikçi *" : "Supplier *"}<input id="erpPoSup" type="text" placeholder="${isTr ? "Tedarikçi firma" : "Vendor name"}" /></label>
            <label>${isTr ? "Stok SKU (opsiyonel)" : "SKU (optional)"}<select id="erpPoSku"><option value="">--</option>${invItems.map((it) => `<option value="${esc(it.sku)}">${esc(it.sku)} — ${esc(it.name)}</option>`).join("")}</select></label>
            <label>${isTr ? "Ürün / Malzeme *" : "Item *"}<input id="erpPoItem" type="text" /></label>
            <label>${isTr ? "Adet" : "Qty"}<input id="erpPoQty" type="number" min="1" value="10" /></label>
            <label>${isTr ? "Birim Maliyet" : "Unit Cost"}<input id="erpPoCost" type="number" step="0.01" value="0" /></label>
            <label>${isTr ? "KDV %" : "VAT %"}<input id="erpPoVat" type="number" value="20" /></label>
            <label>${isTr ? "Termin Tarihi" : "Expected Date"}<input id="erpPoDate" type="date" /></label>
            <div style="display:flex;align-items:flex-end"><button id="erpPoAddBtn" class="btn btn-primary" style="width:100%" type="button">${isTr ? "+ PO Oluştur" : "+ Create PO"}</button></div>
          </div>
        </div>
        <div class="card"><div class="table-wrap"><table class="op-table"><thead><tr><th>PO No</th><th>${isTr ? "Tedarikçi" : "Supplier"}</th><th>${isTr ? "Ürün / SKU" : "Item / SKU"}</th><th>${isTr ? "Adet" : "Qty"}</th><th>${isTr ? "Toplam" : "Total"}</th><th>${isTr ? "Durum" : "Status"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead><tbody>
          ${(d.purchase_orders || []).map((p) => `<tr><td>${esc(p.po_no)}</td><td>${esc(p.supplier_name)}</td><td><strong>${esc(p.item_name)}</strong>${p.sku ? ` <span class="approval-meta">(${esc(p.sku)})</span>` : ""}</td><td>${p.qty}</td><td>${fmtMoney(p.total_amount, p.currency)}</td><td><span class="badge ${p.status === "Teslim Alindi" ? "badge-ok" : "badge-info"}">${p.status === "Teslim Alindi" ? (isTr ? "Teslim Alındı" : "Received") : (isTr ? "Siparişte" : "Ordered")}</span></td><td><div style="display:flex;gap:4px">${p.status !== "Teslim Alindi" ? `<button type="button" class="btn btn-teal btn-sm erp-rec-po" data-id="${p.id}">${isTr ? "Mal Kabul" : "Receive"}</button>` : ""}<button type="button" class="btn btn-danger btn-sm erp-del-po" data-id="${p.id}">${isTr ? "Sil" : "Del"}</button></div></td></tr>`).join("") || `<tr><td colspan="7">${isTr ? "Satın alma siparişi yok." : "No purchase orders yet."}</td></tr>`}
        </tbody></table></div></div>`;
    } else if (tab === "invoices") {
      panel = `
        <div class="card" style="margin-bottom:14px">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <h3 class="card-title">${isTr ? "Fatura Takip & Teklif Dönüştürme" : "Invoice Tracking & Quote Conversion"}</h3>
            <span class="approval-meta">${isTr ? "Yerel ERP takip kaydıdır; resmi GİB e-Fatura yerine geçmez." : "Local ERP ledger record, not statutory e-invoice submission."}</span>
          </div>
          ${quotes.length ? `<div class="toolbar-row" style="margin-bottom:10px;padding-bottom:10px;border-bottom:1px solid #edf1f6"><select id="erpQSel" style="min-width:260px">${quotes.map((q) => `<option value="${q.id}">${esc(q.quote_no)} — ${esc(q.customer_name)} (${fmtMoney(q.grand_total, q.currency)})</option>`).join("")}</select><button id="erpFromQBtn" class="btn btn-teal btn-sm" type="button">${isTr ? "Tekliften Fatura Oluştur" : "Convert Quote to Invoice"}</button></div>` : ""}
          <div class="team-assign-grid">
            <label>${isTr ? "Müşteri *" : "Customer *"}<input id="erpICust" type="text" /></label>
            <label>${isTr ? "Ara Toplam (KDV Hariç)" : "Subtotal"}<input id="erpISub" type="number" step="0.01" value="0" /></label>
            <label>${isTr ? "KDV %" : "VAT %"}<input id="erpIVat" type="number" value="20" /></label>
            <div style="display:flex;align-items:flex-end"><button id="erpIAddBtn" class="btn btn-primary" style="width:100%" type="button">${isTr ? "+ Fatura Kaydet" : "+ Save Invoice"}</button></div>
          </div>
        </div>
        <div class="card"><div class="table-wrap"><table class="op-table"><thead><tr><th>${isTr ? "Fatura No" : "Invoice No"}</th><th>${isTr ? "Müşteri" : "Customer"}</th><th>${isTr ? "Tarih" : "Date"}</th><th>${isTr ? "Toplam" : "Total"}</th><th>${isTr ? "Durum" : "Status"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead><tbody>
          ${(d.invoices || []).map((inv) => `<tr><td>${esc(inv.invoice_no)}${inv.quote_no ? `<br/><span class="approval-meta">${esc(inv.quote_no)}</span>` : ""}</td><td>${esc(inv.customer_name)}</td><td>${esc(inv.issue_date)}</td><td><strong>${fmtMoney(inv.grand_total, inv.currency)}</strong></td><td><span class="badge ${inv.status === "Ödendi" ? "badge-ok" : "badge-info"}">${esc(inv.status)}</span></td><td><div style="display:flex;gap:4px">${inv.status !== "Ödendi" ? `<button type="button" class="btn btn-teal btn-sm erp-pay-inv" data-id="${inv.id}">${isTr ? "Ödendi" : "Mark Paid"}</button>` : ""}<button type="button" class="btn btn-danger btn-sm erp-del-inv" data-id="${inv.id}">${isTr ? "Sil" : "Del"}</button></div></td></tr>`).join("") || `<tr><td colspan="6">${isTr ? "Henüz fatura kaydı yok." : "No invoices yet."}</td></tr>`}
        </tbody></table></div></div>`;
    } else if (tab === "finance") {
      panel = `
        <div class="card" style="margin-bottom:14px">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <h3 class="card-title">${isTr ? "Finans, Kasa & Banka Hareketi Ekle" : "Record Cashbook Entry"}</h3>
            <a href="/api/erp/export/finance.csv" class="btn btn-secondary btn-sm">${isTr ? "Kasa CSV İndir" : "Export CSV"}</a>
          </div>
          <div class="team-assign-grid">
            <label>${isTr ? "Tür" : "Type"}<select id="erpFType"><option value="income">${isTr ? "Gelir / Tahsilat" : "Income"}</option><option value="expense">${isTr ? "Gider / Ödeme" : "Expense"}</option></select></label>
            <label>${isTr ? "Kategori" : "Category"}<select id="erpFCat"><option value="Satış Tahsilatı">${isTr ? "Satış Tahsilatı" : "Sales"}</option><option value="Tedarikçi Ödemesi">${isTr ? "Tedarikçi Ödemesi" : "Vendor Payment"}</option><option value="Kira">${isTr ? "Kira" : "Rent"}</option><option value="Maaş">${isTr ? "Maaş" : "Payroll"}</option><option value="Lojistik">${isTr ? "Lojistik" : "Logistics"}</option><option value="Vergi">${isTr ? "Vergi" : "Tax"}</option><option value="Diğer">${isTr ? "Diğer" : "Other"}</option></select></label>
            <label>${isTr ? "Tutar *" : "Amount *"}<input id="erpFAmt" type="number" step="0.01" value="0" /></label>
            <label>${isTr ? "Açıklama" : "Description"}<input id="erpFDesc" type="text" /></label>
            <label>${isTr ? "Cari / Kişi" : "Party"}<input id="erpFParty" type="text" /></label>
            <label>${isTr ? "Ödeme Kanalı" : "Method"}<select id="erpFMethod"><option>Banka / EFT</option><option>Kasa / Nakit</option><option>Kredi Kartı</option><option>Çek / Senet</option></select></label>
            <label>${isTr ? "Tarih" : "Date"}<input id="erpFDate" type="date" value="${new Date().toISOString().slice(0, 10)}" /></label>
            <div style="display:flex;align-items:flex-end"><button id="erpFAddBtn" class="btn btn-primary" style="width:100%" type="button">${isTr ? "+ Hareket Ekle" : "+ Record Entry"}</button></div>
          </div>
        </div>
        <div class="card"><div class="table-wrap"><table class="op-table"><thead><tr><th>${isTr ? "Tarih" : "Date"}</th><th>${isTr ? "Kategori" : "Category"}</th><th>${isTr ? "Cari / Açıklama" : "Party / Note"}</th><th>${isTr ? "Kanal" : "Method"}</th><th>${isTr ? "Tutar" : "Amount"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead><tbody>
          ${(d.finance_entries || []).map((f) => `<tr><td>${esc(f.entry_date)}</td><td>${esc(f.category)}</td><td><strong>${esc(f.party_name || "-")}</strong><br/><span class="approval-meta">${esc(f.description || "")}</span></td><td>${esc(f.account_method)}</td><td><span class="badge ${f.entry_type === "income" ? "badge-ok" : "badge-danger"}">${f.entry_type === "income" ? "+" : "-"}${fmtMoney(f.amount, f.currency)}</span></td><td><button type="button" class="btn btn-danger btn-sm erp-del-fin" data-id="${f.id}">${isTr ? "Sil" : "Del"}</button></td></tr>`).join("") || `<tr><td colspan="6">${isTr ? "Kasa hareketi yok." : "No entries yet."}</td></tr>`}
        </tbody></table></div></div>`;
    } else if (tab === "hr_prod") {
      panel = `
        <div class="grid-2">
          <div class="card">
            <div class="card-head"><h3 class="card-title">${isTr ? "İK & Personel (Temel)" : "HR & Employees (Basic)"}</h3></div>
            <div class="form-grid">
              <label>${isTr ? "Ad Soyad *" : "Full Name *"}<input id="erpEName" type="text" /></label>
              <label>${isTr ? "Departman" : "Department"}<input id="erpEDept" type="text" value="Satış" /></label>
              <label>${isTr ? "Pozisyon" : "Role"}<input id="erpERole" type="text" /></label>
              <label>${isTr ? "Aylık Maaş" : "Monthly Salary"}<input id="erpESal" type="number" step="0.01" value="0" /></label>
            </div>
            <button id="erpEAddBtn" class="btn btn-primary btn-sm" style="margin-bottom:10px" type="button">${isTr ? "+ Personel Ekle" : "+ Add Employee"}</button>
            <div class="table-wrap"><table class="op-table"><thead><tr><th>${isTr ? "Personel" : "Employee"}</th><th>${isTr ? "Maaş" : "Salary"}</th><th>${isTr ? "İzin" : "Leave"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead><tbody>
              ${(d.employees || []).map((e) => `<tr><td><strong>${esc(e.full_name)}</strong><br/><span class="approval-meta">${esc(e.emp_code)} &middot; ${esc(e.department)}</span></td><td>${fmtMoney(e.salary, e.currency)}</td><td>${e.used_leave_days}/${e.annual_leave_days}</td><td><div style="display:flex;gap:3px;flex-wrap:wrap"><button type="button" class="btn btn-secondary btn-sm erp-leave-emp" data-id="${e.id}">+1 İzin</button><button type="button" class="btn btn-teal btn-sm erp-pay-emp" data-id="${e.id}">${isTr ? "Maaş İşle" : "Pay"}</button><button type="button" class="btn btn-danger btn-sm erp-del-emp" data-id="${e.id}">${isTr ? "Sil" : "Del"}</button></div></td></tr>`).join("") || `<tr><td colspan="4">${isTr ? "Personel kaydı yok." : "No employees yet."}</td></tr>`}
            </tbody></table></div>
          </div>
          <div class="card">
            <div class="card-head"><h3 class="card-title">${isTr ? "Üretim & İş Emirleri" : "Production & Work Orders"}</h3><span class="approval-meta">${isTr ? "Tamamlandığında mamul stok artar" : "Completion adds finished SKU stock"}</span></div>
            <div class="form-grid">
              <label>${isTr ? "Mamul Adı *" : "Product *"}<input id="erpWName" type="text" /></label>
              <label>${isTr ? "Stok SKU" : "SKU"}<select id="erpWSku"><option value="">--</option>${invItems.map((it) => `<option value="${esc(it.sku)}">${esc(it.sku)} — ${esc(it.name)}</option>`).join("")}</select></label>
              <label>${isTr ? "Hedef Adet" : "Target Qty"}<input id="erpWQty" type="number" min="1" value="5" /></label>
              <label>${isTr ? "Termin" : "Due Date"}<input id="erpWDate" type="date" /></label>
            </div>
            <button id="erpWAddBtn" class="btn btn-primary btn-sm" style="margin-bottom:10px" type="button">${isTr ? "+ İş Emri Aç" : "+ Create Work Order"}</button>
            <div class="table-wrap"><table class="op-table"><thead><tr><th>WO</th><th>${isTr ? "Mamul" : "Product"}</th><th>${isTr ? "Adet" : "Qty"}</th><th>${isTr ? "Durum" : "Status"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead><tbody>
              ${(d.work_orders || []).map((w) => `<tr><td>${esc(w.wo_no)}</td><td><strong>${esc(w.product_name)}</strong>${w.sku ? ` <span class="approval-meta">(${esc(w.sku)})</span>` : ""}</td><td>${w.target_qty}</td><td><span class="badge ${w.status === "Tamamlandi" ? "badge-ok" : "badge-info"}">${w.status === "Tamamlandi" ? (isTr ? "Tamamlandı" : "Done") : (isTr ? "Planlandı" : "Planned")}</span></td><td><div style="display:flex;gap:3px">${w.status !== "Tamamlandi" ? `<button type="button" class="btn btn-teal btn-sm erp-done-wo" data-id="${w.id}">${isTr ? "Tamamla" : "Done"}</button>` : ""}<button type="button" class="btn btn-danger btn-sm erp-del-wo" data-id="${w.id}">${isTr ? "Sil" : "Del"}</button></div></td></tr>`).join("") || `<tr><td colspan="5">${isTr ? "İş emri yok." : "No work orders yet."}</td></tr>`}
            </tbody></table></div>
          </div>
        </div>`;
    }

    root.innerHTML = `
      <div class="st-tabs" role="tablist">
        ${tabs.map((t) => `<button type="button" class="st-tab ${tab === t.id ? "active" : ""}" data-erp-tab="${t.id}">${esc(t.label)}</button>`).join("")}
      </div>
      <div class="st-panel">${panel}</div>
    `;

    root.querySelectorAll("[data-erp-tab]").forEach((btn) => {
      btn.onclick = () => { state.erpTab = btn.dataset.erpTab; renderErp(root); };
    });

    const erpPost = async (url, body, okMsg) => {
      try {
        const res = await apiPost(url, body);
        if (res.erp) state.erpData = res.erp;
        if (res.inventory && state.bootstrap) state.bootstrap.inventory = res.inventory;
        showToast(okMsg || res.message || "OK", "success");
        renderErp(root);
      } catch (e) { showToast(e.message, true); }
    };

    if ($("erpGoFinBtn")) $("erpGoFinBtn").onclick = () => { state.erpTab = "finance"; renderErp(root); };
    if ($("erpPAddBtn")) $("erpPAddBtn").onclick = () => erpPost("/api/erp/parties", {
      name: $("erpPName").value, party_type: $("erpPType").value, tax_id: $("erpPTax").value,
      payment_terms_days: Number($("erpPTerms").value || 30), phone: $("erpPPhone").value,
      email: $("erpPMail").value, iban: $("erpPIban").value,
    });
    root.querySelectorAll(".erp-del-party").forEach((b) => { b.onclick = () => erpPost("/api/erp/parties/delete", { id: Number(b.dataset.id) }, isTr ? "Cari silindi." : "Account deleted."); });

    if ($("erpPoAddBtn")) $("erpPoAddBtn").onclick = () => erpPost("/api/erp/purchase-orders", {
      supplier_name: $("erpPoSup").value, sku: $("erpPoSku").value, item_name: $("erpPoItem").value,
      qty: Number($("erpPoQty").value || 1), unit_cost: Number($("erpPoCost").value || 0),
      vat_rate: Number($("erpPoVat").value || 20), expected_date: $("erpPoDate").value,
    });
    root.querySelectorAll(".erp-rec-po").forEach((b) => { b.onclick = () => erpPost("/api/erp/purchase-orders/receive", { id: Number(b.dataset.id) }, isTr ? "Mal kabul yapıldı, stok ve gider güncellendi." : "PO received."); });
    root.querySelectorAll(".erp-del-po").forEach((b) => { b.onclick = () => erpPost("/api/erp/purchase-orders/delete", { id: Number(b.dataset.id) }); });

    if ($("erpFromQBtn")) $("erpFromQBtn").onclick = () => erpPost("/api/erp/invoices/from-quote", { quote_id: Number($("erpQSel").value) }, isTr ? "Teklif faturaya dönüştürüldü." : "Converted quote to invoice.");
    if ($("erpIAddBtn")) $("erpIAddBtn").onclick = () => erpPost("/api/erp/invoices", {
      customer_name: $("erpICust").value, subtotal: Number($("erpISub").value || 0), vat_rate: Number($("erpIVat").value || 20),
    });
    root.querySelectorAll(".erp-pay-inv").forEach((b) => { b.onclick = () => erpPost("/api/erp/invoices/status", { id: Number(b.dataset.id), status: "Ödendi" }, isTr ? "Fatura ödendi ve kasaya gelir işlendi." : "Marked paid & recorded income."); });
    root.querySelectorAll(".erp-del-inv").forEach((b) => { b.onclick = () => erpPost("/api/erp/invoices/delete", { id: Number(b.dataset.id) }); });

    if ($("erpFAddBtn")) $("erpFAddBtn").onclick = () => erpPost("/api/erp/finance", {
      entry_type: $("erpFType").value, category: $("erpFCat").value, amount: Number($("erpFAmt").value || 0),
      description: $("erpFDesc").value, party_name: $("erpFParty").value, account_method: $("erpFMethod").value, entry_date: $("erpFDate").value,
    });
    root.querySelectorAll(".erp-del-fin").forEach((b) => { b.onclick = () => erpPost("/api/erp/finance/delete", { id: Number(b.dataset.id) }); });

    if ($("erpEAddBtn")) $("erpEAddBtn").onclick = () => erpPost("/api/erp/employees", {
      full_name: $("erpEName").value, department: $("erpEDept").value, position: $("erpERole").value, salary: Number($("erpESal").value || 0),
    });
    root.querySelectorAll(".erp-leave-emp").forEach((b) => { b.onclick = () => erpPost("/api/erp/employees/leave", { id: Number(b.dataset.id), delta_days: 1 }); });
    root.querySelectorAll(".erp-pay-emp").forEach((b) => { b.onclick = () => erpPost("/api/erp/employees/payroll", { id: Number(b.dataset.id) }, isTr ? "Maaş gideri kasaya işlendi." : "Salary recorded."); });
    root.querySelectorAll(".erp-del-emp").forEach((b) => { b.onclick = () => erpPost("/api/erp/employees/delete", { id: Number(b.dataset.id) }); });

    if ($("erpWAddBtn")) $("erpWAddBtn").onclick = () => erpPost("/api/erp/work-orders", {
      product_name: $("erpWName").value, sku: $("erpWSku").value, target_qty: Number($("erpWQty").value || 1), due_date: $("erpWDate").value,
    });
    root.querySelectorAll(".erp-done-wo").forEach((b) => { b.onclick = () => erpPost("/api/erp/work-orders/complete", { id: Number(b.dataset.id) }, isTr ? "Üretim tamamlandı ve mamul stok eklendi." : "Work order completed."); });
    root.querySelectorAll(".erp-del-wo").forEach((b) => { b.onclick = () => erpPost("/api/erp/work-orders/delete", { id: Number(b.dataset.id) }); });
  }

  // ── 14. Advanced Settings, Brand Logo Studio & Performance Hub ──
  function renderSettings(root) {
    const bs = state.bootstrap;
    const isTr = currentLang() === "tr";
    const comp = bs.active_company;
    const prof = activeProfile();
    const keys = bs.api_keys || {};
    const health = bs.db_health || {};
    const auth = bs.auth || {};
    const perfPrefs = (bs.ui_prefs && bs.ui_prefs.perf_prefs) || {};
    const plan = auth.plan || { tier: "free", seat_limit: 5, seats_used: (auth.users || []).filter((u) => u.is_active !== 0).length, free_limit: 5 };
    const seatPct = Math.min(100, Math.round(((plan.seats_used || 0) / Math.max(1, plan.seat_limit || 5)) * 100));
    const tblCounts = health.tables || {};
    const mailPresets = bs.mail_provider_presets || [];
    const tab = state.settingsTab || "company";
    const logoUrl = `/api/company-logo?company=${encodeURIComponent(comp)}&v=${state.logoVersion}`;
    const hasCustomLogo = Boolean(prof.logo_local);
    const lStats = state.lastLogoStats;
    const pStats = state.lastPerfStats;
    const optRes = state.lastOptimizeRes;
    const swatches = ["#0891b2", "#0e4a9e", "#06b6d4", "#0f766e", "#10b981", "#1e293b", "#4f46e5"];

    const tabs = [
      { id: "company", label: isTr ? "Şirket & Logo" : "Company & Logo" },
      { id: "mail", label: isTr ? "E-posta & Şablon" : "Mail & Templates" },
      { id: "performance", label: isTr ? "Performans & Bellek" : "Performance & Memory" },
      { id: "ai", label: isTr ? "Yapay Zeka" : "AI Models" },
      { id: "team", label: isTr ? "Ekip & Güvenlik" : "Team & Security" },
      { id: "database", label: isTr ? "Veritabanı & Yedek" : "Database & Backup" },
    ];

    const uploadLogoFile = (file, targetCompany) => {
      if (!file) return;
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          const res = await apiPost("/api/profiles/upload-logo", {
            company: targetCompany || comp,
            filename: file.name,
            data_url: reader.result,
          });
          state.bootstrap = res.bootstrap;
          state.logoVersion += 1;
          state.lastLogoStats = res.logo_stats || null;
          const ls = res.logo_stats;
          const msg = ls && ls.orig_bytes
            ? (isTr
                ? `Logo yüklendi ve sıkıştırıldı: ${(ls.orig_bytes / 1024).toFixed(0)} KB -> ${(ls.saved_bytes / 1024).toFixed(1)} KB (${ls.width ? `${ls.width}x${ls.height} ` : ""}${ls.format})`
                : `Logo uploaded & compressed: ${(ls.orig_bytes / 1024).toFixed(0)} KB -> ${(ls.saved_bytes / 1024).toFixed(1)} KB`)
            : (isTr ? "Şirket logosu güncellendi." : "Company logo updated.");
          showToast(msg, "success");
          updateChrome();
          renderSettings(root);
        } catch (e) {
          showToast(e.message, true);
        }
      };
      reader.readAsDataURL(file);
    };

    const loadPerfStats = async (silent) => {
      try {
        state.lastPerfStats = await apiGet("/api/system/performance");
        if (state.settingsTab === "performance" && !silent) renderSettings(root);
      } catch (e) {
        if (!silent) showToast(e.message, true);
      }
    };

    let bodyHtml = "";

    if (tab === "company") {
      bodyHtml = `
        <div class="card">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <div>
              <h3 class="card-title">${isTr ? "Marka Logosu & Görsel Kimlik" : "Brand Logo & Visual Identity"}</h3>
              <p class="status-note" style="margin-top:2px">${isTr ? "Yüklenen logolar otomatik olarak en fazla 384x384 boyutuna küçültülür, EXIF verisi temizlenir ve düşük bellek için sıkıştırılır." : "Uploaded logos are auto-resized to max 384x384, stripped of metadata, and compressed for low memory."}</p>
            </div>
            <span class="badge ${hasCustomLogo ? "badge-ok" : "badge-info"}">${hasCustomLogo ? (isTr ? "Özel Logo Aktif" : "Custom Logo") : (isTr ? "Monogram Aktif" : "Monogram Fallback")}</span>
          </div>

          <div class="logo-studio">
            <label id="stLogoDropzone" class="logo-dropzone" tabindex="0">
              <div class="logo-dropzone-icon">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line></svg>
              </div>
              <div class="logo-dropzone-title">${isTr ? "Logo Sürükle & Bırak veya Dosya Seç" : "Drag & Drop Logo or Click to Browse"}</div>
              <div class="logo-dropzone-sub">PNG, JPG, WEBP, SVG &middot; ${isTr ? "Maks 4 MB, otomatik sıkıştırma" : "Max 4 MB, auto-compressed"}</div>
              <input id="stLogoFile" type="file" accept=".png,.jpg,.jpeg,.webp,.svg" class="sr-only" />
              ${lStats ? `<div class="logo-stats-pill">${isTr ? "Son optimizasyon" : "Last optimized"}: ${(lStats.orig_bytes / 1024).toFixed(0)} KB &rarr; ${(lStats.saved_bytes / 1024).toFixed(1)} KB (-${lStats.saved_pct}%)</div>` : ""}
            </label>

            <div>
              <div class="logo-previews">
                <div class="logo-preview-tile light">
                  <img src="${logoUrl}" alt="${isTr ? "Açık Zemin Önizleme" : "Light preview"}" />
                  <span class="logo-preview-label">${isTr ? "Açık Zemin / PDF" : "Light / PDF"}</span>
                </div>
                <div class="logo-preview-tile dark">
                  <img src="${logoUrl}" alt="${isTr ? "Koyu Zemin Önizleme" : "Dark preview"}" />
                  <span class="logo-preview-label">${isTr ? "Koyu Menü" : "Dark Sidebar"}</span>
                </div>
              </div>
              <div class="toolbar-row" style="margin-top:10px;justify-content:space-between">
                <button id="stLogoResetBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Monograma Sıfırla" : "Reset to Monogram"}</button>
                <span class="approval-meta">${esc(prof.display_name || comp)}</span>
              </div>
            </div>
          </div>

          <div class="form-grid">
            <label>${isTr ? "Şirket Görünen Adı" : "Display Name"}<input id="stName" type="text" value="${esc(prof.display_name || "")}" /></label>
            <label>${isTr ? "Marka Rengi" : "Brand Color"}
              <div style="display:flex;gap:6px;align-items:center">
                <input id="stColorPicker" type="color" value="${esc(/^#[0-9a-fA-F]{6}$/.test(prof.color || "") ? prof.color : "#0891b2")}" style="width:42px;padding:2px;height:34px" />
                <input id="stColor" type="text" value="${esc(prof.color || "#0891b2")}" style="flex:1" />
              </div>
              <div class="logo-swatch-row">
                ${swatches.map((hex) => `<button type="button" class="logo-swatch" data-hex="${hex}" style="background:${hex}" title="${hex}" aria-label="${hex}"></button>`).join("")}
              </div>
            </label>
            <label>${isTr ? "Şube / Dükkan Türü" : "Store / Branch Type"}
              <select id="stStoreType">
                ${["Merkez", "Şube", "Mağaza / Dükkan", "Depo", "E-Ticaret"].map((st) => `<option value="${st}" ${(prof.store_type || "Merkez") === st ? "selected" : ""}>${st}</option>`).join("")}
              </select>
            </label>
            <label>${isTr ? "Logo URL (E-posta Yedek)" : "Public Logo URL (Email Fallback)"}<input id="stLogoUrl" type="url" value="${esc(prof.logo_url || "")}" placeholder="https://example.com/logo.png" /></label>
            <label>${isTr ? "Telefon" : "Phone"}<input id="stPhone" type="text" value="${esc(prof.phone || "")}" /></label>
            <label>${isTr ? "Web Sitesi" : "Website"}<input id="stWeb" type="text" value="${esc(prof.website || "")}" /></label>
            <label>${isTr ? "Vergi Dairesi" : "Tax Office"}<input id="stTaxOffice" type="text" value="${esc(prof.tax_office || "")}" placeholder="${isTr ? "Örn. Beşiktaş VD" : "Tax office"}" /></label>
            <label>${isTr ? "Vergi No / VKN" : "Tax ID / VKN"}<input id="stTaxId" type="text" value="${esc(prof.tax_id || "")}" placeholder="1234567890" /></label>
            <label>${isTr ? "MERSİS / Sicil No" : "Registration / MERSİS"}<input id="stMersis" type="text" value="${esc(prof.mersis_no || "")}" /></label>
            <label>${isTr ? "Adres" : "Address"}<input id="stAddr" type="text" value="${esc(prof.address || "")}" /></label>
          </div>
          <label class="full-label">${isTr ? "Banka / IBAN (PDF Teklifte görünür)" : "Bank / IBAN"}<input id="stIban" type="text" value="${esc(prof.iban || "")}" placeholder="TR00 0000 0000 0000 0000 0000 00" /></label>

          <div class="toolbar-row" style="margin-top:12px">
            <button id="stSaveProfBtn" class="btn btn-primary" type="button">${esc(tr("settings_save_profile", "Save Company Profile"))}</button>
            <span class="approval-meta">${isTr ? "Verileriniz yalnızca bu bilgisayarda yerel olarak saklanır." : "Stored locally on this machine only."}</span>
          </div>
        </div>

        <div class="card" style="margin-top:14px">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <h3 class="card-title">${isTr ? "Kayıtlı Şirket, Şube & Dükkanlar" : "Saved Companies, Branches & Stores"}</h3>
            <span class="badge badge-info">${Object.keys(bs.profiles || {}).length}</span>
          </div>
          <div class="toolbar-row" style="margin-bottom:10px">
            <input id="stNewProfileName" type="text" placeholder="${isTr ? "Yeni şirket / şube / dükkan adı" : "New company / store name"}" style="flex:1;min-width:200px" />
            <button id="stCreateProfBtn" class="btn btn-teal btn-sm" type="button">${esc(tr("settings_new_profile", "+ New Profile"))}</button>
          </div>
          <div class="table-wrap">
            <table class="op-table">
              <thead><tr><th>Logo</th><th>${isTr ? "Şirket / Dükkan" : "Company / Store"}</th><th>${isTr ? "Tür" : "Type"}</th><th>${isTr ? "VKN" : "Tax ID"}</th><th>${isTr ? "İşlem" : "Action"}</th></tr></thead>
              <tbody>
                ${Object.entries(bs.profiles || {}).map(([pn, pv]) => `<tr>
                  <td style="width:48px"><img src="/api/company-logo?company=${encodeURIComponent(pn)}&v=${state.logoVersion}" alt="" style="width:32px;height:32px;border-radius:8px;object-fit:contain;border:1px solid #e2e8f0;background:#fff" /></td>
                  <td><strong>${esc(pv.display_name || pn)}</strong>${pn === comp ? ` <span class="badge badge-ok">${isTr ? "Aktif" : "Active"}</span>` : ""}</td>
                  <td>${esc(pv.store_type || "Merkez")}</td>
                  <td>${esc(pv.tax_id || "-")}</td>
                  <td>
                    <div style="display:flex;gap:4px;flex-wrap:wrap">
                      <label class="btn btn-secondary btn-sm" style="cursor:pointer">
                        ${isTr ? "Logo" : "Logo"}
                        <input type="file" class="sr-only prof-logo-file" data-comp="${esc(pn)}" accept=".png,.jpg,.jpeg,.webp,.svg" />
                      </label>
                      ${pn !== comp ? `<button type="button" class="btn btn-secondary btn-sm prof-sel-btn" data-comp="${esc(pn)}">${isTr ? "Seç" : "Use"}</button>` : ""}
                      ${Object.keys(bs.profiles || {}).length > 1 ? `<button type="button" class="btn btn-danger btn-sm prof-del-btn" data-comp="${esc(pn)}">${isTr ? "Sil" : "Del"}</button>` : ""}
                    </div>
                  </td>
                </tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (tab === "mail") {
      bodyHtml = `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${isTr ? "E-posta Sunucu & İmza Ayarları" : "Mail Server & Signature Settings"}</h3>
            <span class="badge badge-info">${esc(comp)}</span>
          </div>
          <div class="preset-bar">
            <span class="preset-bar-label">${esc(tr("preset_label", "Mail Provider Preset"))} &mdash; <span style="font-weight:500;color:#4b5768">${esc(tr("preset_apply_hint", "Selecting a preset auto-fills SMTP Host, Port, and IMAP Host."))}</span></span>
            ${mailPresets.map((p) => `<button type="button" class="preset-chip mail-preset-btn" data-preset="${esc(p.id)}" title="${esc(p.note || "")}">${esc(p.label)}</button>`).join("")}
          </div>
          <div class="form-grid">
            <label>${isTr ? "SMTP E-posta" : "SMTP Email"}<input id="stMail" type="email" value="${esc(prof.smtp_email || "")}" /></label>
            <label>${isTr ? "SMTP Uygulama Şifresi" : "SMTP Password"} (${esc(prof.smtp_password_hint || (isTr ? "kayıtlı değil" : "unset"))})
              <input id="stPass" type="password" placeholder="${isTr ? "Değiştirmek için girin" : "Leave blank to keep existing"}" />
            </label>
            <label>SMTP Host<input id="stSmtpHost" type="text" value="${esc(prof.smtp_host || "")}" /></label>
            <label>SMTP Port<input id="stSmtpPort" type="number" value="${esc(prof.smtp_port || 465)}" /></label>
            <label>IMAP Host<input id="stImapHost" type="text" value="${esc(prof.imap_host || "")}" /></label>
            <label>${isTr ? "Varsayılan Mail Formatı" : "Default Mail Format"}
              <select id="stMailFmt">
                <option value="clean_logo" ${(prof.default_mail_format || "clean_logo") === "clean_logo" ? "selected" : ""}>${isTr ? "Logolu Kurumsal" : "Clean Logo HTML"}</option>
                <option value="minimal" ${prof.default_mail_format === "minimal" ? "selected" : ""}>${isTr ? "Sade Metin" : "Minimal Plain"}</option>
              </select>
            </label>
          </div>
          <label class="full-label">${isTr ? "E-posta İmza Başlığı" : "Signature Title"}<input id="stSig" type="text" value="${esc(prof.signature_title || "")}" /></label>
          <label class="full-label">${isTr ? "E-posta İmza Metni" : "Signature Body"}<textarea id="stSigText" rows="3">${esc(prof.signature_text || "")}</textarea></label>
          <div class="toolbar-row" style="margin-top:12px">
            <button id="stSaveMailBtn" class="btn btn-primary" type="button">${isTr ? "E-posta Ayarlarını Kaydet" : "Save Mail Settings"}</button>
            <button id="stSmtpTestBtn" class="btn btn-teal btn-sm" type="button">${esc(tr("settings_test_smtp", "Test SMTP Login"))}</button>
            <button id="stImapTestBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("settings_test_imap", "Test IMAP Login"))}</button>
          </div>
        </div>
      `;
    } else if (tab === "performance") {
      const mem = (pStats && pStats.memory) || {};
      const dbS = (pStats && pStats.db) || {};
      const cS = (pStats && pStats.caches) || {};
      const staticS = cS.static || {};
      const mapsS = cS.maps || {};
      const logosS = cS.logos || {};
      bodyHtml = `
        <div class="card">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <div>
              <h3 class="card-title">${isTr ? "Performans & Bellek Optimizasyonu" : "Performance & Memory Optimization"}</h3>
              <p class="status-note" style="margin-top:2px">${isTr ? "Uygulama RAM kullanımı, SQLite WAL havuzu ve önbellekleri canlı izleyin; tek tıkla belleği boşaltıp hızlandırın." : "Monitor live RSS memory, SQLite WAL pool, and bounded caches; reclaim memory in one click."}</p>
            </div>
            <button id="stPerfRefreshBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Ölçümü Yenile" : "Refresh Metrics"}</button>
          </div>

          <div class="perf-kpi-grid">
            <div class="perf-kpi-card">
              <div class="perf-kpi-label">${isTr ? "Aktif Bellek (RAM)" : "Process RAM (RSS)"}</div>
              <div class="perf-kpi-val">${mem.rss_mb != null ? `${mem.rss_mb} MB` : "..."}</div>
              <div class="perf-kpi-sub">${isTr ? "Tepe" : "Peak"}: ${mem.peak_mb != null ? `${mem.peak_mb} MB` : "-"}</div>
            </div>
            <div class="perf-kpi-card">
              <div class="perf-kpi-label">${isTr ? "SQLite DB & WAL" : "SQLite DB & WAL"}</div>
              <div class="perf-kpi-val">${dbS.size_kb != null ? `${dbS.size_kb} KB` : `${health.size_kb || 0} KB`}</div>
              <div class="perf-kpi-sub">WAL: ${dbS.wal_kb || 0} KB &middot; ${isTr ? "Havuz" : "Pool"}: ${dbS.pool_idle || 0}/${dbS.pool_max || 4}</div>
            </div>
            <div class="perf-kpi-card">
              <div class="perf-kpi-label">${isTr ? "Statik & Logo Önbellek" : "Static & Logo Cache"}</div>
              <div class="perf-kpi-val">${((staticS.total_kb || 0) + (logosS.mem_kb || 0)).toFixed(1)} KB</div>
              <div class="perf-kpi-sub">${isTr ? "Dosya" : "Assets"}: ${staticS.entries || 0} &middot; Logo: ${logosS.mem_entries || 0} (${logosS.disk_kb || 0} KB disk)</div>
            </div>
            <div class="perf-kpi-card">
              <div class="perf-kpi-label">${isTr ? "Harita Önbelleği" : "Maps Cache"}</div>
              <div class="perf-kpi-val">${mapsS.size_kb != null ? `${mapsS.size_kb} KB` : "0 KB"}</div>
              <div class="perf-kpi-sub">${mapsS.valid != null ? mapsS.valid : ((bs.cache_stats && bs.cache_stats.valid) || 0)} / ${mapsS.max_entries || 500} ${isTr ? "kayıt" : "entries"}</div>
            </div>
          </div>

          <div class="toolbar-row" style="flex-wrap:wrap">
            <button id="stOptQuickBtn" class="btn btn-primary" type="button">${isTr ? "Hızlı Bellek Temizle & Hızlandır" : "Quick Optimize & Free RAM"}</button>
            <button id="stOptVacuumBtn" class="btn btn-teal btn-sm" type="button">${isTr ? "SQLite VACUUM & Sıkıştır" : "SQLite VACUUM & Compact"}</button>
            <button id="stClearCacheBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Tüm Önbellekleri Temizle" : "Clear All Caches"}</button>
          </div>

          ${optRes ? `<div class="card card-subtle" style="margin-top:12px;border-color:#a7f3d0;background:#ecfdf5">
            <strong style="color:#065f46">${isTr ? "Optimizasyon tamamlandı" : "Optimization complete"} (${optRes.elapsed_ms} ms)</strong>
            <div class="approval-meta" style="color:#065f46;margin-top:2px">
              RAM: ${optRes.before_rss_mb} MB &rarr; ${optRes.after_rss_mb} MB &middot;
              GC: ${optRes.gc_collected} &middot;
              DB+WAL: ${(((optRes.db && optRes.db.before_kb) || 0) + ((optRes.db && optRes.db.wal_before_kb) || 0)).toFixed(1)} KB &rarr; ${(((optRes.db && optRes.db.after_kb) || 0) + ((optRes.db && optRes.db.wal_after_kb) || 0)).toFixed(1)} KB
              (WAL: ${(optRes.db && optRes.db.wal_after_kb) || 0} KB)
              ${(optRes.db && optRes.db.vacuumed) ? " (VACUUM)" : ""}
            </div>
          </div>` : ""}

          <div class="perf-toggle-list">
            <label class="perf-toggle-item">
              <div><strong>${isTr ? "Hafif Bellek Modu" : "Low Memory Mode"}</strong><span>${isTr ? "Sohbet geçmişini ve animasyonları sınırlar, düşük RAM cihazlarda akıcı çalışır." : "Caps history & disables heavy effects for minimal RAM."}</span></div>
              <input id="pfLowMem" type="checkbox" ${perfPrefs.low_memory_mode ? "checked" : ""} />
            </label>
            <label class="perf-toggle-item">
              <div><strong>${isTr ? "Kompakt Tablolar" : "Compact Tables"}</strong><span>${isTr ? "Daha dar boşluklarla ekranda aynı anda daha fazla kayıt gösterir." : "Tighter cell padding to display more rows at once."}</span></div>
              <input id="pfCompact" type="checkbox" ${perfPrefs.compact_tables ? "checked" : ""} />
            </label>
            <label class="perf-toggle-item">
              <div><strong>${isTr ? "Animasyonları Kapat" : "Disable UI Animations"}</strong><span>${isTr ? "Geçiş efektlerini kapatarak anlık tepki süresi sağlar." : "Removes transitions for instant UI responsiveness."}</span></div>
              <input id="pfNoAnim" type="checkbox" ${perfPrefs.disable_animations ? "checked" : ""} />
            </label>
            <label class="perf-toggle-item">
              <div><strong>${isTr ? "Açılışta Otomatik Optimize Et" : "Auto-Optimize on Startup"}</strong><span>${isTr ? "Program her açıldığında WAL temizliği ve bellek küçültme uygular." : "Runs WAL checkpoint and memory shrink at startup."}</span></div>
              <input id="pfAutoOpt" type="checkbox" ${perfPrefs.auto_optimize_on_start ? "checked" : ""} />
            </label>
          </div>
          <div class="toolbar-row" style="margin-top:12px">
            <button id="stSavePerfPrefsBtn" class="btn btn-primary btn-sm" type="button">${isTr ? "Performans Tercihlerini Kaydet" : "Save Performance Preferences"}</button>
          </div>
        </div>
      `;
    } else if (tab === "ai") {
      bodyHtml = `
        <div class="card">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <h3 class="card-title">${esc(tr("settings_openrouter", "OpenRouter AI Models"))}</h3>
            <button id="stGoIntBtn" class="btn btn-secondary btn-sm" type="button">${isTr ? "Entegrasyon Merkezini Aç" : "Open Integrations"}</button>
          </div>
          <p class="status-note" style="margin-bottom:10px">${isTr ? "Yapay zeka anahtarlarınız yalnızca bilgisayarınızda tutulur. Entegrasyonlar sekmesinden tek tek de ayarlayabilirsiniz." : "AI keys stay local on this computer. You can also configure each provider from Integrations."}</p>
          ${Object.entries(keys)
            .map(([role, info]) => `<div class="card card-subtle" style="margin-bottom:10px">
              <div class="card-head" style="margin-bottom:6px">
                <strong>${esc(role.toUpperCase())}</strong>
                <span class="badge ${info.has_key ? "badge-ok" : ""}">${esc(info.key_hint || (isTr ? "Ayarlanmadı" : "Not set"))}</span>
              </div>
              <div class="form-grid" style="margin-bottom:0">
                <label>Model<input class="ak-model" data-role="${esc(role)}" type="text" value="${esc(info.model || "")}" /></label>
                <label>API Key<input class="ak-key" data-role="${esc(role)}" type="password" placeholder="${isTr ? "Yeni API anahtarı..." : "New API key..."}" /></label>
              </div>
            </div>`).join("")}
          <div class="toolbar-row" style="margin-top:10px">
            <button id="stSaveKeysBtn" class="btn btn-primary" type="button">${esc(tr("settings_save_keys", "Save AI Models & Keys"))}</button>
            <button id="stTestKeyBtn" class="btn btn-teal" type="button">${esc(tr("settings_verify_seo", "Verify SEO Key"))}</button>
          </div>
        </div>
      `;
    } else if (tab === "team") {
      bodyHtml = `
        <div class="card">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <h3 class="card-title">${esc(tr("plan_title", "Team Seats & Plan"))}</h3>
            <span class="badge ${plan.tier === "pro" ? "badge-ok" : "badge-info"}">${esc(plan.tier === "pro" ? tr("plan_pro_badge", "Pro Plan") : tr("plan_free_badge", "Free (Max 5)"))}</span>
          </div>
          <div class="seat-meter-wrap">
            <div class="seat-meter-head">
              <span>${isTr ? "Aktif Çalışan Koltuğu" : "Active Employee Seats"}</span>
              <span>${plan.seats_used || 0} / ${plan.seat_limit || 5}</span>
            </div>
            <div class="seat-meter-track">
              <div class="seat-meter-fill ${(plan.seats_used || 0) >= (plan.seat_limit || 5) ? "full" : ""}" style="width:${seatPct}%"></div>
            </div>
          </div>
          <p class="status-note">${isTr ? "Ücretsiz sürümde en fazla 5 aktif çalışan aynı paneli paylaşabilir. 5 üzeri ekip için Pro lisans gereklidir. Çoklu kullanıcı paylaşımından önce Giriş Kilidi'ni açın." : "Free tier allows up to 5 active employees. Upgrade to Pro for larger teams. Enable Login Lock before sharing access."}</p>
          <div class="toolbar-row" style="margin:10px 0">
            <button id="stManageOpsBtn" class="btn btn-primary btn-sm" type="button">${esc(tr("settings_manage_ops", "Sign In / Add Operator"))}</button>
            <button id="stProPlanBtn" class="btn btn-teal btn-sm" type="button">${esc(tr("plan_upgrade_btn", "Upgrade / License"))}</button>
            <button id="stToggleLockBtn" class="btn btn-secondary btn-sm" type="button">${esc(auth.auth_required ? tr("settings_toggle_lock_off", "Disable Login Lock") : tr("settings_toggle_lock_on", "Enable Login Lock"))}</button>
            <button id="stRegModeBtn" class="btn btn-secondary btn-sm" type="button">${auth.registration_mode === "admin_only" ? (isTr ? "Kayıt: Sadece Admin" : "Signup: Admin Only") : (isTr ? "Kayıt: Açık" : "Signup: Open")}</button>
            ${auth.signed_in_user ? `<button id="stSignOutBtn" class="btn btn-danger btn-sm" type="button">${esc(tr("settings_sign_out", "Sign Out"))} (${esc(auth.signed_in_user.username)})</button>` : ""}
          </div>
          ${(auth.users || []).length ? `
            <div class="table-wrap">
            <table class="op-table">
              <thead><tr><th>${isTr ? "Kullanıcı" : "Operator"}</th><th>${isTr ? "Departman" : "Dept"}</th><th>${isTr ? "Rol" : "Role"}</th><th>${isTr ? "Durum" : "Status"}</th><th>${isTr ? "Yönetim" : "Admin Actions"}</th></tr></thead>
              <tbody>
                ${(auth.users || []).map((u) => {
                  const active = u.is_active !== 0;
                  const isAdm = u.role === "admin";
                  return `<tr>
                    <td><strong>${esc(u.display_name || u.username)}</strong><br/><span class="approval-meta">@${esc(u.username)}</span></td>
                    <td>${esc(u.department || "General")}</td>
                    <td><span class="badge ${isAdm ? "badge-info" : "badge-muted"}">${isAdm ? (isTr ? "Yönetici" : "Admin") : (isTr ? "Çalışan" : "Member")}</span></td>
                    <td><span class="badge ${active ? "badge-ok" : "badge-danger"}">${active ? (isTr ? "Aktif" : "Active") : (isTr ? "Pasif" : "Inactive")}</span></td>
                    <td>
                      <div style="display:flex;gap:4px;flex-wrap:wrap">
                        <button type="button" class="btn btn-secondary btn-sm op-role-btn" data-user="${esc(u.username)}" data-next="${isAdm ? "member" : "admin"}">${isAdm ? (isTr ? "Üye Yap" : "Demote") : (isTr ? "Admin Yap" : "Make Admin")}</button>
                        <button type="button" class="btn btn-secondary btn-sm op-reset-btn" data-user="${esc(u.username)}">${isTr ? "Şifre" : "Reset PW"}</button>
                        <button type="button" class="btn btn-secondary btn-sm op-toggle-btn" data-user="${esc(u.username)}" data-next="${active ? "0" : "1"}">${active ? (isTr ? "Pasifleştir" : "Disable") : (isTr ? "Aktifleştir" : "Enable")}</button>
                        <button type="button" class="btn btn-danger btn-sm op-del-btn" data-user="${esc(u.username)}">${isTr ? "Sil" : "Del"}</button>
                      </div>
                    </td>
                  </tr>`;
                }).join("")}
              </tbody>
            </table>
            </div>` : `<div class="empty-box" style="margin-top:8px">${isTr ? "Henüz çalışan hesabı oluşturulmadı. İlk oluşturulan hesap Yönetici (Admin) olur." : "No operators yet. First created account becomes Admin."}</div>`}
          ${(auth.users || []).length ? `<div class="form-grid" style="margin-top:12px;padding-top:10px;border-top:1px solid #edf1f6">
              <label>${isTr ? "Çalışan Hesabı" : "Operator Account"}
                <select id="stOpUserSel">
                  ${(auth.users || []).map((u) => `<option value="${esc(u.username)}">${esc(u.display_name || u.username)} (@${esc(u.username)})</option>`).join("")}
                </select>
              </label>
              <label>${isTr ? "WhatsApp Telefon" : "WhatsApp Phone"}
                <input id="stOpPhone" type="text" value="${esc(((auth.users || [])[0] && (auth.users || [])[0].phone) || "")}" placeholder="+90 555 000 0000" />
              </label>
              <label>${isTr ? "Departman (Oto-Grup)" : "Department (Auto-Group)"}
                <input id="stOpDept" type="text" value="${esc(((auth.users || [])[0] && (auth.users || [])[0].department) || "General")}" placeholder="${isTr ? "Satış & Teklif" : "Sales & Outreach"}" />
              </label>
              <div style="display:flex;align-items:flex-end">
                <button id="stOpSaveBtn" class="btn btn-secondary btn-sm" style="width:100%" type="button">${isTr ? "Güncelle & Grupları Eşitle" : "Update Operator & Sync Groups"}</button>
              </div>
            </div>` : ""}
        </div>
      `;
    } else if (tab === "database") {
      bodyHtml = `
        <div class="card">
          <div class="card-head" style="flex-wrap:wrap;gap:8px">
            <h3 class="card-title">${esc(tr("settings_db_health", "SQLite WAL Health & Portable Exports"))}</h3>
            <span class="badge ${health.ok ? "badge-ok" : "badge-danger"}">${esc(health.quick_check || "ok").toUpperCase()} (${esc(health.journal_mode || "wal")})</span>
          </div>
          <div class="kv-list" style="margin-bottom:12px">
            <div class="kv-key">${isTr ? "Veritabanı Dosyası" : "Database File"}</div><div class="kv-val">${esc(health.db_path || "crm_database.db")} (${health.size_kb || 0} KB &middot; WAL ${health.wal_kb || 0} KB)</div>
            <div class="kv-key">${isTr ? "Sayfa / Boşluk" : "Pages / Freelist"}</div><div class="kv-val">${health.page_count || 0} ${isTr ? "sayfa" : "pages"} &middot; ${health.freelist_count || 0} ${isTr ? "boş" : "free"} &middot; ${isTr ? "Havuz" : "Pool"} ${health.pool_idle || 0}/${health.pool_max || 4}</div>
            <div class="kv-key">${isTr ? "Kayıtlı Veri" : "Stored Records"}</div><div class="kv-val">${isTr ? "Müşteri" : "Leads"}: ${tblCounts.leads || 0} | ${isTr ? "Teklif" : "Quotes"}: ${tblCounts.quotes || 0} | ${isTr ? "Görev" : "Tasks"}: ${tblCounts.tasks || 0} | ${isTr ? "Kuyruk" : "Queue"}: ${tblCounts.mail_queue || 0} | Log: ${tblCounts.campaign_logs || 0}</div>
          </div>
          <div class="export-group">
            <a href="/api/export/database.db" class="btn btn-primary btn-sm">${isTr ? "Tam Yedek (.db)" : "Hot Backup (.db)"}</a>
            <a href="/api/export/crm.json" class="btn btn-secondary btn-sm">JSON</a>
            <a href="/api/export/crm.csv" class="btn btn-secondary btn-sm">CRM CSV</a>
            <a href="/api/export/crm.xlsx" class="btn btn-secondary btn-sm">CRM XLSX</a>
            <a href="/api/export/contacts.vcf" class="btn btn-secondary btn-sm">vCard (.vcf)</a>
          </div>
          <div class="toolbar-row" style="margin-top:14px;padding-top:12px;border-top:1px solid #edf1f6">
            <button id="stReplayTourBtn" class="btn btn-secondary btn-sm" type="button">${esc(tr("settings_replay_tour", "Replay Guided Tour"))}</button>
          </div>
        </div>
      `;
    }

    root.innerHTML = `
      <div class="st-tabs" role="tablist" aria-label="${isTr ? "Ayarlar Bölümleri" : "Settings Sections"}">
        ${tabs.map((t) => `<button type="button" role="tab" aria-selected="${tab === t.id}" class="st-tab ${tab === t.id ? "active" : ""}" data-st-tab="${t.id}">${esc(t.label)}</button>`).join("")}
      </div>
      <div class="st-panel">${bodyHtml}</div>
    `;

    root.querySelectorAll("[data-st-tab]").forEach((btn) => {
      btn.onclick = () => {
        state.settingsTab = btn.dataset.stTab;
        renderSettings(root);
      };
    });

    if (tab === "company") {
      if ($("stColorPicker") && $("stColor")) {
        $("stColorPicker").oninput = () => { $("stColor").value = $("stColorPicker").value; };
        $("stColor").oninput = () => {
          if (/^#[0-9a-fA-F]{6}$/.test($("stColor").value)) $("stColorPicker").value = $("stColor").value;
        };
      }
      root.querySelectorAll(".logo-swatch").forEach((btn) => {
        btn.onclick = () => {
          const hex = btn.dataset.hex;
          if ($("stColor")) $("stColor").value = hex;
          if ($("stColorPicker")) $("stColorPicker").value = hex;
        };
      });
      const dz = $("stLogoDropzone");
      const fi = $("stLogoFile");
      if (fi) fi.onchange = (ev) => uploadLogoFile(ev.target.files && ev.target.files[0], comp);
      if (dz) {
        ["dragenter", "dragover"].forEach((evName) => {
          dz.addEventListener(evName, (ev) => { ev.preventDefault(); dz.classList.add("dragover"); });
        });
        ["dragleave", "drop"].forEach((evName) => {
          dz.addEventListener(evName, (ev) => { ev.preventDefault(); dz.classList.remove("dragover"); });
        });
        dz.addEventListener("drop", (ev) => {
          const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
          if (f) uploadLogoFile(f, comp);
        });
      }
      root.querySelectorAll(".prof-logo-file").forEach((inp) => {
        inp.onchange = (ev) => uploadLogoFile(ev.target.files && ev.target.files[0], inp.dataset.comp);
      });
      $("stSaveProfBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/profiles/save", {
            company: comp,
            display_name: $("stName").value,
            color: $("stColor").value,
            logo_url: $("stLogoUrl") ? $("stLogoUrl").value : "",
            phone: $("stPhone").value,
            website: $("stWeb").value,
            address: $("stAddr").value,
            store_type: $("stStoreType") ? $("stStoreType").value : "Merkez",
            tax_office: $("stTaxOffice") ? $("stTaxOffice").value : "",
            tax_id: $("stTaxId") ? $("stTaxId").value : "",
            mersis_no: $("stMersis") ? $("stMersis").value : "",
            iban: $("stIban") ? $("stIban").value : "",
          });
          state.bootstrap = res.bootstrap;
          state.logoVersion += 1;
          showToast(isTr ? "Şirket / şube profili kaydedildi." : "Company profile saved locally.", "success");
          updateChrome();
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
      if ($("stLogoResetBtn")) {
        $("stLogoResetBtn").onclick = async () => {
          try {
            const res = await apiPost("/api/profiles/save", { company: comp, logo_reset: true });
            state.bootstrap = res.bootstrap;
            state.logoVersion += 1;
            state.lastLogoStats = null;
            showToast(isTr ? "Logo varsayılan monograma sıfırlandı." : "Logo reset.", "success");
            updateChrome();
            renderSettings(root);
          } catch (e) { showToast(e.message, true); }
        };
      }
      root.querySelectorAll(".prof-sel-btn").forEach((b) => {
        b.onclick = async () => {
          try {
            const res = await apiPost("/api/profiles/select", { company: b.dataset.comp });
            state.bootstrap = res.bootstrap;
            state.logoVersion += 1;
            state.lastLogoStats = null;
            updateChrome();
            renderSettings(root);
          } catch (e) { showToast(e.message, true); }
        };
      });
      root.querySelectorAll(".prof-del-btn").forEach((b) => {
        b.onclick = async () => {
          const pn = b.dataset.comp;
          if (!window.confirm(isTr ? `'${pn}' profilini silmek istiyor musunuz?` : `Delete profile '${pn}'?`)) return;
          try {
            const res = await apiPost("/api/profiles/delete", { company: pn });
            state.bootstrap = res.bootstrap;
            state.logoVersion += 1;
            showToast(isTr ? "Şirket / dükkan profili silindi." : "Profile deleted.", "success");
            updateChrome();
            renderSettings(root);
          } catch (e) { showToast(e.message, true); }
        };
      });
      $("stCreateProfBtn").onclick = async () => {
        const newName = ($("stNewProfileName").value || "").trim();
        if (!newName) { showToast(isTr ? "Yeni profil adı girin." : "Enter a profile name.", true); return; }
        try {
          const res = await apiPost("/api/profiles/create", { company: newName, display_name: newName });
          state.bootstrap = res.bootstrap;
          state.logoVersion += 1;
          state.lastLogoStats = null;
          showToast(isTr ? `'${newName}' profili oluşturuldu.` : `Created '${newName}'.`, "success");
          updateChrome();
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
    } else if (tab === "mail") {
      root.querySelectorAll(".mail-preset-btn").forEach((btn) => {
        btn.onclick = () => {
          const picked = mailPresets.find((p) => p.id === btn.dataset.preset);
          if (!picked) return;
          $("stSmtpHost").value = picked.smtp_host || "";
          $("stSmtpPort").value = picked.smtp_port || 465;
          $("stImapHost").value = picked.imap_host || "";
          showToast(`${picked.label}: ${picked.note || "Preset applied."}`, "info");
        };
      });
      $("stSaveMailBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/profiles/save", {
            company: comp,
            smtp_email: $("stMail").value,
            smtp_password: $("stPass").value,
            smtp_host: $("stSmtpHost").value,
            smtp_port: Number($("stSmtpPort").value || 465),
            imap_host: $("stImapHost").value,
            default_mail_format: $("stMailFmt").value,
            signature_title: $("stSig").value,
            signature_text: $("stSigText").value,
          });
          state.bootstrap = res.bootstrap;
          showToast(isTr ? "E-posta ve imza ayarları kaydedildi." : "Mail settings saved.", "success");
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
      $("stSmtpTestBtn").onclick = async () => {
        try {
          showToast(isTr ? "SMTP bağlantısı test ediliyor..." : "Testing SMTP connection...");
          const res = await apiPost("/api/mail/test-connection", {
            smtp_email: $("stMail").value,
            smtp_password: $("stPass").value,
            smtp_host: $("stSmtpHost").value,
            smtp_port: Number($("stSmtpPort").value || 465),
          });
          showToast(res.message || "SMTP connection passed.", "success");
        } catch (e) { showToast(e.message, true); }
      };
      $("stImapTestBtn").onclick = async () => {
        try {
          showToast(isTr ? "IMAP bağlantısı test ediliyor..." : "Testing IMAP connection...");
          const res = await apiPost("/api/imap/test", {
            email: $("stMail").value,
            password: $("stPass").value || undefined,
            host: $("stImapHost").value || undefined,
            port: 993,
          });
          showToast(res.message || "IMAP connection passed.", "success");
        } catch (e) { showToast(e.message, true); }
      };
    } else if (tab === "performance") {
      if (!pStats) loadPerfStats(false);
      $("stPerfRefreshBtn").onclick = () => loadPerfStats(false);
      const runOpt = async (vacuum, clearMaps) => {
        try {
          showToast(isTr ? "Bellek ve veritabanı optimize ediliyor..." : "Optimizing memory & database...");
          const res = await apiPost("/api/system/optimize", {
            vacuum,
            clear_caches: true,
            clear_maps: clearMaps,
          });
          state.lastOptimizeRes = res;
          state.lastPerfStats = res.stats;
          if (res.stats && res.stats.caches && res.stats.caches.maps) {
            state.bootstrap.cache_stats = res.stats.caches.maps;
          }
          showToast(isTr ? `Optimizasyon tamam (${res.elapsed_ms} ms).` : `Optimized (${res.elapsed_ms} ms).`, "success");
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
      $("stOptQuickBtn").onclick = () => runOpt(false, false);
      $("stOptVacuumBtn").onclick = () => runOpt(true, false);
      $("stClearCacheBtn").onclick = () => runOpt(false, true);
      $("stSavePerfPrefsBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/ui/prefs", {
            perf_prefs: {
              low_memory_mode: $("pfLowMem").checked,
              compact_tables: $("pfCompact").checked,
              disable_animations: $("pfNoAnim").checked,
              auto_optimize_on_start: $("pfAutoOpt").checked,
            },
          });
          state.bootstrap.ui_prefs = res.ui_prefs;
          applyPerfPrefs();
          showToast(isTr ? "Performans tercihleri uygulandı ve kaydedildi." : "Performance preferences saved.", "success");
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
    } else if (tab === "ai") {
      if ($("stGoIntBtn")) $("stGoIntBtn").onclick = () => setView("integrations");
      $("stSaveKeysBtn").onclick = async () => {
        const payload = {};
        root.querySelectorAll(".ak-model").forEach((el) => {
          const role = el.dataset.role;
          payload[role] = payload[role] || {};
          payload[role].model = el.value;
        });
        root.querySelectorAll(".ak-key").forEach((el) => {
          const role = el.dataset.role;
          payload[role] = payload[role] || {};
          if (el.value.trim()) payload[role].key = el.value.trim();
        });
        try {
          const res = await apiPost("/api/api-keys/save", { api_keys: payload });
          state.bootstrap.api_keys = res.api_keys;
          showToast(isTr ? "Yapay zeka modelleri ve anahtarlar kaydedildi." : "OpenRouter models and keys saved locally.", "success");
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
      $("stTestKeyBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/api-keys/test", { role: "seo" });
          showToast(res.message || "Key verified.");
        } catch (e) { showToast(e.message, true); }
      };
    } else if (tab === "team") {
      if ($("stProPlanBtn")) {
        $("stProPlanBtn").onclick = () => {
          $("proPlanFeedback").style.display = "none";
          $("proPlanDialog").showModal();
        };
      }
      if ($("stRegModeBtn")) {
        $("stRegModeBtn").onclick = async () => {
          const nextMode = auth.registration_mode === "admin_only" ? "open" : "admin_only";
          try {
            const res = await apiPost("/api/auth/registration-mode", { mode: nextMode });
            state.bootstrap.auth = res.auth;
            showToast(nextMode === "admin_only" ? (isTr ? "Kayıt modu: Sadece Yönetici ekleyebilir." : "Signup restricted to admins.") : (isTr ? "Kayıt modu: Açık kayıt." : "Open signup enabled."), "success");
            renderSettings(root);
          } catch (err) { showToast(err.message, true); }
        };
      }
      root.querySelectorAll(".op-role-btn").forEach((btn) => {
        btn.onclick = async () => {
          try {
            const res = await apiPost("/api/operators/role", { username: btn.dataset.user, role: btn.dataset.next });
            state.bootstrap.auth = res.auth;
            showToast(res.message || "Rol güncellendi.", "success");
            updateChrome();
            renderSettings(root);
          } catch (err) { showToast(err.message, true); }
        };
      });
      root.querySelectorAll(".op-reset-btn").forEach((btn) => {
        btn.onclick = () => {
          state.resetPwTarget = btn.dataset.user;
          $("resetPwTitle").textContent = isTr ? `Şifre Sıfırla: @${btn.dataset.user}` : `Reset Password: @${btn.dataset.user}`;
          $("resetPwInput").value = "";
          $("resetPwFeedback").style.display = "none";
          $("resetPwDialog").showModal();
        };
      });
      root.querySelectorAll(".op-del-btn").forEach((btn) => {
        btn.onclick = async () => {
          const u = btn.dataset.user;
          if (!window.confirm(isTr ? `@${u} hesabını kalıcı olarak silmek istiyor musunuz?` : `Delete operator @${u} permanently?`)) return;
          try {
            const res = await apiPost("/api/operators/delete", { username: u });
            state.bootstrap.auth = res.auth;
            showToast(res.message || "Kullanıcı silindi.", "success");
            updateChrome();
            renderSettings(root);
          } catch (err) { showToast(err.message, true); }
        };
      });
      root.querySelectorAll(".op-toggle-btn").forEach((btn) => {
        btn.onclick = async () => {
          try {
            const res = await apiPost("/api/operators/status", { username: btn.dataset.user, is_active: btn.dataset.next === "1" });
            state.bootstrap.auth = res.auth;
            showToast(res.message || "Updated.", "success");
            updateChrome();
            renderSettings(root);
          } catch (err) {
            showToast(err.message, true);
            if (err.message && err.message.toLowerCase().includes("seat")) $("proPlanDialog").showModal();
          }
        };
      });
      $("stManageOpsBtn").onclick = () => openAuthModal("login", false);
      if ($("stOpUserSel") && $("stOpSaveBtn")) {
        $("stOpUserSel").onchange = () => {
          const picked = (auth.users || []).find((u) => u.username === $("stOpUserSel").value);
          if (picked) {
            $("stOpPhone").value = picked.phone || "";
            $("stOpDept").value = picked.department || "General";
          }
        };
        $("stOpSaveBtn").onclick = async () => {
          try {
            const res = await apiPost("/api/team/operators/update", {
              username: $("stOpUserSel").value,
              phone: $("stOpPhone").value,
              department: $("stOpDept").value,
            });
            state.bootstrap.auth = res.auth;
            state.bootstrap.team = res.team;
            showToast(res.message || "Operator updated and groups synchronized.", "success");
            renderSettings(root);
          } catch (e) { showToast(e.message, true); }
        };
      }
      $("stToggleLockBtn").onclick = async () => {
        try {
          const res = await apiPost("/api/auth/lock", { enabled: !auth.auth_required });
          state.bootstrap.auth = res.auth;
          showToast(res.auth.auth_required ? "Workspace login lock enabled." : "Workspace returned to local open mode.", "success");
          updateChrome();
          renderSettings(root);
        } catch (e) { showToast(e.message, true); }
      };
      if ($("stSignOutBtn")) {
        $("stSignOutBtn").onclick = async () => {
          const res = await apiPost("/api/auth/logout", {});
          state.bootstrap = res.bootstrap;
          showToast("Signed out.");
          updateChrome();
          renderView();
        };
      }
    } else if (tab === "database") {
      if ($("stReplayTourBtn")) $("stReplayTourBtn").onclick = () => startTour(0);
    }
  }

  // ── Guided Onboarding Bubble Tour, Language & Fullscreen ────
  function getTourSteps() {
    if (window.FindixI18n && typeof window.FindixI18n.getTourSteps === "function") {
      return window.FindixI18n.getTourSteps();
    }
    return [];
  }

  function positionTourStep() {
    const steps = getTourSteps();
    const overlay = $("tourOverlay");
    if (!overlay || !state.tourActive || !steps.length) return;
    const step = steps[state.tourIndex] || steps[0];
    const target = document.querySelector(step.target);
    const hl = $("tourHighlight");
    const pop = $("tourPopover");

    $("tourStepBadge").textContent = `${tr("tour_step_prefix", "Step")} ${state.tourIndex + 1} / ${steps.length}`;
    $("tourTitle").textContent = step.title;
    $("tourBody").textContent = step.body;
    $("tourBackBtn").style.visibility = state.tourIndex === 0 ? "hidden" : "visible";
    $("tourNextBtn").textContent = state.tourIndex === steps.length - 1 ? tr("tour_done", "Finish") : tr("tour_next", "Next");
    $("tourDots").innerHTML = steps
      .map((_, i) => `<span class="tour-dot ${i === state.tourIndex ? "active" : ""}"></span>`)
      .join("");

    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
      const rect = target.getBoundingClientRect();
      const pad = 6;
      hl.style.display = "block";
      hl.style.top = `${Math.max(4, rect.top - pad)}px`;
      hl.style.left = `${Math.max(4, rect.left - pad)}px`;
      hl.style.width = `${Math.min(window.innerWidth - 8, rect.width + pad * 2)}px`;
      hl.style.height = `${Math.min(window.innerHeight - 8, rect.height + pad * 2)}px`;

      const popW = Math.min(340, window.innerWidth - 28);
      const popH = 205;
      let top = rect.bottom + 16;
      let left = rect.left;
      if (top + popH > window.innerHeight - 16) {
        top = Math.max(16, rect.top - popH - 16);
      }
      if (rect.right + popW + 24 < window.innerWidth && rect.left < 240 && rect.top > 90) {
        left = rect.right + 14;
        top = Math.max(16, Math.min(window.innerHeight - popH - 16, rect.top));
      }
      left = Math.max(14, Math.min(window.innerWidth - popW - 14, left));
      pop.style.top = `${top}px`;
      pop.style.left = `${left}px`;
    } else {
      hl.style.display = "none";
      pop.style.top = "50%";
      pop.style.left = "calc(50% - 170px)";
    }
  }

  function startTour(idx) {
    const steps = getTourSteps();
    if (!steps.length) return;
    state.tourIndex = Math.max(0, Math.min(idx || 0, steps.length - 1));
    state.tourActive = true;
    $("tourOverlay").hidden = false;
    positionTourStep();
  }

  async function finishTour(markCompleted) {
    state.tourActive = false;
    if ($("tourOverlay")) $("tourOverlay").hidden = true;
    if (markCompleted) {
      try {
        localStorage.setItem("findix24_tour_done", "1");
      } catch (_err) { /* ignore */ }
      if (state.bootstrap && state.bootstrap.ui_prefs) {
        state.bootstrap.ui_prefs.tour_completed = true;
      }
      try {
        await apiPost("/api/ui/prefs", { tour_completed: true });
      } catch (_err) { /* ignore when locked/offline */ }
    }
  }

  async function switchLanguage(lang) {
    const next = window.FindixI18n ? window.FindixI18n.setLang(lang) : lang;
    if (state.bootstrap && state.bootstrap.ui_prefs) state.bootstrap.ui_prefs.lang = next;
    updateChrome();
    renderView();
    if (state.tourActive) positionTourStep();
    showToast(tr("lang_switched", next === "tr" ? "Dil Türkçe olarak değiştirildi." : "Language switched to English."));
    try {
      await apiPost("/api/ui/prefs", { lang: next });
    } catch (_err) { /* localStorage already updated */ }
  }

  async function toggleFullscreen() {
    const shell = $("appShell");
    if (document.fullscreenElement) {
      try {
        await document.exitFullscreen();
      } catch (_err) { /* fallback */ }
      shell.classList.remove("fx-focus-fullscreen");
    } else if (document.documentElement.requestFullscreen) {
      try {
        await document.documentElement.requestFullscreen();
        shell.classList.add("fx-focus-fullscreen");
      } catch (_err) {
        shell.classList.toggle("fx-focus-fullscreen");
      }
    } else {
      shell.classList.toggle("fx-focus-fullscreen");
    }
    applyStaticI18n();
  }

  // ── Bootstrap & Event Wiring ────────────────────────────────
  async function refreshBootstrap() {
    state.bootstrap = await apiGet("/api/bootstrap");
    const prefs = state.bootstrap.ui_prefs || {};
    let localLang = "";
    try {
      localLang = localStorage.getItem("findix24_lang") || "";
    } catch (_err) { /* ignore */ }
    if (!localLang && prefs.lang && window.FindixI18n) {
      window.FindixI18n.setLang(prefs.lang);
    }
    updateChrome();
    renderView();
  }

  function tickClock() {
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, "0");
    const mm = String(now.getMinutes()).padStart(2, "0");
    $("fxClock").textContent = `${hh}:${mm}`;
  }

  function openAuthModal(mode, locked) {
    const isTr = currentLang() === "tr";
    state.authMode = mode === "register" ? "register" : "login";
    const isReg = state.authMode === "register";
    const auth = (state.bootstrap && state.bootstrap.auth) || {};
    const plan = auth.plan || { seats_used: 0, seat_limit: 5, tier: "free" };
    $("authTabLogin").classList.toggle("active", !isReg);
    $("authTabRegister").classList.toggle("active", isReg);
    $("auDispWrap").style.display = isReg ? "flex" : "none";
    $("auMailWrap").style.display = isReg ? "flex" : "none";
    if ($("auPhoneWrap")) $("auPhoneWrap").style.display = isReg ? "flex" : "none";
    if ($("auDeptWrap")) $("auDeptWrap").style.display = isReg ? "flex" : "none";
    if ($("auRoleWrap")) $("auRoleWrap").style.display = isReg ? "flex" : "none";
    if ($("authSeatBanner")) {
      $("authSeatBanner").style.display = isReg ? "flex" : "none";
      $("authSeatBanner").innerHTML = `<span>${isTr ? "Koltuk Durumu:" : "Seats:"} <strong>${plan.seats_used || 0} / ${plan.seat_limit || 5}</strong></span><span>${plan.tier === "pro" ? "Pro" : (isTr ? "Ücretsiz (Maks 5)" : "Free (Max 5)")}</span>`;
    }
    $("authSubmitBtn").textContent = isReg ? (isTr ? "Kullanıcı Oluştur" : "Create Operator") : (isTr ? "Giriş Yap" : "Sign In");
    $("btnCloseAuth").style.display = locked ? "none" : "inline-flex";
    $("authErrorMsg").style.display = "none";
    if (!$("authDialog").open) {
      $("authDialog").showModal();
    }
    $("auUsername").focus();
  }

  function wireGlobalEvents() {
    $("btnCollapseNav").onclick = () => $("appShell").classList.toggle("nav-collapsed");
    $("btnWordmarkHome").onclick = () => navigate("dashboard");
    $("btnOpenHub").onclick = () => navigate("hub");
    $("btnOperator").onclick = () => openAuthModal("login", false);
    $("btnOpenSettings").onclick = () => navigate("settings");
    $("btnNavOpenMap").onclick = () => navigate("map");
    if ($("btnLangTr")) $("btnLangTr").onclick = () => switchLanguage("tr");
    if ($("btnLangEn")) $("btnLangEn").onclick = () => switchLanguage("en");
    if ($("btnStartTour")) $("btnStartTour").onclick = () => startTour(0);
    if ($("btnFullscreen")) $("btnFullscreen").onclick = toggleFullscreen;
    if ($("tourBackBtn")) {
      $("tourBackBtn").onclick = () => {
        state.tourIndex = Math.max(0, state.tourIndex - 1);
        positionTourStep();
      };
    }
    if ($("tourNextBtn")) {
      $("tourNextBtn").onclick = () => {
        const steps = getTourSteps();
        if (state.tourIndex >= steps.length - 1) finishTour(true);
        else {
          state.tourIndex += 1;
          positionTourStep();
        }
      };
    }
    if ($("tourSkipBtn")) $("tourSkipBtn").onclick = () => finishTour(true);
    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement) $("appShell").classList.remove("fx-focus-fullscreen");
      applyStaticI18n();
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        if (state.tourActive) finishTour(true);
        else if ($("crmDrawer") && !$("crmDrawer").hidden) closeDrawer();
      }
    });
    if ($("btnCloseInt")) $("btnCloseInt").onclick = () => $("integrationDialog").close();
    if ($("btnTestInt")) {
      $("btnTestInt").onclick = async () => {
        if (!state.activeIntegration) return;
        const fb = $("intDialogFeedback");
        fb.style.display = "block";
        fb.textContent = currentLang() === "tr" ? "Bağlantı test ediliyor..." : "Testing connection...";
        try {
          const res = await apiPost("/api/integrations/test", { id: state.activeIntegration.id, fields: collectIntegrationFields() });
          fb.textContent = res.message || "OK";
          fb.style.color = "var(--bx-ok)";
          showToast(res.message || "OK", "success");
        } catch (err) {
          fb.textContent = err.message;
          fb.style.color = "var(--bx-danger)";
          showToast(err.message, true);
        }
      };
    }
    if ($("intForm")) {
      $("intForm").onsubmit = async (ev) => {
        ev.preventDefault();
        if (!state.activeIntegration) return;
        try {
          const res = await apiPost("/api/integrations/save", { id: state.activeIntegration.id, fields: collectIntegrationFields() });
          if (res.bootstrap) state.bootstrap = res.bootstrap;
          else state.bootstrap.integration_statuses = res.integration_statuses;
          $("integrationDialog").close();
          showToast(currentLang() === "tr" ? "API ayarları yerel olarak kaydedildi." : "Credentials saved locally.", "success");
          if (state.view === "integrations") renderView();
        } catch (err) {
          const fb = $("intDialogFeedback");
          fb.style.display = "block";
          fb.style.color = "var(--bx-danger)";
          fb.textContent = err.message;
        }
      };
    }
    if ($("btnCloseProPlan")) $("btnCloseProPlan").onclick = () => $("proPlanDialog").close();
    if ($("proPlanForm")) {
      $("proPlanForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fb = $("proPlanFeedback");
        try {
          const res = await apiPost("/api/plan/activate", { license_key: $("proLicenseInput").value });
          state.bootstrap.auth = res.auth;
          $("proPlanDialog").close();
          showToast(res.message || "Pro plan activated!", "success");
          updateChrome();
          renderView();
        } catch (err) {
          fb.style.display = "block";
          fb.style.color = "var(--bx-danger)";
          fb.textContent = err.message;
        }
      };
    }
    window.addEventListener("message", async (ev) => {
      if (ev.origin !== window.location.origin) return;
      const d = ev.data;
      if (d && d.type === "findix24_compare" && d.a && d.b) {
        state.cmpPrefillA = d.a.website || "";
        state.cmpPrefillB = d.b.website || "";
        navigate("compare");
        try {
          showToast(currentLang() === "tr" ? `${d.a.name} vs ${d.b.name} kıyaslanıyor...` : `Comparing ${d.a.name} vs ${d.b.name}...`);
          const res = await apiPost("/api/compare/companies", { url_a: state.cmpPrefillA, url_b: state.cmpPrefillB });
          state.lastCompareData = res.data;
          if (state.view === "compare") renderCompare($("viewRoot"));
        } catch (err) {
          showToast(err.message, true);
        }
      }
    });
    window.addEventListener("resize", () => {
      if (state.tourActive) positionTourStep();
    });
    $("btnCloseDrawer").onclick = closeDrawer;
    $("drawerBackdrop").onclick = closeDrawer;

    if ($("btnCloseResetPw")) $("btnCloseResetPw").onclick = () => $("resetPwDialog").close();
    if ($("resetPwForm")) {
      $("resetPwForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fb = $("resetPwFeedback");
        try {
          const res = await apiPost("/api/operators/reset-password", { username: state.resetPwTarget, new_password: $("resetPwInput").value });
          $("resetPwDialog").close();
          showToast(res.message || "Şifre sıfırlandı.", "success");
        } catch (err) {
          fb.style.display = "block";
          fb.style.color = "var(--bx-danger)";
          fb.textContent = err.message;
        }
      };
    }
    $("authTabLogin").onclick = () => openAuthModal("login", $("btnCloseAuth").style.display === "none");
    $("authTabRegister").onclick = () => openAuthModal("register", $("btnCloseAuth").style.display === "none");
    $("btnCloseAuth").onclick = () => $("authDialog").close();
    $("authForm").onsubmit = async (ev) => {
      ev.preventDefault();
      $("authErrorMsg").style.display = "none";
      const isReg = state.authMode === "register";
      const endpoint = isReg ? "/api/auth/register" : "/api/auth/login";
      try {
        const res = await apiPost(endpoint, {
          username: $("auUsername").value,
          password: $("auPassword").value,
          display_name: $("auDisplay").value,
          email: $("auEmail").value,
          phone: $("auPhone") ? $("auPhone").value : "",
          department: $("auDepartment") ? $("auDepartment").value : "General",
          role: $("auRole") ? $("auRole").value : "member",
        });
        state.bootstrap = res.bootstrap;
        $("authForm").reset();
        $("authDialog").close();
        showToast(res.message || `Signed in as ${res.user.username}.`, "success");
        updateChrome();
        renderView();
      } catch (err) {
        $("authErrorMsg").textContent = err.message;
        $("authErrorMsg").style.display = "block";
      }
    };

    $("sbBtnRefresh").onclick = () => refreshBootstrap().then(() => showToast("Workspace synced."));
    $("sbBtnQueue").onclick = () => navigate("queue");
    $("sbBtnCompare").onclick = () => navigate("compare");
    $("sbBtnMap").onclick = () => navigate("map");

    $("globalSearch").oninput = () => {
      if (state.view !== "dashboard" && state.view !== "crm") return;
      if (state.searchTimer) clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(() => renderView(), 120);
    };

    $("companySwitch").onchange = async (e) => {
      try {
        const res = await apiPost("/api/profiles/select", { company: e.target.value });
        state.bootstrap = res.bootstrap;
        state.selectedLeads = new Set();
        state.crmGroupFilter = "All";
        closeDrawer();
        showToast(currentLang() === "tr" ? `Aktif şirket: ${e.target.value}` : `Switched active company to ${e.target.value}.`);
        updateChrome();
        renderView();
      } catch (err) {
        showToast(err.message, true);
      }
    };

    $("btnQuickNewLead").onclick = () => {
      $("newLeadForm").reset();
      $("newLeadDialog").showModal();
    };
    $("btnCancelNewLead").onclick = () => $("newLeadDialog").close();
    $("newLeadForm").onsubmit = async (ev) => {
      ev.preventDefault();
      try {
        const res = await apiPost("/api/leads", {
          business_name: $("nlName").value,
          stage: $("nlStage").value,
          email: $("nlMail").value,
          phone: $("nlPhone").value,
          website: $("nlWeb").value,
          address: $("nlAddress").value,
          estimated_value: Number($("nlValue").value || 0),
          tags: $("nlTags").value,
          notes: $("nlNote").value,
        });
        state.bootstrap.leads = res.leads;
        $("newLeadDialog").close();
        showToast("Lead added to CRM.", "success");
        updateChrome();
        renderView();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  }

  document.addEventListener("DOMContentLoaded", async () => {
    tickClock();
    setInterval(tickClock, 15000);
    wireGlobalEvents();
    try {
      await refreshBootstrap();
      const auth = (state.bootstrap && state.bootstrap.auth) || {};
      const prefs = (state.bootstrap && state.bootstrap.ui_prefs) || {};
      let localDone = false;
      try {
        localDone = localStorage.getItem("findix24_tour_done") === "1";
      } catch (_err) { /* ignore */ }
      if ((!auth.auth_required || auth.authenticated) && !prefs.tour_completed && !localDone) {
        setTimeout(() => startTour(0), 450);
      }
    } catch (err) {
      $("viewRoot").innerHTML = `<div class="card"><h3>Failed to initialize Findix24</h3><p>${esc(err.message)}</p></div>`;
    }
  });
})();
