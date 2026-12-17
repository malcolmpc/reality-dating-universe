
const CANONICAL_SHOW_MAP = {
  LOVE_ISLAND: "LOVE_ISLAND_US",
  LOVE_ISLAND_US: "LOVE_ISLAND_US",
  LOVE_ISLAND_USA: "LOVE_ISLAND_US",
  "LOVE ISLAND (US)": "LOVE_ISLAND_US",
  "LOVE ISLAND USA": "LOVE_ISLAND_US",
  LOVE_ISLAND_UK: "LOVE_ISLAND_UK",
  "LOVE ISLAND (UK)": "LOVE_ISLAND_UK",
  LOVE_ISLAND_AU: "LOVE_ISLAND_AU",
  "LOVE ISLAND (AU)": "LOVE_ISLAND_AU",
  "LOVE ISLAND: ALL STARS": "LOVE_ISLAND_ALL_STARS",
  LOVE_IS_BLIND: "LOVE_IS_BLIND_US",
  "LOVE_IS_BLIND:_UK": "LOVE_IS_BLIND_UK",
  "THE_ULTIMATUM:_MARRY_OR_MOVE_ON": "THE_ULTIMATUM",
  THE_CIRCLE: "THE_CIRCLE_US",
  THE_CIRCLE_FRANCE: "THE_CIRCLE_FR",
  "SQUID_GAME:_THE_CHALLENGE": "SQUID_GAME_THE_CHALLENGE",
  "THE_TRUST:_A_GAME_OF_GREED": "THE_TRUST_A_GAME_OF_GREED",
};

const CANONICAL_SHOW_LABELS = {
  LOVE_ISLAND_US: "Love Island USA",
  LOVE_ISLAND_UK: "Love Island UK",
  LOVE_ISLAND_AU: "Love Island Australia",
  LOVE_ISLAND_ALL_STARS: "Love Island: All Stars",
  LOVE_IS_BLIND_US: "Love Is Blind USA",
  LOVE_IS_BLIND_UK: "Love Is Blind UK",
  THE_ULTIMATUM: "The Ultimatum",
  THE_CIRCLE_US: "The Circle USA",
  THE_CIRCLE_FR: "The Circle France",
  TOO_HOT_TO_HANDLE: "Too Hot to Handle",
  PERFECT_MATCH: "Perfect Match",
  TEMPTATION_ISLAND: "Temptation Island",
  THE_MOLE: "The Mole",
  BUILDING_THE_BAND: "Building the Band",
  DATED_AND_RELATED: "Dated and Related",
  MARRIED_AT_FIRST_SIGHT_AUSTRALIA: "Married at First Sight Australia",
  SELLING_TAMPA: "Selling Tampa",
  SEXY_BEASTS: "Sexy Beasts",
  SIESTA_KEY: "Siesta Key",
  SOCIAL_MEDIA_PERSONALITY: "Social Media Personality",
  SQUID_GAME_THE_CHALLENGE: "Squid Game: The Challenge",
  SURVIVING_PARADISE: "Surviving Paradise",
  THE_BACHELOR: "The Bachelor",
  THE_BACHELORETTE: "The Bachelorette",
  THE_TRUST_A_GAME_OF_GREED: "The Trust: A Game of Greed",
  TWENTYSOMETHINGS_AUSTIN: "Twentysomethings: Austin",
  VANDERPUMP_RULES: "Vanderpump Rules",
};

function normalizeUniverseShow(raw) {
  if (!raw) return "";
  const trimmed = String(raw).trim();
  if (CANONICAL_SHOW_MAP[trimmed]) return CANONICAL_SHOW_MAP[trimmed];
  const upper = trimmed.toUpperCase();
  if (CANONICAL_SHOW_MAP[upper]) return CANONICAL_SHOW_MAP[upper];
  const slug = upper.replace(/[^A-Z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return CANONICAL_SHOW_MAP[slug] || slug;
}

function formatUniverseShow(code) {
  if (!code || code === "ALL") return "All Shows";
  const norm = normalizeUniverseShow(code);
  if (CANONICAL_SHOW_LABELS[norm]) return CANONICAL_SHOW_LABELS[norm];
  return norm
    .split("_")
    .filter(Boolean)
    .map((p) => (["US", "UK", "AU", "FR"].includes(p) ? p : p[0] + p.slice(1).toLowerCase()))
    .join(" ");
}

const UNIVERSE_PATHS = {
  cast: "./data/universe/cast.json",
  edges: "./data/universe/crossover_edges.json",
  relationshipEdges: "./data/universe/relationship_edges.json",
  manifest: "./data/universe/manifest.json",
  feed: "./data/universe/feed.json",
};

const FEED_CATEGORIES = [
  { id: "all", label: "All Updates" },
  { id: "cast_reveal", label: "Cast Reveals" },
  { id: "new_season", label: "New Seasons" },
  { id: "relationship_update", label: "Couple Shifts" },
  { id: "episode_drop", label: "Episodes" },
  { id: "crossover_alert", label: "Crossovers" },
];

const state = {
  loaded: false,
  loading: false,
  error: null,
  cast: [],
  edges: [],
  relationshipEdges: [],
  manifest: null,
  feed: null,
  feedCategory: "all",
  directoryMode: "cast", // "cast" | "people" | "shows" | "relationships"
  selectedFranchise: "ALL",
  crossoversOnly: false,
  searchQuery: "",
  selectedPersonId: null,
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function getInitials(name) {
  const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function renderAvatar(person, sizeClass = "") {
  const initials = escapeHtml(getInitials(person?.full_name));
  const alt = escapeHtml(person?.full_name || "Contestant");
  const photoUrl = typeof person?.photo_url === "string" ? person.photo_url.trim() : "";

  if (!photoUrl) {
    return `<div class="universe-avatar universe-avatar-fallback ${sizeClass}" aria-hidden="true">${initials}</div>`;
  }

  const src = escapeHtml(photoUrl);
  return `
    <div class="universe-avatar-wrap ${sizeClass}">
      <img
        src="${src}"
        alt="${alt}"
        class="universe-avatar ${sizeClass}"
        loading="lazy"
        onerror="this.replaceWith(Object.assign(document.createElement('div'), { className: 'universe-avatar universe-avatar-fallback ${sizeClass}', textContent: '${initials}' }))"
      />
    </div>
  `;
}

function formatFranchiseLabel(code) {
  if (!code || code === "ALL") return "All Shows";
  return String(code)
    .split("_")
    .filter(Boolean)
    .map((part) => {
      if (part === "US" || part === "AU" || part === "UK") return part;
      return part.charAt(0) + part.slice(1).toLowerCase();
    })
    .join(" ");
}

function formatAppearanceTitle(app) {
  const showLabel = formatFranchiseLabel(app?.franchise);
  const edition = app?.raw_payload?.edition;
  const editionTag = edition && !showLabel.toUpperCase().includes(String(edition).toUpperCase())
    ? ` (${edition})`
    : "";
  const seasonTag = app?.season != null ? ` — Season ${app.season}` : "";
  return `${showLabel}${editionTag}${seasonTag}`;
}

function getPersonFranchises(person) {
  const seen = new Set();
  if (person?.origin_franchise) {
    const n = normalizeUniverseShow(person.origin_franchise);
    if (n) seen.add(n);
  }
  for (const fr of person?.metrics?.franchises_seen || []) {
    const n = normalizeUniverseShow(fr);
    if (n) seen.add(n);
  }
  for (const app of person?.appearances || []) {
    const n = normalizeUniverseShow(app?.franchise);
    if (n) seen.add(n);
  }
  return Array.from(seen);
}

function collectAvailableFranchises(cast) {
  const priority = [
    "PERFECT_MATCH",
    "TOO_HOT_TO_HANDLE",
    "LOVE_IS_BLIND",
    "LOVE_IS_BLIND_UK",
    "THE_ULTIMATUM",
    "TEMPTATION_ISLAND",
    "LOVE_IS_BLIND_US",
    "LOVE_IS_BLIND_AU",
  ];
  const found = new Set();
  for (const person of cast) {
    for (const fr of getPersonFranchises(person)) {
      found.add(fr);
    }
  }
  const ordered = priority.filter((fr) => found.has(fr));
  const extras = Array.from(found)
    .filter((fr) => !priority.includes(fr))
    .sort((a, b) => formatFranchiseLabel(a).localeCompare(formatFranchiseLabel(b)));
  return ["ALL", ...ordered, ...extras];
}

function getEdgesForPersonId(personId) {
  if (!personId) return [];
  return (state.relationshipEdges || [])
    .filter((e) => e.person_a_id === personId || e.person_b_id === personId)
    .sort((a, b) => (Number(b.mention_count) || 1) - (Number(a.mention_count) || 1));
}

function buildPersonNameLookup(cast) {
  const map = new Map();
  for (const p of cast || []) {
    if (p?.person_id) {
      map.set(p.person_id, p.full_name || p.short_name || p.person_id);
    }
  }
  return map;
}

function resolvePersonId(personRef) {
  if (!personRef) return null;
  if (typeof personRef === "string") {
    const exact = state.cast.find((p) => p.person_id === personRef);
    if (exact) return exact.person_id;
    const byName = state.cast.find(
      (p) => (p.full_name || "").toLowerCase() === personRef.toLowerCase()
    );
    return byName?.person_id || null;
  }
  if (personRef.person_id && state.cast.some((p) => p.person_id === personRef.person_id)) {
    return personRef.person_id;
  }
  if (personRef.name) {
    const match = state.cast.find(
      (p) => (p.full_name || "").toLowerCase() === String(personRef.name).toLowerCase()
    );
    return match?.person_id || null;
  }
  return null;
}

export function selectUniversePerson(personRef) {
  const personId = resolvePersonId(personRef);
  if (!personId) return false;

  state.selectedPersonId = personId;
  if (state.directoryMode === "shows") {
    state.directoryMode = "cast";
  }

  const currentlyVisible = getFilteredCast().some((p) => p.person_id === personId);
  if (!currentlyVisible) {
    state.selectedFranchise = "ALL";
    state.crossoversOnly = false;
    state.searchQuery = "";
    const searchInput = document.getElementById("universe-search");
    const crossoverToggle = document.getElementById("universe-crossovers-only");
    if (searchInput) searchInput.value = "";
    if (crossoverToggle) crossoverToggle.checked = false;
  }

  renderAll();

  const card = document.querySelector(`#universe-cast-list [data-person-id="${CSS.escape(personId)}"]`);
  if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  return true;
}

function getFilteredCast() {
  const q = state.searchQuery.trim().toLowerCase();
  return state.cast.filter((person) => {
    const isCrossover = Boolean(person?.metrics?.is_crossover);
    if (state.crossoversOnly && !isCrossover) return false;

    if (state.selectedFranchise !== "ALL") {
      const franchises = getPersonFranchises(person);
      if (!franchises.includes(state.selectedFranchise)) return false;
    }

    if (q) {
      const relMatches = getEdgesForPersonId(person.person_id).map(
        (e) =>
          `${e.person_a_id} ${e.person_b_id} ${e.person_a_raw || ""} ${e.person_b_raw || ""} ${e.relationship_type || ""} ${e.outcome_status || ""}`
      );
      const haystack = [
        person.full_name,
        person.short_name,
        person.person_id,
        person.origin_franchise,
        ...(person.appearances || []).map(
          (a) => `${a.franchise} ${a.raw_payload?.edition || ""} S${a.season} ${a.outcome_status || ""} ${a.role_or_wave || ""}`
        ),
        ...relMatches,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(q)) return false;
    }

    return true;
  });
}

function buildShowsSummary(cast) {
  const map = new Map();
  for (const person of cast || []) {
    const apps = Array.isArray(person.appearances) ? person.appearances : [];
    const perPersonShows = new Set();

    for (const app of apps) {
      const code = app?.franchise || person.origin_franchise || "UNKNOWN";
      const entry = map.get(code) || {
        code,
        label: formatFranchiseLabel(code),
        peopleIds: new Set(),
        appearanceCount: 0,
        seasons: new Set(),
      };
      if (person.person_id) entry.peopleIds.add(person.person_id);
      entry.appearanceCount += 1;
      if (app?.season != null) entry.seasons.add(Number(app.season));
      perPersonShows.add(code);
      map.set(code, entry);
    }

    if (!apps.length && person.origin_franchise) {
      const code = person.origin_franchise;
      const entry = map.get(code) || {
        code,
        label: formatFranchiseLabel(code),
        peopleIds: new Set(),
        appearanceCount: 0,
        seasons: new Set(),
      };
      if (person.person_id) entry.peopleIds.add(person.person_id);
      perPersonShows.add(code);
      map.set(code, entry);
    }
  }

  return Array.from(map.values())
    .map((item) => ({
      code: item.code,
      label: item.label,
      peopleCount: item.peopleIds.size,
      appearanceCount: item.appearanceCount,
      seasonCount: item.seasons.size,
    }))
    .sort((a, b) => b.peopleCount - a.peopleCount || a.label.localeCompare(b.label));
}

function renderSummaryBar(container) {
  const counts = state.manifest?.row_counts || {};
  const totalPeople = counts.people ?? state.cast.length;
  const totalAppearances =
    counts.appearances ?? state.cast.reduce((sum, p) => sum + (p.appearances?.length || 0), 0);
  const totalCrossovers =
    counts.crossover_people ?? state.cast.filter((p) => p?.metrics?.is_crossover).length;
  const totalLinks = counts.crossover_links ?? state.edges.length;
  const totalRelationships = state.relationshipEdges.length;

  container.innerHTML = `
    <div class="universe-stat"><strong>${totalPeople}</strong><span>Cast Members</span></div>
    <div class="universe-stat"><strong>${totalAppearances}</strong><span>Appearances</span></div>
    <div class="universe-stat"><strong>${totalCrossovers}</strong><span>Crossovers</span></div>
    <div class="universe-stat"><strong>${totalRelationships}</strong><span>Relationships</span></div>
  `;
}

function renderDirectorySwitcher() {
  const buttons = document.querySelectorAll("[data-directory-mode]");
  if (!buttons.length) return;

  buttons.forEach((btn) => {
    const mode = btn.getAttribute("data-directory-mode");
    btn.classList.toggle("is-active", state.directoryMode === mode);
  });
}

function renderFeedSection() {
  const filtersEl = document.getElementById("universe-feed-filters");
  const listEl = document.getElementById("universe-feed-list");
  const metaEl = document.getElementById("universe-feed-meta");
  if (!listEl) return;

  const items = Array.isArray(state.feed?.items) ? state.feed.items : [];

  if (metaEl) {
    if (state.feed?.generated_at_utc) {
      const dt = new Date(state.feed.generated_at_utc);
      const formatted = Number.isNaN(dt.getTime()) ? state.feed.generated_at_utc : dt.toLocaleString();
      metaEl.textContent = `${items.length} tracked updates · Last updated ${formatted}`;
    } else {
      metaEl.textContent = "Run fetch_universe_feed.py to populate live reality dating updates.";
    }
  }

  if (filtersEl) {
    filtersEl.innerHTML = FEED_CATEGORIES.map((cat) => {
      const active = state.feedCategory === cat.id ? "is-active" : "";
      return `<button type="button" class="universe-chip ${active}" data-feed-cat="${escapeHtml(cat.id)}">${escapeHtml(cat.label)}</button>`;
    }).join("");

    filtersEl.querySelectorAll("[data-feed-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.feedCategory = btn.getAttribute("data-feed-cat") || "all";
        renderFeedSection();
      });
    });
  }

  const filteredItems =
    state.feedCategory === "all"
      ? items
      : items.filter((item) => item.category === state.feedCategory);

  if (!filteredItems.length) {
    listEl.innerHTML = `<p class="universe-muted">No feed items for this category yet.</p>`;
    return;
  }

  listEl.innerHTML = filteredItems
    .slice(0, 8)
    .map((item) => {
      const showBadge = escapeHtml(item.franchise_label || formatFranchiseLabel(item.franchise) || "Universe");
      const catBadge = escapeHtml((item.category || "update").replaceAll("_", " "));
      const queuedHtml =
        item.ingestion_status === "needs_scrape"
          ? `<span class="universe-badge universe-badge-queued">Needs Scrape</span>`
          : "";
      const headlineHtml = item.source_url
        ? `<a href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.headline || "Untitled")}</a>`
        : escapeHtml(item.headline || "Untitled");

      const peopleHtml = Array.isArray(item.people) && item.people.length
        ? `<div class="universe-feed-people">${item.people
            .slice(0, 4)
            .map(
              (p) =>
                `<button type="button" class="universe-person-chip" data-person-jump="${escapeHtml(p.person_id || "")}" data-person-name="${escapeHtml(p.name || "")}">${escapeHtml(p.name || p.person_id)}</button>`
            )
            .join("")}</div>`
        : "";

      return `
        <article class="universe-feed-card">
          <div class="universe-feed-meta-row">
            <span class="universe-badge">${showBadge}</span>
            <span class="universe-feed-cat">${catBadge}</span>
            ${queuedHtml}
          </div>
          <h4 class="universe-feed-title">${headlineHtml}</h4>
          ${item.summary ? `<p class="universe-feed-summary">${escapeHtml(item.summary)}</p>` : ""}
          <div class="universe-feed-footer">
            <span class="universe-feed-source">${escapeHtml(item.source_label || "")}</span>
            ${peopleHtml}
          </div>
        </article>
      `;
    })
    .join("");

  listEl.querySelectorAll("[data-person-jump]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pid = btn.getAttribute("data-person-jump");
      const pname = btn.getAttribute("data-person-name");
      selectUniversePerson(pid || pname);
    });
  });
}

function renderFilters(filterContainer, franchises) {
  if (!filterContainer) return;
  const byLabel = new Map();
  for (const fr of franchises || []) {
    const norm = normalizeUniverseShow(fr);
    if (!norm || norm === "ALL") continue;
    const label = formatUniverseShow(norm);
    if (!byLabel.has(label)) {
      byLabel.set(label, norm);
    }
  }
  const uniqueShows = Array.from(byLabel.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  const buttons = [
    `<button type="button" class="universe-chip ${state.selectedFranchise === "ALL" ? "is-active" : ""}" data-franchise="ALL">All Shows</button>`,
    ...uniqueShows.map(
      ([label, code]) =>
        `<button type="button" class="universe-chip ${state.selectedFranchise === code ? "is-active" : ""}" data-franchise="${code}">${label}</button>`
    ),
  ];
  filterContainer.innerHTML = buttons.join("");
}

function renderCastList(listContainer, filtered) {
  if (!filtered.length) {
    listContainer.innerHTML = `<p class="universe-empty">No contestants match the active show or search filter.</p>`;
    return;
  }

  listContainer.innerHTML = filtered
    .map((person) => {
      const selected = person.person_id === state.selectedPersonId ? "is-selected" : "";
      const isCrossover = Boolean(person?.metrics?.is_crossover);
      const ageLabel = person.latest_age != null ? `Age ${person.latest_age}` : "Age N/A";
      const originLabel = person.origin_franchise ? formatFranchiseLabel(person.origin_franchise) : "Origin N/A";
      const avatarHtml = renderAvatar(person);

      return `
        <article class="universe-card ${selected}" data-person-id="${escapeHtml(person.person_id)}" tabindex="0" role="button">
          <div class="universe-card-top">
            <div class="universe-card-identity">
              ${avatarHtml}
              <div>
                <h3 class="universe-card-name">${escapeHtml(person.full_name)}</h3>
                <p class="universe-card-meta">${escapeHtml(ageLabel)} · ${escapeHtml(originLabel)}</p>
              </div>
            </div>
            ${isCrossover ? `<span class="universe-badge">Crossover</span>` : ""}
          </div>
        </article>
      `;
    })
    .join("");

  listContainer.querySelectorAll("[data-person-id]").forEach((card) => {
    const pid = card.getAttribute("data-person-id");
    const openProfile = () => {
      state.selectedPersonId = pid;
      renderProfilePanel();
      listContainer.querySelectorAll("[data-person-id]").forEach((el) => {
        el.classList.toggle("is-selected", el.getAttribute("data-person-id") === pid);
      });
    };
    card.addEventListener("click", openProfile);
    card.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        openProfile();
      }
    });
  });
}

function renderDirectoryView() {
  const dirEl = document.getElementById("universe-directory-view");
  const layoutEl = document.querySelector("#universe-view .universe-layout");
  if (!dirEl) return;

  if (state.directoryMode === "shows") {
    dirEl.classList.remove("hidden");
    if (layoutEl) layoutEl.classList.add("hidden");

    const shows = buildShowsSummary(state.cast);
    dirEl.innerHTML = `
      <div class="universe-directory-header">
        <div>
          <h3>All Shows (${shows.length})</h3>
          <p class="universe-subtitle">Select any show to filter the cast directory to that franchise.</p>
        </div>
      </div>
      <div class="universe-directory-grid">
        ${shows
          .map(
            (show) => `
          <article class="universe-card" data-open-show="${escapeHtml(show.code)}" tabindex="0" role="button">
            <div class="universe-card-top">
              <div>
                <h4 class="universe-card-name">${escapeHtml(show.label)}</h4>
                <p class="universe-card-meta">${escapeHtml(show.peopleCount)} cast · ${escapeHtml(show.appearanceCount)} appearances${show.seasonCount ? ` · ${escapeHtml(show.seasonCount)} seasons` : ""}</p>
              </div>
              <span class="universe-badge">View Cast</span>
            </div>
          </article>
        `
          )
          .join("")}
      </div>
    `;

    dirEl.querySelectorAll("[data-open-show]").forEach((card) => {
      const openShow = () => {
        state.selectedFranchise = card.getAttribute("data-open-show") || "ALL";
        state.directoryMode = "cast";
        renderAll();
      };
      card.addEventListener("click", openShow);
      card.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          openShow();
        }
      });
    });
    return;
  }

  if (state.directoryMode === "relationships") {
    dirEl.classList.remove("hidden");
    if (layoutEl) layoutEl.classList.add("hidden");

    const nameLookup = buildPersonNameLookup(state.cast);
    const q = state.searchQuery.trim().toLowerCase();
    const edges = (state.relationshipEdges || []).filter((rel) => {
      if (!q) return true;
      const aName = nameLookup.get(rel.person_a_id) || rel.person_a_raw || rel.person_a_id || "";
      const bName = nameLookup.get(rel.person_b_id) || rel.person_b_raw || rel.person_b_id || "";
      const hay = `${aName} ${bName} ${rel.franchise || ""} ${rel.season || ""} ${rel.relationship_type || ""} ${rel.outcome_status || ""}`.toLowerCase();
      return hay.includes(q);
    });

    dirEl.innerHTML = `
      <div class="universe-directory-header">
        <div>
          <h3>All Relationships (${edges.length})</h3>
          <p class="universe-subtitle">Click either cast member to open their profile and timeline.</p>
        </div>
      </div>
      <div class="universe-relationship-list">
        ${
          edges.length
            ? edges
                .slice(0, 120)
                .map((rel) => {
                  const aName = nameLookup.get(rel.person_a_id) || rel.person_a_raw || rel.person_a_id || "Unknown";
                  const bName = nameLookup.get(rel.person_b_id) || rel.person_b_raw || rel.person_b_id || "Unknown";
                  const showStr = `${formatFranchiseLabel(rel.franchise)}${rel.season ? ` S${rel.season}` : ""}`;
                  const metaParts = [showStr, rel.relationship_type, rel.outcome_status].filter(Boolean).join(" · ");

                  return `
                    <article class="universe-relationship-row">
                      <div class="universe-relationship-pair">
                        <button type="button" class="universe-person-chip" data-rel-person="${escapeHtml(rel.person_a_id || aName)}">${escapeHtml(aName)}</button>
                        <span class="universe-muted">&harr;</span>
                        <button type="button" class="universe-person-chip" data-rel-person="${escapeHtml(rel.person_b_id || bName)}">${escapeHtml(bName)}</button>
                      </div>
                      <div class="universe-card-meta">${escapeHtml(metaParts)}</div>
                    </article>
                  `;
                })
                .join("")
            : `<p class="universe-muted">No relationship edges found.</p>`
        }
      </div>
    `;

    dirEl.querySelectorAll("[data-rel-person]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ref = btn.getAttribute("data-rel-person");
        state.directoryMode = "cast";
        selectUniversePerson(ref);
      });
    });
    return;
  }

  dirEl.classList.add("hidden");
  if (layoutEl) layoutEl.classList.remove("hidden");
}

function renderProfilePanel() {
  const panel = document.getElementById("universe-profile-panel");
  if (!panel) return;

  const person = state.cast.find((p) => p.person_id === state.selectedPersonId);
  if (!person) {
    panel.innerHTML = `
      <div class="universe-profile-empty">
        <h3>Contestant Profile</h3>
        <p>Click any contestant card to inspect their full show history, statuses, crossover links, and relationships.</p>
      </div>
    `;
    return;
  }

  const nameLookup = buildPersonNameLookup(state.cast);
  const appearances = [...(person.appearances || [])].sort(
    (a, b) => (Number(a.season) || 0) - (Number(b.season) || 0)
  );
  const personEdges = (person.crossover_links && person.crossover_links.length)
    ? person.crossover_links
    : state.edges.filter((e) => e.person_id === person.person_id);
  const personRels = getEdgesForPersonId(person.person_id);

  const appearancesHtml = appearances.length
    ? appearances
        .map((app) => {
          const extras = Object.entries(app.raw_payload || {})
            .filter(([k]) => !["season", "full_name", "short_name", "age", "status", "result", "origin_show", "origin_season"].includes(k))
            .map(([k, v]) => `<li><strong>${escapeHtml(k)}:</strong> ${escapeHtml(v)}</li>`)
            .join("");

          return `
            <li class="universe-appearance-item">
              <div class="universe-app-header">
                <strong>${escapeHtml(formatAppearanceTitle(app))}</strong>
                <span>${escapeHtml(app.outcome_status || "Status N/A")}</span>
              </div>
              <div class="universe-app-sub">
                ${app.role_or_wave ? `<span>Role / Wave: ${escapeHtml(app.role_or_wave)}</span>` : ""}
                <span>Source: ${escapeHtml(app.source_name || "unknown")}</span>
              </div>
              ${extras ? `<ul class="universe-app-extras">${extras}</ul>` : ""}
            </li>
          `;
        })
        .join("")
    : `<p class="universe-muted">No appearances found.</p>`;

  const linksHtml = personEdges.length
    ? `<ul class="universe-link-list">${personEdges
        .map((edge) => {
          const fromStr = `${escapeHtml(formatFranchiseLabel(edge.from_franchise))}${edge.from_season ? ` S${escapeHtml(edge.from_season)}` : ""}`;
          const toStr = `${escapeHtml(formatFranchiseLabel(edge.to_franchise))} S${escapeHtml(edge.to_season)}`;
          return `<li>${fromStr} &rarr; ${toStr} <em>(${escapeHtml(edge.link_type)})</em></li>`;
        })
        .join("")}</ul>`
    : `<p class="universe-muted">No recorded crossover links.</p>`;

  const relationshipsHtml = personRels.length
    ? `<ul class="universe-link-list">${personRels
        .map((rel) => {
          const isA = rel.person_a_id === person.person_id;
          const otherId = isA ? rel.person_b_id : rel.person_a_id;
          const otherRaw = isA ? rel.person_b_raw : rel.person_a_raw;
          const partnerName = nameLookup.get(otherId) || otherRaw || otherId;
          const showLabel = `${formatFranchiseLabel(rel.franchise)}${rel.season ? ` S${rel.season}` : ""}`;
          const mentions = Number(rel.mention_count) || 1;
          const metaParts = [showLabel, rel.relationship_type, `${mentions}x`].filter(Boolean).join(" · ");
          const statusLine = rel.outcome_status
            ? `<div class="universe-app-sub"><span>${escapeHtml(rel.outcome_status)}</span></div>`
            : "";

          return `
            <li class="universe-appearance-item">
              <div class="universe-app-header">
                <strong>${escapeHtml(partnerName)}</strong>
                <span>${escapeHtml(metaParts)}</span>
              </div>
              ${statusLine}
            </li>
          `;
        })
        .join("")}</ul>`
    : `<p class="universe-muted">No recorded relationship edges.</p>`;

  panel.innerHTML = `
    <div class="universe-profile-header">
      <div class="universe-profile-identity">
        ${renderAvatar(person, "universe-avatar-lg")}
        <div>
          <span class="universe-kicker">${escapeHtml(person.person_id)}</span>
          <h3>${escapeHtml(person.full_name)}${person.short_name ? ` (${escapeHtml(person.short_name)})` : ""}</h3>
        </div>
      </div>
      <button type="button" id="universe-close-profile" class="universe-close-btn" aria-label="Close profile">&times;</button>
    </div>

    <dl class="universe-profile-facts">
      <div><dt>Latest Age</dt><dd>${person.latest_age != null ? escapeHtml(person.latest_age) : "N/A"}</dd></div>
      <div><dt>Origin Franchise</dt><dd>${person.origin_franchise ? escapeHtml(formatFranchiseLabel(person.origin_franchise)) : "N/A"}</dd></div>
      <div><dt>Appearances</dt><dd>${escapeHtml(person?.metrics?.appearance_count ?? appearances.length)}</dd></div>
      <div><dt>Relationships</dt><dd>${escapeHtml(personRels.length)}</dd></div>
    </dl>

    <div class="universe-profile-section">
      <h4>Relationships &amp; Pairings (${personRels.length})</h4>
      ${relationshipsHtml}
    </div>

    <div class="universe-profile-section">
      <h4>Crossover Links (${personEdges.length})</h4>
      ${linksHtml}
    </div>

    <div class="universe-profile-section">
      <h4>Show Appearances (${appearances.length})</h4>
      <ul class="universe-appearance-list">${appearancesHtml}</ul>
    </div>
  `;

  document.getElementById("universe-close-profile")?.addEventListener("click", () => {
    state.selectedPersonId = null;
    renderProfilePanel();
    document.querySelectorAll("#universe-cast-list [data-person-id]").forEach((el) => {
      el.classList.remove("is-selected");
    });
  });
}

function renderAll() {
  const summaryEl = document.getElementById("universe-summary");
  const filtersEl = document.getElementById("universe-franchise-filters");
  const listEl = document.getElementById("universe-cast-list");
  if (!summaryEl || !filtersEl || !listEl) return;

  if (state.error) {
    listEl.innerHTML = `<p class="universe-error">Could not load Reality Universe data: ${escapeHtml(state.error)}</p>`;
    return;
  }

  renderSummaryBar(summaryEl);
  renderDirectorySwitcher();
  renderFeedSection();
  renderFilters(filtersEl, collectAvailableFranchises(state.cast));
  renderDirectoryView();
  if (state.directoryMode === "cast" || state.directoryMode === "people") {
    renderCastList(listEl, getFilteredCast());
    renderProfilePanel();
  }
}

export async function initUniverseView() {
  const searchInput = document.getElementById("universe-search");
  const crossoverToggle = document.getElementById("universe-crossovers-only");

  if (searchInput && !searchInput.dataset.bound) {
    searchInput.dataset.bound = "1";
    searchInput.addEventListener("input", (e) => {
      state.searchQuery = e.target.value || "";
      renderAll();
    });
  }

  if (crossoverToggle && !crossoverToggle.dataset.bound) {
    crossoverToggle.dataset.bound = "1";
    crossoverToggle.addEventListener("change", (e) => {
      state.crossoversOnly = Boolean(e.target.checked);
      renderAll();
    });
  }

  document.querySelectorAll("[data-directory-mode]").forEach((btn) => {
    if (btn.dataset.bound) return;
    btn.dataset.bound = "1";
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-directory-mode") || "cast";
      state.directoryMode = mode;

      if (mode === "people") {
        state.selectedFranchise = "ALL";
        state.crossoversOnly = false;
        state.searchQuery = "";
        if (searchInput) searchInput.value = "";
        if (crossoverToggle) crossoverToggle.checked = false;
      }

      renderAll();
    });
  });

  if (state.loaded) {
    renderAll();
    return;
  }
  if (state.loading) return;

  state.loading = true;
  const listEl = document.getElementById("universe-cast-list");
  if (listEl) listEl.innerHTML = `<p class="universe-muted">Loading Reality Universe cast...</p>`;

  try {
    const [castRes, edgesRes, relEdgesRes, manifestRes, feedRes] = await Promise.all([
      fetch(UNIVERSE_PATHS.cast),
      fetch(UNIVERSE_PATHS.edges),
      fetch(UNIVERSE_PATHS.relationshipEdges),
      fetch(UNIVERSE_PATHS.manifest),
      fetch(UNIVERSE_PATHS.feed, { cache: "no-store" }),
    ]);
    if (!castRes.ok) throw new Error(`HTTP ${castRes.status} loading cast.json`);
    state.cast = await castRes.json();
    state.edges = edgesRes.ok ? await edgesRes.json() : [];
    const relJson = relEdgesRes.ok ? await relEdgesRes.json() : [];
    state.relationshipEdges = Array.isArray(relJson) ? relJson : (relJson?.edges || []);
    state.manifest = manifestRes.ok ? await manifestRes.json() : null;
    state.feed = feedRes.ok ? await feedRes.json() : null;
    state.loaded = true;
    state.error = null;
  } catch (err) {
    state.error = err instanceof Error ? err.message : String(err);
  } finally {
    state.loading = false;
    renderAll();
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const section = document.getElementById("universe-view");
  if (section && !section.classList.contains("hidden")) {
    initUniverseView();
  }
});