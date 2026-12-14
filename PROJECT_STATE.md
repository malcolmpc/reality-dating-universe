# Love Island (US & AU) Tracker — Project State

* **Last generated:** 2026-12-10 05:11 UTC
* **Workspace:** `~/small-company/apps/love-island` (Python `.venv`)
* **Scope:** Multi-franchise *Love Island* (US & AU, currently Season 8) web data tracker combining SQLite core data and static JSON exports under `site/data/`.

---

## 1. Current Execution State (Ground Truth)

| Franchise / Season | Wiki Episodes | TVMaze Episodes | Normalized Date Matches | Unmatched Dates | Cast Photos Cached |
| :--- | :---: | :---: | :---: | :--- | :---: |
| **US Season 8** | 36 | 36 | 36/36 | Wiki-only: none / TVMaze-only: none | 34/34 |
| **AU Season 8** | 30 | 29 | 29/30 | Wiki-only: ['2026-12-16'] / TVMaze-only: none | 22/22 |

### Key State Notes
* **Date formats differ between sources:** Wiki episode JSONs store human-readable dates (e.g., `"26 October 2026"`), while TVMaze uses ISO `YYYY-MM-DD` (`"2026-10-26"`). Always normalize both sides to `YYYY-MM-DD` before comparing or joining.
* **Cast photo matching fixes applied:** `fetch_islander_photos.py` extracts formal given name, quoted nickname, `short_name`, and last name to match season gallery files, and falls back to MediaWiki `pageimages` + `opensearch` (resolving cases like `Ryan Ten Hulscher` -> `Ryan Hulscher`). Local images live under `site/assets/islanders/{us,au}/`.
* **Pending export/merge step:** `export_web_data.py` has not yet been re-run to merge normalized TVMaze episode metadata (`airdate_iso`, `tvmaze` object) or photo paths into `site/data/*/episodes.json` and `site/data/*/islanders.json`.

---

## 2. Pipeline Architecture & Key Files

* **TVMaze Fetcher:** Fetches episode lists, synopses, runtimes, `airstamp` values, and images into `data/love_island/tvmaze_{us,au}_s8_episodes.json`.
* **Cast Photo Fetcher (`fetch_islander_photos.py`):** Pulls Fandom season gallery files and individual page images, writes `data/love_island/fandom_{us,au}_s8_photos.json`, and downloads local images with `--download`.
* **Web Exporter (`export_web_data.py`):** Exports SQLite + extended Fandom/wiki data to static JSON files in `site/data/{us,au}/`.
* **Progress Tracker (`data/love_island/data_pipeline_tracker.json`):** JSON record of the 4 data categories and their artifacts.

---

## 3. Four Data Categories Roadmap

1. **Extended Wiki Data (Done for S8):** Storylines, final couples, and Fandom cast photos (`fandom_storylines.json`, `fandom_final_couples.json`, `storylines.json`, `fandom_*_s8_photos.json`).
2. **TV Metadata & Episode APIs (Fetched; Merge Pending):** TVMaze episode metadata (`tvmaze_*_s8_episodes.json`); next step is normalizing dates and merging into `episodes.json` exports.
3. **Community Datasets (Not Started):** Historical multi-season CSVs/tables (cast demographics, couple histories, public votes) normalized to `short_name` and `season` keys.
4. **Social & Transcript Signals (Not Started):** Episode discussion threads, sentiment/topic shifts, mention counts, or transcripts anchored to `airdate_iso` + 24–48h windows in isolated JSON files.

---

<!-- FILE_MAP_START -->
## 4. Complete Repository File Map

* **Scanned:** 2026-12-13 03:07 UTC
* **Tracked entries:** 376 files across 16 directories (excluding `.venv` and `.git`)

| Path | Role | Size (bytes) |
| :--- | :--- | ---: |
| `PROJECT_STATE.md` | Documentation | 3057 |
| `ROADMAP_PLAN.md` | Documentation | 702 |
| `audit_script_shows.py` | Python Script | 1561 |
| `build_au_s8_db.py` | Python Script | 7395 |
| `build_love_island_relationships.py` | Python Script | 19007 |
| `build_s8_db.py` | Python Script | 9601 |
| `build_ultimatum_relationships.py` | Python Script | 16737 |
| `build_universe_relationships.py` | Python Script | 21471 |
| `build_universe_silver.py` | Python Script | 13720 |
| `data` | Directory | — |
| `data/love_island` | Directory | — |
| `data/love_island/au_s8_wiki_tables.json` | Staging / Raw Data | 18970 |
| `data/love_island/data_pipeline_tracker.json` | Staging / Raw Data | 1869 |
| `data/love_island/fandom_au_s8_photos.json` | Staging / Raw Data | 6183 |
| `data/love_island/fandom_us_s8_photos.json` | Staging / Raw Data | 9429 |
| `data/love_island/fandom_us_s8_tables.json` | Staging / Raw Data | 21646 |
| `data/love_island/file_map.json` | Staging / Raw Data | 47847 |
| `data/love_island/lineage_schema_detail.json` | Staging / Raw Data | 4252 |
| `data/love_island/lineage_transform_audit.json` | Staging / Raw Data | 13243 |
| `data/love_island/love_island.sqlite` | Staging / Raw Data | 1822720 |
| `data/love_island/love_island_episodes.json` | Staging / Raw Data | 577667 |
| `data/love_island/love_island_usa_episodes.json` | Staging / Raw Data | 280495 |
| `data/love_island/roadmap_plan.json` | Staging / Raw Data | 253 |
| `data/love_island/s8_episode_report.csv` | Staging / Raw Data | 1590 |
| `data/love_island/schema_inventory.json` | Staging / Raw Data | 5917 |
| `data/love_island/script_io_audit.json` | Staging / Raw Data | 6854 |
| `data/love_island/tvmaze_au_s8_episodes.json` | Staging / Raw Data | 12497 |
| `data/love_island/tvmaze_us_s8_episodes.json` | Staging / Raw Data | 23647 |
| `data/love_island/us_s8_tables_preview.md` | Staging / Raw Data | 17886 |
| `data/love_island/us_s8_wiki_tables.json` | Staging / Raw Data | 41408 |
| `data/universe` | Directory | — |
| `data/universe/bronze_lib_uk_cast.json` | Staging / Raw Data | 20007 |
| `data/universe/bronze_lib_us_cast.json` | Staging / Raw Data | 6976 |
| `data/universe/bronze_perfect_match_cast.json` | Staging / Raw Data | 14965 |
| `data/universe/bronze_thth_s1_cast.json` | Staging / Raw Data | 3266 |
| `data/universe/bronze_ultimatum_cast.json` | Staging / Raw Data | 10574 |
| `data/universe/bronze_ultimatum_queer_love_cast.json` | Staging / Raw Data | 5480 |
| `data/universe/bronze_ultimatum_tables.json` | Staging / Raw Data | 16248 |
| `data/universe/bronze_universe_pairings.json` | Staging / Raw Data | 211 |
| `data/universe/bronze_universe_tables.json` | Staging / Raw Data | 108102 |
| `data/universe/silver_love_island_edges.json` | Staging / Raw Data | 34125 |
| `data/universe/silver_relationship_edges.json` | Staging / Raw Data | 391930 |
| `data/universe/silver_ultimatum_edges.json` | Staging / Raw Data | 66048 |
| `data/universe/universe_photos.json` | Staging / Raw Data | 124029 |
| `episode_report.py` | Python Script | 5300 |
| `episodes_grabber.py` | Python Script | 1324 |
| `export_relationship_edges.py` | Python Script | 3859 |
| `export_universe_data.py` | Python Script | 12842 |
| `export_web_data.py` | Python Script | 24911 |
| `fetch_islander_photos.py` | Python Script | 7975 |
| `fetch_tvmaze_episodes.py` | Python Script | 4029 |
| `fetch_universe_pairings.py` | Python Script | 9103 |
| `fetch_universe_photos.py` | Python Script | 14008 |
| `generate_project_state.py` | Python Script | 5661 |
| `ingest_ultimatum_contestants_silver.py` | Python Script | 3911 |
| `preview_tables.py` | Python Script | 1260 |
| `pyproject.toml` | Config / Other | 66 |
| `run_pipeline.py` | Python Script | 2615 |
| `scrape_au_s8.py` | Python Script | 1346 |
| `scrape_lib_ultimatum_bronze.py` | Python Script | 10817 |
| `scrape_wiki_tables.py` | Python Script | 3599 |
| `scripts` | Directory | — |
| `scripts/scrape_ultimatum_bronze.py` | Python Script | 9452 |
| `seed_universe_bronze.py` | Python Script | 20360 |
| `site` | Directory | — |
| `site/app.js` | Frontend / Site File | 173 |
| `site/assets` | Directory | — |
| `site/assets/islanders` | Directory | — |
| `site/assets/islanders/au` | Directory | — |
| `site/assets/islanders/au/s8_adz.jpg` | Cached Media Asset | 282482 |
| `site/assets/islanders/au/s8_alyssa.jpg` | Cached Media Asset | 263082 |
| `site/assets/islanders/au/s8_amanda.jpg` | Cached Media Asset | 292378 |
| `site/assets/islanders/au/s8_ava.jpg` | Cached Media Asset | 260518 |
| `site/assets/islanders/au/s8_heidi.jpg` | Cached Media Asset | 278468 |
| `site/assets/islanders/au/s8_jack.jpg` | Cached Media Asset | 258758 |
| `site/assets/islanders/au/s8_jai.jpg` | Cached Media Asset | 245272 |
| `site/assets/islanders/au/s8_jared.jpg` | Cached Media Asset | 289050 |
| `site/assets/islanders/au/s8_jarrar.jpg` | Cached Media Asset | 247528 |
| `site/assets/islanders/au/s8_jordan.jpg` | Cached Media Asset | 256414 |
| `site/assets/islanders/au/s8_keanu.jpg` | Cached Media Asset | 262430 |
| `site/assets/islanders/au/s8_kylie.jpg` | Cached Media Asset | 266368 |
| `site/assets/islanders/au/s8_lachie.jpg` | Cached Media Asset | 244712 |
| `site/assets/islanders/au/s8_layla.jpg` | Cached Media Asset | 237030 |
| `site/assets/islanders/au/s8_mackaela.jpg` | Cached Media Asset | 273184 |
| `site/assets/islanders/au/s8_nat.jpg` | Cached Media Asset | 215506 |
| `site/assets/islanders/au/s8_oli.jpg` | Cached Media Asset | 312776 |
| `site/assets/islanders/au/s8_phoebe.jpg` | Cached Media Asset | 248512 |
| `site/assets/islanders/au/s8_reiss.jpg` | Cached Media Asset | 289708 |
| `site/assets/islanders/au/s8_sammi.jpg` | Cached Media Asset | 247066 |
| `site/assets/islanders/au/s8_shawnee.jpg` | Cached Media Asset | 223360 |
| `site/assets/islanders/au/s8_zel.jpg` | Cached Media Asset | 317458 |
| `site/assets/islanders/us` | Directory | — |
| `site/assets/islanders/us/s8_alannah.jpg` | Cached Media Asset | 281614 |
| `site/assets/islanders/us/s8_amora.jpg` | Cached Media Asset | 335298 |
| `site/assets/islanders/us/s8_aniya.jpg` | Cached Media Asset | 147330 |
| `site/assets/islanders/us/s8_beatriz.jpg` | Cached Media Asset | 237050 |
| `site/assets/islanders/us/s8_bryce.jpg` | Cached Media Asset | 302200 |
| `site/assets/islanders/us/s8_caleb.jpg` | Cached Media Asset | 296768 |
| `site/assets/islanders/us/s8_carl.jpg` | Cached Media Asset | 183978 |
| `site/assets/islanders/us/s8_chandlar.jpg` | Cached Media Asset | 322416 |
| `site/assets/islanders/us/s8_chay.jpg` | Cached Media Asset | 308418 |
| `site/assets/islanders/us/s8_corbin.jpg` | Cached Media Asset | 466238 |
| `site/assets/islanders/us/s8_corey.jpg` | Cached Media Asset | 267520 |
| `site/assets/islanders/us/s8_dylan.jpg` | Cached Media Asset | 203240 |
| `site/assets/islanders/us/s8_gabriel.jpg` | Cached Media Asset | 265126 |
| `site/assets/islanders/us/s8_gal.jpg` | Cached Media Asset | 188310 |
| `site/assets/islanders/us/s8_jaiden.jpg` | Cached Media Asset | 225820 |
| `site/assets/islanders/us/s8_jen.jpg` | Cached Media Asset | 286672 |
| `site/assets/islanders/us/s8_kayda.jpg` | Cached Media Asset | 85394 |
| `site/assets/islanders/us/s8_kc.jpg` | Cached Media Asset | 252428 |
| `site/assets/islanders/us/s8_kenzie.jpg` | Cached Media Asset | 372970 |
| `site/assets/islanders/us/s8_keyon.jpg` | Cached Media Asset | 299626 |
| `site/assets/islanders/us/s8_kyle.jpg` | Cached Media Asset | 229808 |
| `site/assets/islanders/us/s8_melanie.jpg` | Cached Media Asset | 163668 |
| `site/assets/islanders/us/s8_parmida.jpg` | Cached Media Asset | 176808 |
| `site/assets/islanders/us/s8_ronnie.jpg` | Cached Media Asset | 207220 |
| `site/assets/islanders/us/s8_ryan.jpg` | Cached Media Asset | 220130 |
| `site/assets/islanders/us/s8_sean.jpg` | Cached Media Asset | 197230 |
| `site/assets/islanders/us/s8_sincere.jpg` | Cached Media Asset | 277290 |
| `site/assets/islanders/us/s8_sol.jpg` | Cached Media Asset | 190830 |
| `site/assets/islanders/us/s8_sydney.jpg` | Cached Media Asset | 325642 |
| `site/assets/islanders/us/s8_tierra.jpg` | Cached Media Asset | 332562 |
| `site/assets/islanders/us/s8_tino.jpg` | Cached Media Asset | 302362 |
| `site/assets/islanders/us/s8_trae.jpg` | Cached Media Asset | 264750 |
| `site/assets/islanders/us/s8_trinity.jpg` | Cached Media Asset | 140948 |
| `site/assets/islanders/us/s8_zach.jpg` | Cached Media Asset | 133298 |
| `site/assets/universe` | Directory | — |
| `site/assets/universe/aanu.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/aaron-murrell.webp` | Cached Media Asset | 16094 |
| `site/assets/universe/abbey-humphreys.jpg` | Cached Media Asset | 20704 |
| `site/assets/universe/abhishek-chatterjee.jpg` | Cached Media Asset | 38437 |
| `site/assets/universe/ajay-cheema.webp` | Cached Media Asset | 29664 |
| `site/assets/universe/alara-taneri.webp` | Cached Media Asset | 90428 |
| `site/assets/universe/alex-begyinah.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/alex-chapman.webp` | Cached Media Asset | 51676 |
| `site/assets/universe/alex-zamora.webp` | Cached Media Asset | 20572 |
| `site/assets/universe/alex.webp` | Cached Media Asset | 20582 |
| `site/assets/universe/alexa-alfia.webp` | Cached Media Asset | 16398 |
| `site/assets/universe/amber-desiree-smith.webp` | Cached Media Asset | 21272 |
| `site/assets/universe/amber-pike.webp` | Cached Media Asset | 80000 |
| `site/assets/universe/amy-jane.jpg` | Cached Media Asset | 40312 |
| `site/assets/universe/anne-sophie-petit-frere.webp` | Cached Media Asset | 45172 |
| `site/assets/universe/antonio-mattei.webp` | Cached Media Asset | 64956 |
| `site/assets/universe/april-marie.webp` | Cached Media Asset | 32774 |
| `site/assets/universe/aria.jpg` | Cached Media Asset | 63715 |
| `site/assets/universe/ashleigh-berry.webp` | Cached Media Asset | 27312 |
| `site/assets/universe/ashley-johnson.jpg` | Cached Media Asset | 44489 |
| `site/assets/universe/ashley.webp` | Cached Media Asset | 25158 |
| `site/assets/universe/aussie-chau.webp` | Cached Media Asset | 44034 |
| `site/assets/universe/bardha-krasniqi.webp` | Cached Media Asset | 25184 |
| `site/assets/universe/bartise-bowden.webp` | Cached Media Asset | 20490 |
| `site/assets/universe/benaiah-grunewald-brydie.webp` | Cached Media Asset | 16666 |
| `site/assets/universe/billy-jervis.webp` | Cached Media Asset | 25520 |
| `site/assets/universe/blake.webp` | Cached Media Asset | 40020 |
| `site/assets/universe/blue-braithwaite.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/bobby-johnson.webp` | Cached Media Asset | 21932 |
| `site/assets/universe/brennon-lemieux.webp` | Cached Media Asset | 19962 |
| `site/assets/universe/brianna-balram.webp` | Cached Media Asset | 39084 |
| `site/assets/universe/bridget-matloff.jpg` | Cached Media Asset | 14487 |
| `site/assets/universe/britney-thompson.jpg` | Cached Media Asset | 40850 |
| `site/assets/universe/brittan-byrd.webp` | Cached Media Asset | 57042 |
| `site/assets/universe/bryton-constantin.jpg` | Cached Media Asset | 31463 |
| `site/assets/universe/caitlin-mckee.webp` | Cached Media Asset | 11760 |
| `site/assets/universe/calvin-crooks.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/cameron-hamilton.webp` | Cached Media Asset | 28736 |
| `site/assets/universe/carlton-morton.webp` | Cached Media Asset | 60536 |
| `site/assets/universe/casey.webp` | Cached Media Asset | 72050 |
| `site/assets/universe/catherine-richards.webp` | Cached Media Asset | 17726 |
| `site/assets/universe/chanel.png` | Cached Media Asset | 6036 |
| `site/assets/universe/charlie-antony.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/charlie-mawson.webp` | Cached Media Asset | 19900 |
| `site/assets/universe/chase-demoor.webp` | Cached Media Asset | 72972 |
| `site/assets/universe/chevanique-t.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/chloe-veitch.webp` | Cached Media Asset | 55512 |
| `site/assets/universe/chris-hahn.webp` | Cached Media Asset | 90428 |
| `site/assets/universe/chris-o-byrne.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/christine-hogan.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/christine-obanor.webp` | Cached Media Asset | 27472 |
| `site/assets/universe/ciara-murphy.webp` | Cached Media Asset | 27530 |
| `site/assets/universe/cole-barnett.webp` | Cached Media Asset | 23112 |
| `site/assets/universe/colleen-reed.webp` | Cached Media Asset | 77130 |
| `site/assets/universe/colony-reeves.webp` | Cached Media Asset | 45172 |
| `site/assets/universe/conor-griffin.webp` | Cached Media Asset | 22788 |
| `site/assets/universe/cuba-riggs.png` | Cached Media Asset | 2440 |
| `site/assets/universe/damian-powers.webp` | Cached Media Asset | 51554 |
| `site/assets/universe/danielle-drouin.webp` | Cached Media Asset | 125622 |
| `site/assets/universe/danielle-kelly.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/danielle-ruhl.webp` | Cached Media Asset | 22458 |
| `site/assets/universe/dave-hand.webp` | Cached Media Asset | 41086 |
| `site/assets/universe/dave.webp` | Cached Media Asset | 50294 |
| `site/assets/universe/david-birtwistle.webp` | Cached Media Asset | 62238 |
| `site/assets/universe/david.webp` | Cached Media Asset | 51884 |
| `site/assets/universe/deepti-vempati.webp` | Cached Media Asset | 16798 |
| `site/assets/universe/demari-davis.webp` | Cached Media Asset | 37010 |
| `site/assets/universe/demi-brown.webp` | Cached Media Asset | 16366 |
| `site/assets/universe/demola-ayilara.webp` | Cached Media Asset | 33300 |
| `site/assets/universe/demola-mann.webp` | Cached Media Asset | 33300 |
| `site/assets/universe/diamond-jack.webp` | Cached Media Asset | 66270 |
| `site/assets/universe/dom-gabriel.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/dominique-defoe.webp` | Cached Media Asset | 35498 |
| `site/assets/universe/edris.webp` | Cached Media Asset | 43238 |
| `site/assets/universe/ella-liliana.webp` | Cached Media Asset | 16608 |
| `site/assets/universe/elle.webp` | Cached Media Asset | 17858 |
| `site/assets/universe/elys-hutchinson.webp` | Cached Media Asset | 29080 |
| `site/assets/universe/faye-domaille.webp` | Cached Media Asset | 32430 |
| `site/assets/universe/francesca-emmanuel.webp` | Cached Media Asset | 28278 |
| `site/assets/universe/francesca-farago.webp` | Cached Media Asset | 52332 |
| `site/assets/universe/freddie-powell.webp` | Cached Media Asset | 21638 |
| `site/assets/universe/george-morgan.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/georgia-hassarati.webp` | Cached Media Asset | 54422 |
| `site/assets/universe/giannina-gibelli.webp` | Cached Media Asset | 66554 |
| `site/assets/universe/haley-cureton.webp` | Cached Media Asset | 82188 |
| `site/assets/universe/hannah-burns.webp` | Cached Media Asset | 33706 |
| `site/assets/universe/hannah-connolly.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/harry-jowsey.jpg` | Cached Media Asset | 15571 |
| `site/assets/universe/hayley.webp` | Cached Media Asset | 24598 |
| `site/assets/universe/holly-kingdon.jpg` | Cached Media Asset | 34308 |
| `site/assets/universe/holly-scarfone.webp` | Cached Media Asset | 57024 |
| `site/assets/universe/holly.jpg` | Cached Media Asset | 34308 |
| `site/assets/universe/ines-tazi.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/iyanna-mcneely.webp` | Cached Media Asset | 11406 |
| `site/assets/universe/izzy-fairthorne.webp` | Cached Media Asset | 46082 |
| `site/assets/universe/izzy-zapata.webp` | Cached Media Asset | 18798 |
| `site/assets/universe/j-r.webp` | Cached Media Asset | 57062 |
| `site/assets/universe/jacob.jpg` | Cached Media Asset | 40530 |
| `site/assets/universe/jake-singleton-hill.webp` | Cached Media Asset | 14186 |
| `site/assets/universe/jalen-olomu-brown.webp` | Cached Media Asset | 55854 |
| `site/assets/universe/james-clark.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/james-joey-miller.webp` | Cached Media Asset | 17308 |
| `site/assets/universe/james-morris.webp` | Cached Media Asset | 81084 |
| `site/assets/universe/jarrette-jones.webp` | Cached Media Asset | 15784 |
| `site/assets/universe/jasmine-chamberlain.webp` | Cached Media Asset | 15936 |
| `site/assets/universe/javen-palmer.webp` | Cached Media Asset | 25322 |
| `site/assets/universe/jed-chouman.webp` | Cached Media Asset | 23694 |
| `site/assets/universe/jessica-batten.webp` | Cached Media Asset | 44518 |
| `site/assets/universe/jessica-grace.webp` | Cached Media Asset | 31488 |
| `site/assets/universe/jessica-vestal.webp` | Cached Media Asset | 14334 |
| `site/assets/universe/jimmy-presnell.webp` | Cached Media Asset | 15678 |
| `site/assets/universe/joanes.webp` | Cached Media Asset | 40206 |
| `site/assets/universe/joey-sasso.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/jonathan-harrold.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/joseph-subuola.jpg` | Cached Media Asset | 36640 |
| `site/assets/universe/jr-warren.webp` | Cached Media Asset | 18054 |
| `site/assets/universe/justin-assada.webp` | Cached Media Asset | 18774 |
| `site/assets/universe/justine-joy-ndiba.webp` | Cached Media Asset | 31914 |
| `site/assets/universe/kal-pasha.webp` | Cached Media Asset | 23264 |
| `site/assets/universe/kariselle-snow.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/katisha-atkinson.webp` | Cached Media Asset | 25632 |
| `site/assets/universe/kayla-richart.webp` | Cached Media Asset | 36642 |
| `site/assets/universe/kaz-bishop.webp` | Cached Media Asset | 90428 |
| `site/assets/universe/kelechi-dyke.webp` | Cached Media Asset | 72114 |
| `site/assets/universe/kelly-chase.webp` | Cached Media Asset | 56544 |
| `site/assets/universe/kenny-barnes.webp` | Cached Media Asset | 28906 |
| `site/assets/universe/kieran-holmes-darby.webp` | Cached Media Asset | 24814 |
| `site/assets/universe/killian.webp` | Cached Media Asset | 62154 |
| `site/assets/universe/komel-waqar.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/kori-sampson.webp` | Cached Media Asset | 50532 |
| `site/assets/universe/lauren-chamblin.webp` | Cached Media Asset | 40010 |
| `site/assets/universe/lauren-speed.webp` | Cached Media Asset | 20660 |
| `site/assets/universe/laurie-marie.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/lexie-skipper.webp` | Cached Media Asset | 64440 |
| `site/assets/universe/lisa-hendrie.webp` | Cached Media Asset | 16978 |
| `site/assets/universe/lisa-horne.webp` | Cached Media Asset | 35236 |
| `site/assets/universe/loll-sturgess.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/louis-russell.webp` | Cached Media Asset | 50214 |
| `site/assets/universe/lucy-syed.webp` | Cached Media Asset | 40714 |
| `site/assets/universe/luke-watson.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/luke.webp` | Cached Media Asset | 45968 |
| `site/assets/universe/lydia-clyma.webp` | Cached Media Asset | 58636 |
| `site/assets/universe/lydia-james.webp` | Cached Media Asset | 14302 |
| `site/assets/universe/madison-errichiello.webp` | Cached Media Asset | 20914 |
| `site/assets/universe/madison-wyborny.webp` | Cached Media Asset | 47964 |
| `site/assets/universe/mal-wright.jpg` | Cached Media Asset | 44277 |
| `site/assets/universe/mallory-zapata.webp` | Cached Media Asset | 28956 |
| `site/assets/universe/maria-benkhermaz.webp` | Cached Media Asset | 17596 |
| `site/assets/universe/mariah.webp` | Cached Media Asset | 36376 |
| `site/assets/universe/marie-robertson.jpg` | Cached Media Asset | 46741 |
| `site/assets/universe/marissa-george.webp` | Cached Media Asset | 34038 |
| `site/assets/universe/mark-cuevas.webp` | Cached Media Asset | 65032 |
| `site/assets/universe/matt-bolton.webp` | Cached Media Asset | 30312 |
| `site/assets/universe/matthew-barnett.jpg` | Cached Media Asset | 27942 |
| `site/assets/universe/matthew-smith.webp` | Cached Media Asset | 68556 |
| `site/assets/universe/megan-jupp.webp` | Cached Media Asset | 28730 |
| `site/assets/universe/melinda-melrose.webp` | Cached Media Asset | 46726 |
| `site/assets/universe/met-emir.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/micah-lussier.webp` | Cached Media Asset | 14924 |
| `site/assets/universe/micah.webp` | Cached Media Asset | 27332 |
| `site/assets/universe/mike-mitchell.webp` | Cached Media Asset | 83156 |
| `site/assets/universe/mitchell-eason.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/monica.webp` | Cached Media Asset | 38282 |
| `site/assets/universe/monum.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/nancy-rodriguez.webp` | Cached Media Asset | 15872 |
| `site/assets/universe/natalie-cruz.webp` | Cached Media Asset | 47998 |
| `site/assets/universe/natalie-lee.webp` | Cached Media Asset | 12704 |
| `site/assets/universe/natasha-waters.webp` | Cached Media Asset | 17236 |
| `site/assets/universe/nick-thompson.webp` | Cached Media Asset | 12570 |
| `site/assets/universe/nick-uhlenhuth.webp` | Cached Media Asset | 28880 |
| `site/assets/universe/nick.webp` | Cached Media Asset | 28880 |
| `site/assets/universe/nicole-o-brien.png` | Cached Media Asset | 20790 |
| `site/assets/universe/nicole-stevens.webp` | Cached Media Asset | 16266 |
| `site/assets/universe/nigel-jones.webp` | Cached Media Asset | 34984 |
| `site/assets/universe/olivia-lavelle.webp` | Cached Media Asset | 14806 |
| `site/assets/universe/olivia-rae.webp` | Cached Media Asset | 30882 |
| `site/assets/universe/ollie-sutherland.webp` | Cached Media Asset | 16908 |
| `site/assets/universe/patrick-justus.webp` | Cached Media Asset | 25456 |
| `site/assets/universe/pilar-dizon.webp` | Cached Media Asset | 27978 |
| `site/assets/universe/priyanka-grewal.webp` | Cached Media Asset | 17026 |
| `site/assets/universe/rachel-recchia.png` | Cached Media Asset | 217040 |
| `site/assets/universe/rae-williams.webp` | Cached Media Asset | 61960 |
| `site/assets/universe/raelyn-cheung-sutton.jpg` | Cached Media Asset | 55869 |
| `site/assets/universe/randall-griffen.webp` | Cached Media Asset | 82030 |
| `site/assets/universe/raven-ross.webp` | Cached Media Asset | 16246 |
| `site/assets/universe/ray-gantt.jpg` | Cached Media Asset | 26984 |
| `site/assets/universe/rhonda-paul.webp` | Cached Media Asset | 79970 |
| `site/assets/universe/ria-prosser.webp` | Cached Media Asset | 29548 |
| `site/assets/universe/richie.webp` | Cached Media Asset | 40206 |
| `site/assets/universe/rory-newbrough.webp` | Cached Media Asset | 41410 |
| `site/assets/universe/ross-b.webp` | Cached Media Asset | 16246 |
| `site/assets/universe/ross-millington.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/sabrina-egerton.webp` | Cached Media Asset | 19726 |
| `site/assets/universe/salvador-perez.webp` | Cached Media Asset | 10766 |
| `site/assets/universe/sam-klein.webp` | Cached Media Asset | 15950 |
| `site/assets/universe/sam-mark.webp` | Cached Media Asset | 9904 |
| `site/assets/universe/sammy-harper.webp` | Cached Media Asset | 13508 |
| `site/assets/universe/sandy.webp` | Cached Media Asset | 9506 |
| `site/assets/universe/sarover-aujla.webp` | Cached Media Asset | 23196 |
| `site/assets/universe/savannah-palacio.jpg` | Cached Media Asset | 28841 |
| `site/assets/universe/scott-van-der-sluis.jpg` | Cached Media Asset | 26440 |
| `site/assets/universe/scotty.webp` | Cached Media Asset | 68288 |
| `site/assets/universe/shaina-hurley.webp` | Cached Media Asset | 10900 |
| `site/assets/universe/sharlotte-ritchie.webp` | Cached Media Asset | 16558 |
| `site/assets/universe/sharron-townsend.webp` | Cached Media Asset | 47164 |
| `site/assets/universe/shayne-jansen.webp` | Cached Media Asset | 19462 |
| `site/assets/universe/shirley-bekker.webp` | Cached Media Asset | 16232 |
| `site/assets/universe/sikiru-alagbada.webp` | Cached Media Asset | 14690 |
| `site/assets/universe/sophie-tregaskiss.webp` | Cached Media Asset | 29128 |
| `site/assets/universe/sophie-willett.webp` | Cached Media Asset | 23980 |
| `site/assets/universe/stevan-ditter.webp` | Cached Media Asset | 54166 |
| `site/assets/universe/steven-smith.webp` | Cached Media Asset | 19698 |
| `site/assets/universe/tara-mason.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/taylor-burgen.webp` | Cached Media Asset | 29128 |
| `site/assets/universe/tom-jackson.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/tom-stroud.webp` | Cached Media Asset | 15426 |
| `site/assets/universe/trevor-sova.webp` | Cached Media Asset | 16034 |
| `site/assets/universe/vanessa.webp` | Cached Media Asset | 65230 |
| `site/assets/universe/westley-baer.webp` | Cached Media Asset | 40782 |
| `site/assets/universe/will-richardson.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/xanthi-perdikomatis.jpg` | Cached Media Asset | 35345 |
| `site/assets/universe/yamen-sanders.jpg` | Cached Media Asset | 40684 |
| `site/assets/universe/yasmin-toseafa.webp` | Cached Media Asset | 39888 |
| `site/assets/universe/yolanda.webp` | Cached Media Asset | 40776 |
| `site/assets/universe/yoly-rojas.webp` | Cached Media Asset | 35678 |
| `site/assets/universe/zanab-jaffrey.webp` | Cached Media Asset | 15166 |
| `site/assets/universe/zay-wilson.webp` | Cached Media Asset | 76702 |
| `site/assets/universe/zelania-ann-marie.webp` | Cached Media Asset | 39888 |
| `site/data` | Directory | — |
| `site/data/au` | Directory | — |
| `site/data/au/coupling_graph.json` | Web JSON Export | 5607 |
| `site/data/au/episodes.json` | Web JSON Export | 15919 |
| `site/data/au/events.json` | Web JSON Export | 35143 |
| `site/data/au/fandom_final_couples.json` | Web JSON Export | 3 |
| `site/data/au/fandom_storylines.json` | Web JSON Export | 3 |
| `site/data/au/islanders.json` | Web JSON Export | 21001 |
| `site/data/au/manifest.json` | Web JSON Export | 1297 |
| `site/data/au/storylines.json` | Web JSON Export | 9700 |
| `site/data/episodes.json` | Web JSON Export | 6586 |
| `site/data/events.json` | Web JSON Export | 108324 |
| `site/data/islanders.json` | Web JSON Export | 9951 |
| `site/data/universe` | Directory | — |
| `site/data/universe/cast.json` | Web JSON Export | 483596 |
| `site/data/universe/crossover_edges.json` | Web JSON Export | 18707 |
| `site/data/universe/manifest.json` | Web JSON Export | 1871 |
| `site/data/universe/relationship_edges.json` | Web JSON Export | 544747 |
| `site/data/us` | Directory | — |
| `site/data/us/coupling_graph.json` | Web JSON Export | 3589 |
| `site/data/us/episodes.json` | Web JSON Export | 24924 |
| `site/data/us/events.json` | Web JSON Export | 135179 |
| `site/data/us/fandom_final_couples.json` | Web JSON Export | 1402 |
| `site/data/us/fandom_storylines.json` | Web JSON Export | 12464 |
| `site/data/us/islanders.json` | Web JSON Export | 31395 |
| `site/data/us/manifest.json` | Web JSON Export | 1300 |
| `site/data/us/storylines.json` | Web JSON Export | 3 |
| `site/index.html` | Frontend / Site File | 3723 |
| `site/styles.css` | Frontend / Site File | 3188 |
| `site/universe.js` | Frontend / Site File | 16924 |
| `starter.py` | Python Script | 1853 |
| `tests` | Directory | — |
| `tests/test_gold_contracts.py` | Python Script | 5955 |
| `tests/test_universe_contracts.py` | Python Script | 4856 |
| `tmp` | Directory | — |
| `tmp/check_edges.py` | Python Script | 1013 |
| `update_file_map.py` | Python Script | 3405 |
<!-- FILE_MAP_END -->
