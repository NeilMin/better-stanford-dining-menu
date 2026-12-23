# AGENTS.md

Guidance for AI coding agents (Claude Code, Gemini, Antigravity, etc.) working in this repository.

`README.md` explains what the project is and why the design choices were made. Read it first.
This file covers the invariants that are easy to break and only visible across several files.

## Codebase map

| Path | Purpose |
| :--- | :--- |
| `bsdm/` | Core Python package handling scraping, menus, stations, catalog, specials, logos, and static site build. |
| `bsdm/scrape.py` | ASP.NET WebForms scraper with session state (`__VIEWSTATE` / `__EVENTVALIDATION`). |
| `bsdm/menus.py` | `live/` vs `archive/` management, Pacific timezone definition (`today()`). |
| `bsdm/stations.py` | Standing station detection (recurrence analysis across rolling services). |
| `bsdm/catalog.py` | Dish index builder, priority assignment, carry-over from previous runs. |
| `bsdm/dishes.py` | Protein classification, prompt generation, CLIP negative prompt filtering. |
| `bsdm/brief.py` | Per-dish visual brief (what the picture must show, plus yes/no checks), written once by an LLM into `data/briefs.json`. |
| `bsdm/judge.py` | Asks a brief's checks of a drawn picture, blind; a picture is kept only if it passes. |
| `bsdm/llm.py` | The model behind briefs and judging: Gemini's free tier (`GEMINI_API_KEY`, from the environment or `.env`) everywhere; the `claude` CLI only when a command is told `--llm claude`. |
| `bsdm/cloudflare.py` | Cloudflare Workers AI client, which no workflow calls any more: `gen_images.py --backend cloudflare` (FLUX.2 [klein]) and `translate.py`'s last resort (Llama 3.3 70B). |
| `bsdm/specials.py` | Canva PDF geometric parser via PyMuPDF for dinner specials. |
| `bsdm/logos.py` | Cropping hall logos from the campus map JPEG using `config/logos.json`. |
| `bsdm/hours.py` | Fingerprinting, linked holiday PDF/page extraction, and diffing the R&DE Dining Locations & Hours page. |
| `bsdm/hours_sync.py` | LLM extraction + deterministic compilation/validation to sync `config/halls.json` schedules and holiday closures. |
| `bsdm/source.py` | Monitors R&DE dropdown for new/removed halls; triggers red CI notification. |
| `bsdm/zh.py` | Bilingual translation tokenization and translation table (`data/zh.json`) management. |
| `bsdm/comfy.py` | ComfyUI HTTP client (SDXL / Flux on port `8189`). |
| `bsdm/build.py` | Static site compiler: inlines CSS, JS, and payload JSON into `site/index.html`. |
| `scripts/` | Executable CLI tools invoked by `Makefile` and GitHub Actions workflows. |
| `config/` | Ground-truth metadata (`halls.json`, `logos.json`). |
| `data/` | Scraped menus (`live/`, `archive/`), `dishes.json`, `stations.json`, `zh.json`, images, and logos. |
| `web/` | Web template (`index.html`), vanilla JS application (`app.js`), and responsive styles (`app.css`). |
| `tests/` | Pytest test suite, mock fixtures (`conftest.py`), and JS bridge tests (`test_web_js.py`). |
| `.github/workflows/` | `refresh.yml` (scrape and translate, every hour as asked; GitHub keeps only some), `draw.yml` (after each scrape: draw and judge new dishes on several free runners at once), `pages.yml` (test, build, deploy to GitHub Pages). |

## Commands

```sh
uv sync
make test          # the suite: no network, no GPU, ~2s
make update        # scrape the rolling 7-day window -> data/menus/, data/stations.json, data/dishes.json
                   #   and follow the specials link on the hours page -> data/specials/
make catalog       # re-derive data/dishes.json from stored menus, then rebuild the site
make images        # draw dishes still missing pictures (local ComfyUI on :8189; Gemini writes each
                   #   dish's brief and judges every picture -- needs GEMINI_API_KEY in .env)
make images-todo   # print the dishes still waiting for a picture
make logos         # cut the hall logos out of the R&DE map -> data/logos/
make specials      # fetch the specials calendar on its own
make translate     # fill in data/zh.json (Gemma with GEMINI_API_KEY)
make site          # render site/ from data/
make serve         # build, then preview at http://127.0.0.1:8777
make verify        # re-fetch today's dinner live and diff it against what is stored
make hours-diff    # show how the R&DE hours page or holiday PDFs moved; hours-accept records the new baseline
make hours-sync    # parse and sync changed R&DE hours/holiday PDFs into config/halls.json
make source-check  # is R&DE offering a hall config/halls.json has never heard of?
make logos-check   # has R&DE redrawn the map the logo crop boxes point into?
```

`make test` is the suite. It runs in `pages.yml` *before* the build, for the same reason
`build()` refuses to fall back to last week's menus: the site is published straight off `data/`,
and a deploy that replaces a good site with a wrong one is worse than a deploy that does not
happen. The scrape commits `data/` either way, so a red suite costs the tick and nothing else.

`make verify` is the other half and the suite cannot replace it: it re-fetches from the live
source and diffs against `data/`. Narrow either while iterating:

```sh
uv run pytest tests/test_catalog.py -k min_order
uv run pytest -m "not golden"                    # skip the tests that read committed data/
uv run pytest -m "not node"                      # skip the ones that shell out to node
uv run python scripts/verify.py --day 2026-09-16 --meal Lunch --halls arrillaga,wilbur
uv run python scripts/verify.py --fresh-session     # new session per hall, isolates dropdown faults
uv run python scripts/gen_images.py --only bulgogi --force   # redraw one dish
uv run python scripts/gen_images.py --only bulgogi --force --rewrite-briefs  # ...from a fresh brief
uv run python scripts/gen_images.py --max-priority 0         # meat only
uv run python scripts/gen_images.py --redraw-stale           # images drawn under older prompt rules
uv run python scripts/gen_images.py --no-judge --only x      # draw once, unjudged: you will look yourself
uv run python scripts/eval_judge.py --sample 20              # score the judge on pictures already ruled on
uv run python scripts/notify_images.py --dry-run             # the backlog issue, printed not filed
uv run python scripts/translate.py --section dishes --batch 30   # retry names after a dropped batch
uv run python scripts/fetch_specials.py --show                   # every calendar on file
uv run python scripts/fetch_specials.py --dry-run FILE.pdf       # parse a poster and print it, saving nothing
uv run python scripts/fetch_logos.py --contact-sheet /tmp/l.png  # eyeball all eight crops
```

## Pipeline order

```
data/menus/live/ + archive/YYYY/MM/
                   ──stations.analyze()──►  data/stations.json
                                                   │
                   ──────catalog.build()───────────►  data/dishes.json
                                                   │
          gen_images.py ──brief, draw, judge──────►  data/briefs.json + data/images/<dishId>.webp
                                                   │
          fetch_logos.py ─────────────────────────►  data/logos/<hallId>.webp + index.json
                                                   │
          specials.update() ──────────────────────►  data/specials/*.pdf + data/specials.json
                                                   │
          translate.py ───────────────────────────►  data/zh.json
                                                   │
                          build.build() ───────────►  site/
```

Logos and translations are independent inputs that the build folds in if they are there and
leaves out if they are not. Specials are not independent of the catalog: **a special is a dish**, so
`catalog.build()` takes `specials.dishes()` and queues a picture for each, drawn from the name alone
and at priority 0. That is why `scripts/update.py` rebuilds the catalog *after* fetching the poster.

**Stations must be analysed before the catalog is built.** Station membership decides
`needs_image`, because standing counters render as a dense list with no image slot. Building the
catalog first silently queues pictures for ~14 dishes that will never show one.

`scripts/update.py` and `scripts/rebuild_catalog.py` must both go through `bsdm/catalog.py`.
They drifted once — `update.py` kept an inline copy that overwrote `priority`, `needs_image`,
`station_only` and `min_order` on every scrape.

## Things that will bite you

**A hall R&DE adds is not something the scrape can act on, so the nightly run goes red instead.**
`scripts/update.py` iterates `config/halls.json` and used never to ask the dropdown what else was
there, which made a new hall completely invisible: no error, CI green, and seven days later its
menus are gone for good. It cannot be automated — a hall needs a `menu_key`, a schedule, aliases,
an address and a logo crop box, and the dropdown carries one of those — so `bsdm/source.py` records
what the source offered and `scripts/check_source.py` fails the job at the very end, after the
menus are committed and `publish` is on its way. That ordering is the whole design: the finding
must not cost a night's data, and a warning in a green log is the silence we already had. Which is
also why `publish` carries `if: ${{ !cancelled() }}` — a red run means somebody edits config, not
that today's menus are withheld. Measure *unknown* against every hall in config and *missing*
against the active ones only: EVGR sits in the dropdown while config has it inactive, and a
dropdown entry is not a hall serving food.

**`bsdm/menus.py` owns which days a job reads, and the only definition of "today".** `live()` is
what the board publishes, `recent()` is the bounded window classification is judged over,
`history()` is every menu ever stored and belongs to explicit replays — `rebuild_catalog.py
--replay-archive` and the translation table, which has to keep offering a term it saw once and
never got an answer for. Do not glob `data/menus` directly; the layout is `live/` plus
`archive/YYYY/MM/` and the predicate that splits them has to stay in one place. `today()` is
Pacific because the runners' clock is UTC, which is already on tomorrow by late afternoon in
California: an evening scrape read in UTC would archive a day still being served and leave the
board short of it.

**A build with no live day refuses to run; a build where nobody is serving publishes.** They look
alike and are not: a break is a day whose `halls` are empty and the board should say so, while an
empty `live/` means the scrape did not run and the answer is to fix the scrape. `build()` used to
fall back to the newest seven days on file, which turned a broken scraper into a site quietly
serving last week's dinner — and, worse, replaced a good deploy with it. Never reach backwards for
data to publish.

**`catalog.build()` accumulates, it does not re-derive.** It reads a window, not the whole
archive, so anything outside that window survives only through `previous` — the carry-over at the
bottom of `build()`. `min_order` is merged *above* the rules rather than below them because it is
the menu position that decides `priority`, and taking the minimum over only the window demotes a
dish that was listed first in March to a side. A dish dropped from the catalog would orphan the
picture in `data/images/` that is keyed to it and come back a stranger owing an hour of GPU time.

**`bsdm/zh.py` and `web/app.js` tokenize ingredient strings twice, on purpose.** Python decides
which terms to send for translation; the browser splits the same string again to reassemble the
list in Chinese. Same separators (`,()[]`), same key (whitespace collapsed, lowercased). Change
one and the other goes on asking for terms that were never translated — which shows up as a
stray English word mid-sentence, not as an error. The split is deliberately structure-free:
some R&DE strings open a parenthesis they never close.

**`translate.py` merges per batch and never overwrites.** Same discipline as `record_image()`,
for the same reason: a first run is a couple of dozen model calls over several minutes and has
to survive a Ctrl-C, and a hand-corrected translation must not be undone by the next run. Use
`--force` to redo one deliberately. A dropped batch is normal — it just stays missing and the
next run picks it up. A batch whose reply will not parse is halved until the string that spoils
it is alone (`settle()`): batches are cut in the same order every night, so in November 2026 one
name Gemma looped on ("Jackfruit Wellington") held 32 others back for two weeks with a red step
nobody read. Because nothing overwrites, a wrong translation stays until a person fixes it in
`data/zh.json` -- read what a big catch-up wrote before pushing it.

**`data/zh.json` is generated but committed, and both CI and the laptop write it.** The nightly
job translates what the scrape brought in with Gemma on the Gemini free tier, before it draws;
`make translate` on a laptop uses it too. A dish the night could not translate shows its
English name in Chinese mode until a later run does; `scripts/update.py` prints how many are
waiting. The step is `continue-on-error`, like drawing: a spent quota is tomorrow's work.

**The picture backlog must not become a red run.** `bsdm/source.py` owns red and it means a hall
needs a config entry *tonight* or its menus are lost; a dish without a picture is what a new dish
looks like until the nightly draw reaches it. `scripts/notify_images.py` can keep one standing
GitHub issue for the backlog (body rewritten nightly, the ids in an HTML comment so GitHub holds
the state), but it is not wired into `refresh.yml` any more: the owner asked not to be mailed, and
`make images-todo` prints the same list on demand.

**`bsdm/pending.py` asks what the board shows, not what the catalog claims.** A dish counts as
waiting when `needs_image` is set and there is no image file on disk — the same test
`bsdm/build.py` makes before it renders a thumb. Reading `entry["image"]` alone would go
quiet exactly when somebody drew the pictures and forgot to `git add data/images`.

**`gen_images.py` must never hold the catalog in memory.** A full backfill runs for hours.
`record_image()` re-reads `data/dishes.json` and merges only the image fields, because a
wholesale rewrite silently reverts any reclassification done while it was running.

**Bump `dishes.PROMPT_REV` whenever prompt rules change.** It is what tells images drawn under
older rules apart from current ones, so `--redraw-stale` can work through them meat-first
instead of forcing a full redraw of the library. `brief.BRIEF_REV` is the same for the brief
writer's instructions: a brief under an older rev is rewritten the next time its dish is drawn.

**A picture is kept only after it passes; never the best of the failures.** `gen_images.py`
writes an image only when `bsdm/judge.py` passes it, and a judge that cannot answer — an
unparseable reply, a spent subscription — keeps nothing. A dish nothing passes for keeps its
placeholder icon and gets a `rejected` record. The gate this replaced kept the highest-scoring
of three failures and, when Cloudflare's quota ran out mid-run, switched itself off and kept
whatever it had; a "Beef Souvlaki" it had itself scored 3/10 went up that way. A wrong picture
is worse than the icon, for the same reason `build()` will not publish last week's menus.

**Everything that draws, briefs or judges costs nothing, and has to stay that way.** The site is
meant to run unattended for years on free tiers; a backend that goes away must degrade to the
placeholder icon, never to an unchecked picture. What each job runs on, and why:

- *Drawing*: RealVisXL everywhere -- the local ComfyUI on the laptop, and in CI the same
  checkpoint on free GitHub runners' CPUs (`draw.yml`), at the laptop's 1344x768 and 12 steps
  instead of 20. A runner takes 17-19 minutes a picture at 15.3 GB of its 16, so the queue is
  dealt across up to ten machines, two dishes each (`--shard K/N`; a machine cannot take work from
  its neighbour, so the night ends with its unluckiest machine and a short share keeps that cheap),
  each stops starting dishes after four hours
  (`--minutes`), and `scripts/merge_draws.py` folds their copies of `data/` back into main as it
  is by then. The runners are for the few new dishes a scrape brings; a backlog (a new
  `BRIEF_REV`, a term's first week of menus) is the laptop's, at a minute and a half a picture --
  the owner's division, so hold `draw.yml`'s trigger while the laptop works one off. The owner compared sizes by eye: 1024x576 was clearly worse, 12 steps against 20
  was not. FLUX.2 [klein] on Cloudflare's free tier drew in CI for a day and was turned down as
  too plastic; `--backend cloudflare` and `photo_style(close=True)` are what is left of it. The
  CPU route had been ruled out once already on the time per picture alone, before anyone counted
  machines -- a public repository's runners are free, twenty at a time, six hours each.
- *Briefs* (the dish knowledge): written once for the whole queue by `draw.yml`'s `plan` job
  (`gen_images.py --briefs-only`) and handed to the machines as an artifact, since two dishes a
  machine is too few to batch; a machine writes its own for any dish `plan` missed. A `bsdm.llm.Chain` of Gemini Flash versions, then Gemma, in CI and
  on the laptop alike -- Flash's free tier is 20 requests a day *per model*, so they
  take turns. Gemma 4 26B alone wrote briefs that said souvlaki is not on skewers. Briefs are
  written eight dishes to a call (`--brief-batch`), which is what keeps a night inside Flash's
  allowance; it scored the same on the eval as one a call, for Claude and for Flash alike.
- *Judging*: Gemma 4 26B on the Gemini API, in CI and on the laptop, which judged
  the eval set as well as Claude Sonnet did and has the free quota for a night. Gemma is asked
  without JSON mode (it loops until the server hangs up) and, for translation, with thinking at
  "minimal" (it otherwise thinks through its whole output cap).
- *Translation*: Gemma. Never Cloudflare while its neurons can draw.
- *The `claude` CLI* is the owner's subscription and is never reached for by default: `auto` means
  Gemini, and with no key the commands stop and say so rather than fall back to it. It is there
  for `--llm claude` / `--backend claude`, said on purpose -- e.g. when the free quota is spent and
  the owner chooses to spend the subscription on a backlog. Since the laptop now draws on the same
  free quota as CI, a big local backlog and the nightly job compete for it.

`--llm` picks the brief writer (and the judge, unless `--judge-llm` says otherwise); `auto` is
Gemini, and the CLI only when named. GitHub Models, the obvious free choice in 2025, was retired on
2026-07-30.

**The dish knowledge lives in the brief, not in `dishes.py`.** SDXL does not know what gyro meat
or miso black cod looks like, and for two weeks a person supplied it one regex at a time — the
per-dish branches in `_hero_protein_phrase()` and `negative_prompt()`. `bsdm/brief.py` asks a
language model once per dish for what the picture must show and records it in
`data/briefs.json`. Do not add new per-dish branches to `dishes.py`; they only feed the
rule-based prompt now, which draws only under `--no-judge`. If a dish
keeps failing, read its brief first.

**A brief's checks are about which dish, never about garnish.** The judge fails a picture on
any check, so a check must be something that makes a diner say "that is not what I ordered":
the protein, the form (sliced vs ground, wrapped vs loose), raw vs cooked, a different dish.
Asked about sesame seeds and lemon wedges, the first version of the judge failed 19 of the 29
pictures a person had accepted. "unclear" fails a defining feature and passes a mistake, for the
same reason. A revision may change `look` and `avoid` but not what a check tests — a model asked
to get past its own failed check decides the check was wrong. The one exception is a check no
picture could answer ("unclear" every time, e.g. "is the meat in this curry pork?"): it may be
reworded, keeping its expected answer, or the dish would sit on its placeholder for good.

**A special whose poster names no dishes is drawn as a table of them, by a hand-written brief.**
A model given only "National Hispanic Heritage Month Dinner" would invent a menu, and the poster
does not say what is served -- so the picture is a laden table of Latin American food that
commits to nothing. Two flags on its brief make that possible: `spread` swaps the one-white-plate
style and the `multiple dishes, table spread, feast` negatives for a table's (`photo_style(spread=)`,
`SPREAD_NEGATIVE_PROMPT`) and drops the judge's "is this a spread?" check, which is otherwise
what fails a luau platter drawn for a bowl of rice; `hand` makes `is_current()` true for any
`BRIEF_REV`, so a rev bump does not hand it back to a model. Both survive `revise()`. Redraw with
`gen_images.py --only "=National Hispanic Heritage Month Dinner" --force --revisions 0`, which
leaves the brief alone; `--rewrite-briefs` would overwrite it.

**`data/briefs.json` is written only by the drawing side, and is not the catalog.** `gen_images.py`
and `eval_judge.py` record briefs through `bsdm/brief.py`, and `merge_draws.py` folds the runners'
copies back in; the scrape never writes it. `catalog.build()` re-derives
`dishes.json` on every scrape and keeps only the image fields named in `catalog.IMAGE_FIELDS`;
a new field `gen_images.py` records has to be added there or the next scrape drops it. That is
how the old gate's `vlm_score` went missing. Briefs are kept out of that churn altogether.

**Measure the judge before trusting a change to it.** `scripts/eval_judge.py` replays every
picture a person rejected by eye (the version before each fix commit) against the one they
accepted in its place, so a change to the judge or the brief instructions can be scored without
anyone looking at a picture again. The rejects are noisy — some of those commits also redrew
pictures nobody had complained about, and near-identical pairs show it — so read its misses
before chasing the number.

**`_FLAVORING_RE` is shared by `classify()` and `_key_ingredients()` on purpose.** A condiment
that names an animal it does not contain ("A-1 steak sauce", "vegetarian oyster sauce") must be
invisible to both. It was wired only into `classify()` once, and vegetable dishes came back
plated with steak.

**R&DE's vegetarian icon is trusted unless the dish contradicts it, and the board reads it only
through `dishes.diet_tags()`.** The icon is what `classify()` checks first, so "Gardein Chick'n"
is not poultry -- and in autumn 2026 R&DE put it on "Chicken Tinga Tostada" at seven halls, whose
first ingredient is chicken. The board gave it a Veg badge and offered it to the vegetarian
filter until a diner reported it. `diet_tags()` drops a vegetarian or vegan icon only when the
name *and* the top-level ingredients both name the same animal outright, with no substitute word
(plant-forward, Beyond, Gardein, quotes) in either: one side alone is what most plant-forward
dishes and every king oyster mushroom look like, and a true icon dropped hides a dish from the
people it is for. Over every menu stored it overrules that one dish. `catalog.build()` and
`build_payload()` both go through it; `data/menus/` keeps the icon as R&DE published it.

**A positive prompt cannot say "no meat".** SDXL conditions on CLIP, which has no negation, so
"vegetarian, no meat" reads as a prompt *about* meat. Proteins are steered out from the negative
side only — `dishes.negative_prompt()` derives the exclusions per dish.

**ComfyUI runs on port 8189, not 8188.** 8188 belongs to another project and has no models
loaded, so probing it makes the shared install look broken. Nothing in this repo may start or
stop the server; it is shared. Long runs should pass `--free-every N` — Metal allocations do not
appear in RSS, so a leak looks like nothing until the OS kills the process.

**Identical menus across halls are normal.** Most halls run a shared cycle menu and breakfast is
one campus-wide menu. A broken location dropdown produces the same symptom, which is the entire
reason `scripts/verify.py` exists. Treat cross-hall duplicates as a prompt to verify against the
live source, never as a finding on their own.

**The scraper is sequential by necessity.** `__VIEWSTATE` / `__EVENTVALIDATION` rotate per
response, so requests cannot be parallelised.

**`config/halls.json` static metadata is hand-maintained; schedules and holiday closures auto-sync.**
`bsdm/hours.py` watches the Dining Locations & Hours page (excluding site nav and the biweekly
dinner-specials banner) plus any linked holiday/break PDFs (like the Winter Break schedule PDF in
the top info banner). When the fingerprint moves, `scripts/update.py` (or `make hours-sync`) runs
`bsdm/hours_sync.py` using `bsdm/llm.py` to extract term schedules, special-week hours, and
closures, compiles partial closing/reopening boundary days deterministically in Python, and merges
them into `config/halls.json` (`"source": "auto"`) before updating `data/hours_snapshot.json` —
while preserving static metadata, historical entries (`to < today`), and any `"manual": true`
overrides. If no LLM key/quota is available (`Unavailable`), it leaves the snapshot untouched and
warns; if parsing/validation fails (`HoursSyncError`), `bsdm/source.py` flags it for attention. Its
`aliases` field remains separate ground truth for one job only: matching the names the specials
poster uses ("AFDC", "Casper", and "Wibur", which is a typo R&DE keeps re-making). Matching already
ignores case and punctuation, so only genuinely different words belong there.

**The hours page decides which services exist; the menu site only what they serve.** R&DE's menu
site attaches the campus-wide breakfast to every hall on every day: Saturday and Sunday, where the
halls open with a brunch it lists as Lunch; Casper and Branner, which serve no breakfast at all;
Casper's weekends, when it is shut; and the whole Thanksgiving 2026 closure, when it still listed
three meals a day at Wilbur. `build_payload()` therefore keeps a scraped service only if
`schedule_for()` gives it a time that day, and leaves a hall with nothing left off the board, so
the page says "closed" from the hours. `data/menus/` keeps everything as scraped, so the catalog
and `make verify` are unaffected. This makes a stale config hide real food, so a break's or a new
term's hours must be in config before they start. The sync above puts them there: check what it
wrote, and transcribe by hand (marked `"manual": true`) when it could not run or was flagged. A
closure is a schedule entry with `"meals": {}` above the term's own, and `make hours-diff` is what
says the page has moved. A hall
config has never heard of keeps all its services; `bsdm/source.py` turns that run red anyway.

**The Late Night meal is not scraped; it is written in from config, so closures come from `late_night.closed`.**
R&DE's menu site has no late night, and the hours page names only the Shake Smart shakes, so
`bsdm/build.py` adds a "Late Night" service with that one dish (`LATE_NIGHT_DISH`) on the weekdays
`late_night.days` lists. Two checks stand in for a source: `schedule_for()` (the hall's own term
schedule, minus `late_night.closed`), and the scrape showing the hall serving *something* that day.
The second covers a hall shut outright. The first is the only thing that knows about a late night
R&DE closes while the hall stays open -- Thanksgiving 2026 shut both late nights after Nov 19
while the halls served through Nov 20 and Thanksgiving week, and Winter Break shut them on dates
different from the regular halls. `bsdm/hours_sync.py` now extracts both inline late-night prose
and break-PDF rows into `late_night.closed` automatically. The service belongs to the evening it opens on: at 1am the open one is *yesterday's*, which is what
`upcoming()` and `serviceStatus()` in `web/app.js` read, and a link spells the meal `late-night`
because a chat app ends a link at a space. Its logos come off R&DE's Shake Smart banner, not the
map, which is why `logos.write()` keeps index entries it did not cut; its picture is R&DE's own
artwork, held out of `gen_images.py` by `needs_image: false`.

**`config/logos.json` is pixel coordinates into one specific JPEG**, which is why its sha256 sits
next to them. R&DE publishes no per-hall logo files anywhere — the callouts on the dining halls
map are the only place all eight exist — so the boxes are read off that map by hand. A redraw
moves all eight at once and would turn the crops into eight rectangles of street, so
`scripts/fetch_logos.py` refuses to cut against a digest it does not recognise. `--force` is
there for when you have checked; `--contact-sheet` is how you check.

**Logo geometry is bounded by the source, not by the design.** The map is 1920px wide, so a hall's
logo is 30-130px tall inside it and nothing better exists. `render.height` in `config/logos.json`
is therefore *twice* the height the page gives them (`.col-logo`), and the header was sized around
that rather than the other way round. Normalising on height is also why Branner comes out smallest:
its roundel is taller than it is wide. Raising `height` past ~80 buys blur, not size.

**A special is a card, not a banner.** A strip in the column header hides the one dish people walk
across campus for, so `bsdm/build.py` gives each service a `specials` list of
ordinary dish refs next to `daily`, and `column()` renders them first, whatever meat-first does to
the rest, as a `.card-special`. A dish the menu also lists is shown once, as the special, and keeps
the menu's ingredients. `catalog.build()` must set `placeholder: False` on them: an empty ingredient
list is what `is_placeholder()` reads as "changes daily", which would skip the picture. For the same
reason a special is never `is_station`: "Boba Tea Bar" with no ingredients is what
`is_station_container()` reads as a counter.

**The specials poster is read geometrically, and that is not fussiness.** Text order in the PDF is
meaningless -- one entry's two lines are not adjacent to each other in it, and a note drawn on top
of a row reads as part of that row. `bsdm/specials.py` groups text by which coloured bar contains
it, smallest bar winning, and maps the bar's x-extent to dates through the weekday header. Bars are
told from the grid by the weekend: every background stripe spans the full width, and no special has
ever run on a Saturday. The golden tests parse every edition in `data/specials/`; check a new one
with `scripts/fetch_specials.py --dry-run` before assuming a change is a bug.

**The poster and the menu disagree about who is open, and the menu wins.** Bars run Monday to
Friday even in a week where seven halls reopen on the Tuesday -- the poster says so in a separate
block drawn over the top. `bsdm/build.py` resolves it by only ever attaching a special to a day the
scraped menus show that hall serving that meal -- filed under the calendar's meal, so the page
needs no meal guard of its own. Campus-wide notes stay `notices`, checked against the meal in
`web/app.js`. Do not try to derive it from the PDF's z-order.

**A block with no "Hall:" in front of it is placed by the row it was drawn in.** "National Hispanic
Heritage Month Dinner" is one maroon cell cut out of Stern's Chilaquiles bar on the Wednesday: it
is Stern's, on that day, and nobody else's. It used to land in `notices` -- a banner over every
hall, which read as "this week, everywhere". `attach_halls()` gives a label-less block the hall of
any labelled bar in a row as tall as it is (`_same_row`); a block that reaches across several rows
("Traditional Thanksgiving Dinner at all Dining Halls!") is for the whole campus and stays a note.
The same words in two rows are one entry with both halls (Nov 2025's "Thanksgiving Day Dinner" is
AFDC and Lakeside, the only two rows not marked closed). `parse()` hands over each entry's `row`;
`attach_halls()` uses it and drops it, so it never reaches `data/specials.json`. An edition already
stored is not re-read unless its PDF changed, so after changing this, re-parse the archive from
`data/specials/` by hand and patch only the entries whose `halls` moved.

**An unreadable poster is still archived.** The hours page links one fortnight at a time, so an
edition nobody fetched while it was up is gone for good -- worse than the menus, which at least
have a rolling week. `specials.update()` therefore writes the PDF to `data/specials/` before it
tries to parse it, records the error on the calendar entry, and returns rather than raising:
`scripts/update.py` logs it and carries on with the night's menus -- and `bsdm/source.py` turns the
run red at the end, like a new hall, because the Sept 28 - Oct 9 edition sat unread behind a
warning in a green log. An edition stored with an error is parsed again on every run, because the
fix is a change to the parser tried on the same bytes.

**The poster is found by where it hangs, not by what it is called.** It is the link in the red
banner under the page title -- the first block of the page's content, `specials.BANNER` -- in
every copy of the page the Wayback Machine holds from May 2025 on, while no two file names have
been alike (`Calendar_Sept14-25`, `Calendar_March_0`, `Calendar_5_11-_5_22_2026`). Do not go back
to matching words in the name. What the banner links is not always a poster: a monthly events
calendar in May 2025, nothing at all in October 2025, so anything that is not a PDF is skipped
rather than archived.

## Tests

The suite is organised around the invariants in this file rather than around the modules, because
that is where the regressions have been. Conventions worth keeping:

**Every module takes a `root`, so a test builds a miniature project instead of mocking a
filesystem.** `tests/conftest.py` has the `project` fixture: `add_hall`, `write_menu` /
`archive_menu`, `write_stations`, `write_catalog`, `write_specials`, `write_zh`. Menus go in
through those two methods and never by writing a path, for the same reason `bsdm/menus.py` exists
-- live/ and archive/ are one predicate apart and no test should be the second place it is spelled.

**The clock is pinned with `project.set_today(...)`, which patches two modules.** `bsdm/source.py`
imports the name rather than the module, so patching `bsdm.menus.today` alone leaves it reading the
real calendar -- which passes today and fails next year.

**No test may open a socket.** An autouse fixture refuses at `socket.connect`. Every fetch in the
project has an injection point (`html=` on hours and specials, a session on `MenuScraper`, a blob
on the logo cutter) and the guard is what keeps them used.

**`golden` marks the tests that read committed artefacts** -- the posters in `data/specials/`, the
menus, the catalog. They are the only check that five separately-written directories still fit
together, and they are pinned to the window on disk rather than the wall clock so they keep
testing the data instead of expiring with it. Adding a poster to the archive extends the parser's
test suite by itself.

**`node` marks the tests that run `web/app.js`.** It is one IIFE that reads the DOM on its first
line, so `tests/jsbridge.py` slices a declaration out of the file by name and evaluates it alone,
with what it closes over supplied as a prelude. Brittle on purpose: renaming a function there is a
failure with a message, not a silent skip. What it is guarding is the tokenizer pair above, which
has no other way to be checked at all.

## Frontend

`web/index.html` is a template with `/*CSS*/`, `/*JS*/` and `/*DATA*/` markers; `bsdm/build.py`
inlines all three into one self-contained `site/index.html`. `</` is escaped as `<\/` inside the
JSON block so a dish name cannot close the script tag early.

- **The page is used on a phone first.** About 70% of visitors come from a phone, so no change
  to the page is done until it has been looked at 360, 390 and 430 px wide, as well as on the
  laptop it was written on. A line that fits on the laptop is the usual casualty: the English
  name in the masthead fitted at 1710 px and lost "Side by Side" to an ellipsis at 390, which
  is why it is set in two lines. `scrollWidth > clientWidth` on an element finds a clipped line
  faster than a screenshot does.
- **Bump `STORE` in `web/app.js`** (currently `bsdm.prefs.v5`) whenever the persisted state shape
  changes. Stale localStorage once looked exactly like a scraper bug, because the MCP browser
  shares the user's Chrome profile.
- **The language of a first visit comes from the browser, not from a constant.** `fallback.lang`
  is `preferredLang()`: the first tag in `navigator.languages` whose primary subtag is one `UI`
  has a table for, English otherwise. It is a default, so a saved preference still wins on the
  way back in and the tour inherits it for free (it reads `t()` like everything else). Adding a
  third language is a new key in `UI` and nothing here.
- **There is no headline over the board.** "Dinner Friday, October 30" and the line of counts
  under it were removed: the first repeated the bar's picked day and meal, the second every
  column's header, and on a phone the two pushed the first dish off the first screen. The one
  thing the counts said that nothing else does -- the halls picked serve the same menu -- is a
  `.notice` now, drawn by `renderNotices()` only then. Do not put a title back to say what the
  bar already says.
- **The date and the meal are deliberately not persisted**; everything else in `state` is.
  `upcoming()` opens the page on the next meal the chosen halls are still serving, by the
  viewer's clock and the halls' hours, and on tomorrow's first meal once tonight's is over.
  The meal used to be fixed at Dinner and remembered, and GA showed four visitors in ten
  switching it by hand, mostly to Lunch at lunchtime. `load()` and `save()` both strip the two,
  so old saves that carry them still open on the meal coming up. The build's LCP preload
  (`find_lcp_image()`) still assumes Dinner: the build cannot know the viewer's clock, and
  dinner is the busiest window.
- **Once the page is up, only the reader moves the meal.** `upcoming()` picks it on arrival;
  after that a day or a set of halls that does not serve it leaves it picked, each column says
  why it is empty, and its chip keeps the thumb with the word greyed. `render()` used to swap in
  the day's last meal after the chips were drawn: Dinner stayed lit over Saturday's lunch, and
  stepping back to Friday brought Lunch along. A test holds every `state.meal =` to a meal the
  reader pressed.
- **A selection that is only the defaults is not saved**, so changing `defaults.selected` in
  `config/halls.json` reaches everyone who never picked a hall. v4 saved it regardless; `legacy()`
  drops the old Arrillaga/Wilbur/FloMo default on the way to v5, keeping any other selection.
- **A shared link is shown, not adopted.** The share button, in the bar beside the meal, sends
  `?d=&m=&h=` — the day, the meal and the halls, never a preference — and `readLink()` drops
  whatever the build does not publish. The halls are remembered, so a friend's link must not
  overwrite yours: they go into `borrowed`, `save()` writes `own` back, and they leave
  `borrowed` only when a hall chip or Reset is clicked. A new control that sets the halls has
  to do the same. The query is cleared on arrival, which keeps the day and meal unremembered
  through a reload or a bookmark.
- **Feedback goes to a Google Form, not to GitHub issues,** because most readers have no
  GitHub account. The form is on the owner's Google account and emails the owner on every
  response. The way in is on the dish, where a problem is noticed: under the big picture, or
  at the foot of the ingredients on a card with no picture to open (`reportLink()`), with the
  footer's first line, in bold, for everything else. One click listener writes every link's address on the way out, pre-filling
  the form's "page info" question with the dish and its hall (read off the column's
  `data-hall`; the lightbox is handed it, being outside the board) and the view on screen
  (the `?d=&m=&h=` link, the language, the width, the build). It goes through `FEEDBACK_VIEW`
  in `web/app.js`, an `entry.` id that belongs to that one question: remake the question and
  the page info arrives empty, without an error. After editing the form, read the ids back
  off `FB_PUBLIC_LOAD_DATA_` in its public `viewform` page.
- **GA reads an event parameter only under the name registered for it** (Admin → Custom
  definitions). Rename one in `web/app.js` and its report goes empty, again without an error;
  a new parameter needs registering before it shows anywhere. `page_timing` is the one most
  likely to be touched: `lcp_ms`, `fcp_ms` and `photo_ms` are custom metrics in milliseconds,
  and `lcp_bucket` and `photo_bucket` are dimensions, cut at 2.5 s and 4 s, where Google grades LCP.
  `photo_ms` is the first dish picture loaded and drawn. It exists because Search Console has too
  little traffic to report Core Web Vitals, and it is measured in every browser, LCP or not.
  On localhost `trackEvent()` writes each event to the console instead of sending it, which is
  how a new one is checked on :8777. The automation browser's tab counts as hidden,
  and `watchPageTiming()` deliberately sends nothing for a page that opened hidden.
- **Every active hall also has its own page, `/<hallId>/`,** written by `build.page_html()`
  from the same template: its own title, description, canonical and `og:url`, a
  `FoodEstablishment` JSON-LD block, and the week written out as plain HTML (`#prerender`) for
  crawlers that run no script — `render()` removes it on the first draw. It exists for search:
  the official menu has no URL per hall. Four things hold it together. The page is one
  directory down, so every `img/` and `logo/` path in `web/app.js` starts with `PAGE.root`;
  a new asset path that forgets it breaks only on the hall pages. The hall is *borrowed*
  exactly like a shared link's halls. `renderChrome()` keeps the hall's title rather than
  `docTitle`, because Google reads the title after the script has run. And `_swap()` refuses to
  build if a head tag it rewrites has changed in `index.html`: a hall page that kept the home
  page's canonical would be filed as a duplicate of it. Pages are made for every *active* hall
  in config, serving or not, so a break does not drop them from the index. The footer links
  every one of them for crawlers, written into the HTML by the build, inside a `<details>` that
  stays shut: a crawler follows a link whether or not it is open, and a reader never used them.
- **`web/favicon.png` is a real file because Google Search needs one.** The icon was once a
  `data:` SVG in the `<link>`: every browser tab drew it, and search results showed a grey globe,
  because Googlebot-Image has nothing to fetch and SVG is not among the formats Search lists. Keep
  the file square and its URL stable, and the `href` root-absolute so the hall pages share it.
- **`web/og.jpg` is the link-preview card, composed once by hand** from the logos and a few
  dish pictures. The page is static, so every link unfurls with the same one; the line the
  button sends with the link is what says which view it is. `og:image` is an absolute URL on
  `build.DOMAIN`, and a test holds the two together.
- **The first-visit tour has its own key, `bsdm.tour.v1`,** set when the tour starts, so Reset and
  a `STORE` bump do not replay it. To see it again, delete that key. Its ring and tip are
  `position: fixed` overlays placed over the target, not styles on the target: on a phone each
  `.controls` row scrolls sideways and fades at the edge, which would clip a ring drawn inside it.
  A stop points at a static element from `index.html` (a `.group` wrapper, or a control such as
  `#meals`, `#share`, `#lang` or `#theme`), because
  `render()` replaces the chips inside it on every click.
- **Colours are declared once, as `light-dark()` pairs on `:root` in `web/app.css`.** The theme
  button only sets `data-theme`, which picks the `color-scheme` those pairs resolve against. A new
  colour is a new pair there, not a rule repeated under `[data-theme="dark"]` and the media query.
  The interface is greys plus cardinal; hall pastels are only a key (name underline, chip dot,
  the wash behind a special), and the colour on the page is meant to come from the photographs.
  The hall colours are R&DE's, read off the specials poster, and stay that colour: derived shades
  change lightness and chroma, never the hue. `config/halls.json` has `accent`, the poster's pastel;
  `mark`, the accent itself or, for the four that all but vanish on white (FloMo's is 1.07:1), the
  same colour at OKLCH lightness 0.80, for the dot and the underline; and `dark_wash`, a special's
  panel on a dark page, the accent's hue at lightness 0.30 (mixing the pastel into near-black left
  five halls grey). Set them all through `hallColours()` in `web/app.js`. A picked chip is inverted on a
  light page and a raised grey on a dark one (`--on` and friends), where inverted it outshone the food.
- **Sizes and shadows come from a scale on `:root`, the way colours do.** Every font size is a step
  of the `type scale` written in the comment there (12 13 14 15 16 18 20 24 28 32 48), and
  `test_every_font_size_is_on_the_type_scale` reads that comment, so a new size is a new step
  there or nothing. It replaced nineteen sizes, half-pixels among them. Every padding, margin and
  gap is a step of the `spacing scale` beside it (4 8 12 16 24 32 48 64 96 128), held by
  `test_every_spacing_is_on_the_spacing_scale`; under 4px is a nudge, not a spacing, and is
  exempt. A value between two steps takes the smaller: the larger was tried and read as too loose.
  Every corner is a step of the `radius scale` (4 8 12 16), held by
  `test_every_radius_is_on_the_radius_scale`; a box inside another takes the outer radius less the
  padding between them. A shadow is one of four
  elevations, `--shadow-1` to `--shadow-4`: pick how high the thing floats, not what its shadow
  looks like. Anything entering, leaving or pressed eases with `--ease-out`. The rules behind
  these, and the rest of the visual vocabulary, come from *Refactoring UI*; notes on it live in
  `~/Projects/shared-resources/UI/refactoring-ui-notes.md`.
- **A phone has no hover, so every `:hover` rule sits inside `(hover: hover) and (pointer:
  fine)`,** and a test parses the stylesheet to hold it there. Ungated, a phone fakes a hover
  on the first tap and keeps it until the next one lands elsewhere: a hall chip switched off kept
  its dark border. What a phone gets instead is `:active` -- every button scales to .97 when
  pressed, using the `scale` property so it composes with a transform the element already has.
  iOS Safari only draws `:active` under a touchstart listener, which is why `app.js` registers an
  empty passive one. The browser's own grey tap flash is off for the whole page.
- **`theme-color` is the page's `--bg`,** one tag per OS scheme in `index.html`, held to the
  stylesheet by a test. `syncThemeColor()` repaints both when the theme is picked by hand.
- **On a phone `.top` is `display: contents`.** That is what lets `.bar` (day and meal) stick to
  the page while the name row scrolls away: a sticky element only sticks inside its parent's
  box, and the wrapper is exactly as tall as the bar. On a desktop the whole `.top` is sticky.
- **`.board` sets `overflow-x: auto`, which makes `overflow-y` compute to `auto`.** That makes it
  the scroll container for `position: sticky`, so a sticky column header would anchor to the
  board rather than to the page and never stick at all. That is why the hall row that stays
  visible is `.pinned`, a `position: fixed` strip drawn over the board by `syncPins()` and laid
  on the columns' own measured rects — an overlay, like the tour's ring, so the board's layout
  and the subgrid rows are untouched by it. It carries only the name and the logo: the hours,
  the concept line and the counts are read once at the top and not again.
  The same scroller clips anything past the first and last column, so `.board` carries a
  negative margin and matching padding of `--bleed`: that is the room a special's panel reaches
  out into. Change one and the other.
- **A mouse crosses the board with the `.pager` buttons, not the scrollbar.** A wheel only goes
  down and the board's scrollbar is under its last row, so with more halls up than the window
  holds a mouse had no way across short of the bottom of the menu. `syncPagers()` lays a button
  on each cut edge, held mid-window below the top bar, only while there is a hall that way; a
  click steps to the next column start. They must never appear on a phone, which has no room
  for them: CSS shows them only on `(hover: hover) and (pointer: fine)` *and* above the 720 px
  phone layout, two locks so that either one alone keeps them off.
- **`.board` is the only thing allowed to be wider than `--page`.** `<main>` spans the window and
  hands the cap back to `.notices`; the masthead, the title, the chips and the footer keep
  `--page` and do not move, whatever is selected — controls that shift under the cursor when you
  pick a hall are worse than a board you have to scroll, which is why `render()` writes `--cols`
  onto the board and nowhere near the root. `100%` inside `.board` therefore means the window less
  the gutters, which is what `<main>` spanning the window buys: the ceiling is deliberately not
  `100vw`, which counts the scrollbar and would push the whole page sideways.
- **Four column widths, and they answer different questions.** `--col-max` is what a column
  *asks* for when there is room, so `--want` (N of them) is how far the board grows on a wide
  screen. The other three are bounds, and two of them are derived from `--limit` rather than
  written down, so they are what N halls really measure on *this* screen rather than on an
  imaginary one:
  - `--col-cap`, the width **three** halls have side by side, is the most a column may ever be.
    `--full` (N of them) is what holds one or two halls to the size three of them have instead of
    blowing a single photograph up to the width of the page.
  - `--col-floor`, the width **five** halls have side by side, is the least it may ever be. A
    sixth hall is laid out after the fifth at that same width and the board scrolls, rather than
    every column giving up a few pixels to it. It is the min of the `minmax()`, so the tracks
    overflow `--width` and the scroller takes over, which is how `--col-min` behaved before it.
  - `--col-min` is the last word under both, for a window too narrow for the arithmetic to mean
    anything. It is the one number of the four that is a judgement rather than a derivation.

  `--width` clamps `--want` between `min(--limit, --full)` and the window, and `--want` is itself
  held under `--full`, so "never wider than three of them" holds outright and not just while
  `--col-max` happens to be the smaller number.
- **A board narrower than the page starts on the page's left edge; a wider one centres on the
  window.** `min()` over the two offsets picks between them with no branch, and they agree at
  three halls. Centring a short board instead would leave the title and the chips above it
  hanging off a left edge of their own, which reads as a bug — it was built that way once.
- **The columns are in chip order, not in click order.** The board reads `state.halls` straight
  through, so `hallOrder()` keeps that list sorted by `DATA.halls` — on the way in from storage
  and again on every toggle — and a hall picked last slots in where its chip sits rather than
  appearing on the right of the board. Filtering against `DATA.halls` is also what drops a stored
  id the build no longer publishes, which `render()` would otherwise crash on.
- **A dish's ingredients are behind its picture.** Clicking the picture opens the lightbox,
  which carries the allergens again, the ingredients, the shared-equipment line and the report
  link; the card keeps only the allergens. The lightbox repeats them because the shared-equipment
  line, listed without them, reads as the whole story. The card's own "Ingredients" toggle is drawn
  only where there is no picture to open -- a dish not drawn yet, pictures switched off, an item at
  a counter -- because it was the same text twice. Something the toggle says, the lightbox has to
  say too.
- **A dish card leads with its picture,** so the pictures in one row start level across the halls
  however many lines the names above them would have taken. `dishCard()` appends the thumb before
  the name block.
- **The halls share one set of grid rows, so a card's height is not its own.** `.board` declares
  the rows and every `.column` is a `subgrid` spanning them: row 1 is every hall's header, row N
  every hall's Nth card. Three places have to agree. `render()` sets `--rows` from the deepest
  column; `column()` gives the standing counters a `grid-row` ending at `-1`, so an expanded list
  of counters spends the rows a short column was not using instead of inflating a row of dish
  cards; and `dishCard()` appends the badge row and the card body *even when they are empty*,
  because the stylesheet reserves a badge row and an allergen line there. That reserve is what
  makes the cards equal in the first place — the subgrid only catches the leftovers, a name or an
  allergen list that runs long.
- **`<img width/height>` defeats `aspect-ratio`** unless `height: auto` is also set. The
  attributes are load-bearing for layout reservation, so keep both.
- **The logos are cut off a printed map, so each one arrives on its own patch of white paper.**
  Invisible on a light card; on a dark one it would read as a bright rectangle stuck to the
  header, so dark mode turns the accident into a deliberate plate — padded, rounded, and pulled
  back out with a negative margin so it does not move the name below it.
- **User-visible English lives in the `UI` table in `web/app.js`, not in the DOM calls.** Both
  languages are written side by side there so a new string cannot ship in one language only. The
  English in `web/index.html` is just what the page says before the script runs; `renderChrome()`
  rewrites all of it.
- **Chinese mode adds a dish name, it does not replace one.** The English line under it is what
  you match against the sign at the counter, so it is styled to stay readable and keeps the Latin
  face — a CJK font's Latin glyphs are conspicuously wider right under a Chinese name. Hall names
  stay English in both languages.
- **The type is Stanford's own: Source Serif 4 for names and headings, Source Sans 3 for
  everything else,** from Google Fonts, with platform fallbacks so the page still reads offline.
  In Chinese the serif roles take the CJK sans rather than a Song face, which is faint at these
  sizes; `html:lang(zh)` rules put the CJK stack first and hand the English-only lines back to
  the Latin face.

## Deployment

Live at **https://stanford-dining.neilmin.com** (Porkbun CNAME → `neilmin.github.io`, Pages
source: GitHub Actions).

- `draw.yml` — after each `refresh.yml` run, or by hand (the `dry_run` input hands the result
  back as an artifact instead of committing it). A `plan` job counts the queue, `draw` runs one job per
  machine, `collect` merges and pushes, retrying from the new main if a scrape landed first.
- `refresh.yml` — hourly cron, or by hand. Scrapes, commits `data/` and `config/halls.json`, then
  **calls** `pages.yml`. It calls rather than relies on its own push, because a push made with
  `GITHUB_TOKEN` does not fire `on: push`.
- `pages.yml` — builds and deploys, on push or when called. It checks out `main` **by name**: a
  called workflow otherwise checks out the commit that started the run, which predates the
  refresh commit.
- `ENABLE_PAGES="false"` is the kill switch; unset means publish.
- `bsdm/build.py` writes `CNAME` into the artifact. It cannot *set* the custom domain on an
  Actions-sourced site — that is a one-time setting — but it stops a deploy without it from
  clearing the setting.

`site/` is build output and is not committed. `data/` is, including images: `draw.yml` draws
new dishes after each scrape with RealVisXL on free runners and commits what the judge passes;
the laptop draws with the same model, and `gen_images.py --audit` judges the pictures drawn
before there was a judge. A dish shows a placeholder icon until a picture of it passes. `data/logos/` and `data/specials/` are committed for the same reason — the
logos because cutting them needs a hand-verified config, the posters because they are an archive
of something the source deletes. CI *does* fetch new posters, because `git add data/` picks them
up; it never re-cuts logos.
