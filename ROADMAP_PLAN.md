# Love Island Tracker Plan

Updated: 2026-12-08 16:18 UTC

## 1. Data Diagram
Map Fandom/Wiki, TVMaze, Cat 3 community CSVs, and Cat 4 social/transcript signals into SQLite, data/love_island/, and site/data/{us,au}/ plus site/assets/islanders/.

## 2. Automation
Standardize CLI flags, normalize YYYY-MM-DD dates idempotently, run sanity checks + PROJECT_STATE.md updates, and schedule sweeps (including AU S8 Ep 30 after 2026-12-16).

## 3. Remaining Data
Merge TVMaze into episodes.json (US S8 36/36, AU S8 29/30 with Ep 30 on 2026-12-16 pending), then ingest Cat 3 and Cat 4.

## 4. Website Refinement
Render cached cast photos (34/34 US, 22/22 AU), TVMaze episode details, and storylines in site/.
