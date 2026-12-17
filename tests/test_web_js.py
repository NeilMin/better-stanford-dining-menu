"""The half of the project that runs in the browser.

Two tokenizers split the same ingredient string: bsdm/zh.py decides which terms
to send for translation, web/app.js splits it again to reassemble the list in
Chinese. They have to agree exactly. When they do not, the page asks the table
for a term that was never offered, and the failure shows up as one stray
English word in the middle of a Chinese sentence -- not as an error anywhere.
"""

from __future__ import annotations

import json

import pytest

from bsdm import zh as zhlib

from jsbridge import NODE, call

pytestmark = [pytest.mark.node,
              pytest.mark.skipif(NODE is None, reason="needs node to run web/app.js")]

# Real ingredient strings, including the ones that are not well-formed. R&DE
# emits a few that open a parenthesis and never close it, and one that closes a
# bracket it never opened, which is why neither side parses a tree.
INGREDIENTS = [
    "steel cut oats",
    "rice, beans (black), corn",
    "cheese sauce (cheddar cheese (milk, cultures), cream), macaroni",
    "chicken breast, canola/olive oil blend, salt",
    "**No onion, no garlic** tofu, rice",
    "cheese sauce (cheddar, milk",
    "rice] beans",
    "  SEA   SALT  ,  Water ",
    "",
    "tomato sauce (tomato, basil), [organic] spinach",
]


def js_terms(strings, tmp_path):
    """What app.js would look up, for each string: its ZH_TERMS keys in order."""
    return call(
        ["ZH_PUNCT", "zhIngredients"],
        "return INPUT.map((text) => { LOOKED_UP.length = 0; zhIngredients(text); "
        "return LOOKED_UP.slice(); });",
        payload=strings,
        prelude=("const LOOKED_UP = [];\n"
                 "const ZH_TERMS = { get: (k) => { LOOKED_UP.push(k); return undefined; } };"),
        tmp_path=tmp_path,
    )


class TestTokenizerMirror:
    def test_both_sides_split_the_same_string_the_same_way(self, tmp_path):
        """Same separators, same key: whitespace collapsed, lowercased."""
        assert js_terms(INGREDIENTS, tmp_path) == [zhlib.terms_in(s) for s in INGREDIENTS]

    def test_the_page_only_ever_asks_for_a_key_python_offered(self, tmp_path):
        """The asymmetry that matters. A term the browser splits out but Python
        never sent for translation is a hole the table can never fill."""
        for text, looked_up in zip(INGREDIENTS, js_terms(INGREDIENTS, tmp_path)):
            assert set(looked_up) <= set(zhlib.terms_in(text)), text


class TestChineseReassembly:
    def render(self, text, table, tmp_path):
        return call(
            ["ZH_PUNCT", "zhIngredients"],
            "return zhIngredients(INPUT);",
            payload=text,
            prelude=f"const ZH_TERMS = new Map(Object.entries({json.dumps(table)}));",
            tmp_path=tmp_path,
        )

    def test_the_list_comes_back_with_chinese_punctuation(self, tmp_path):
        table = {"rice": "米饭", "beans": "豆子", "black": "黑色"}
        got = self.render("rice, beans (black)", table, tmp_path)
        assert got == "米饭、豆子（黑色）"

    def test_a_bracket_is_rendered_as_a_parenthesis(self, tmp_path):
        got = self.render("rice [black]", {"rice": "米饭", "black": "黑色"},
                          tmp_path)
        assert got == "米饭（黑色）"

    def test_an_untranslated_term_keeps_its_english(self, tmp_path):
        """One stray English word in a Chinese list, rather than a hole in it."""
        got = self.render("rice, tamarind paste", {"rice": "米饭"}, tmp_path)
        assert got == "米饭、tamarind paste"

    def test_the_lookup_is_case_and_whitespace_insensitive(self, tmp_path):
        got = self.render("  SEA   SALT ", {"sea salt": "海盐"}, tmp_path)
        assert got == "海盐"


class TestPureHelpers:
    def test_hours_read_the_way_each_language_writes_them(self, tmp_path):
        got = call(["fmtTime"], "return INPUT.map((t) => fmtTime(t));",
                   payload=["07:30", "11:00", "17:00", "12:00", "20:30", "00:00"],
                   prelude="const state = { lang: 'en' };", tmp_path=tmp_path)
        assert got == ["7:30am", "11am", "5pm", "12pm", "8:30pm", "12am"]

    def test_chinese_keeps_the_twenty_four_hour_clock(self, tmp_path):
        """Which "17:00" already is."""
        got = call(["fmtTime"], "return INPUT.map((t) => fmtTime(t));",
                   payload=["07:30", "17:00"],
                   prelude="const state = { lang: 'zh' };", tmp_path=tmp_path)
        assert got == ["7:30", "17:00"]

    def test_timing_buckets_break_where_google_grades_lcp(self, tmp_path):
        """2.5 s is the edge of good and 4 s the edge of poor, so a report split
        by bucket reads as Google's grades without a calculation."""
        got = call(["timingBucket"], "return INPUT.map((ms) => timingBucket(ms));",
                   payload=[None, 0, 999, 1000, 2499, 2500, 3999, 4000, 5999, 6000, 30000],
                   tmp_path=tmp_path)
        assert got == ["n/a", "<1s", "<1s", "1-2.5s", "1-2.5s", "2.5-4s", "2.5-4s",
                       "4-6s", "4-6s", "6s+", "6s+"]

    def test_a_wordmark_gives_up_height_where_a_roundel_does_not(self, tmp_path):
        """The logos run from Branner's roundel to Lakeside's 5:1 wordmark. One
        height for all of them makes the wordmarks run long."""
        got = call(["LOGO", "logoSize"], "return INPUT.map((r) => logoSize(r));",
                   payload=[0.75, 1.0, 5.0], tmp_path=tmp_path)
        roundel, square, wordmark = got
        assert roundel[1] >= square[1] >= wordmark[1], "taller shapes keep more height"
        assert all(w <= 80 and h <= 36 for w, h in got), "nothing pushes into the name"

    def test_the_first_visit_opens_in_the_browsers_language(self, tmp_path):
        """Chinese for a browser that asks for Chinese first, English for every
        other answer -- including a browser that asks for a language the page
        does not speak, and one that offers English ahead of Chinese."""
        got = call(["preferredLang"],
                   "return INPUT.map((asked) => { navigator = { languages: asked, "
                   "language: asked[0] }; return preferredLang(); });",
                   payload=[["zh-CN", "en-US"],
                            ["zh-Hans"],
                            ["ZH"],
                            ["en-US", "zh-CN"],
                            ["fr-FR"],
                            [],
                            [None]],
                   prelude="let navigator;\nconst UI = { en: {}, zh: {} };",
                   tmp_path=tmp_path)
        assert got == ["zh", "zh", "zh", "en", "en", "en", "en"]

    def test_the_pinned_hall_row_shows_only_while_a_board_is_under_it(self, tmp_path):
        """It stands in for the headers, so it appears when they have gone under
        the top bar -- and goes again at the bottom, where a strip left hanging
        over the footer would be naming columns that are no longer on screen."""
        got = call(["pinsFit"], "return INPUT.map((a) => pinsFit(...a));",
                   # line, strip height, where the headers end, where the board does
                   payload=[[56, 48, 300, 4000],
                            [56, 48, 56, 4000],
                            [56, 48, -900, 104],
                            [56, 48, -900, 90]],
                   tmp_path=tmp_path)
        assert got == [False, True, True, False]

    def test_the_columns_come_out_in_the_order_the_chips_are_in(self, tmp_path):
        """The board reads state.halls straight through, so the order the halls
        are picked in must not be the order they are laid out in: a click order
        puts a hall picked last on the right of the board while its chip sits
        on the left. Unknown ids drop out on the way."""
        got = call(["hallOrder"], "return INPUT.map((ids) => hallOrder(ids));",
                   payload=[["wilbur", "arrillaga"],
                            ["arrillaga", "wilbur"],
                            ["wilbur", "gone", "branner"],
                            []],
                   prelude="const DATA = { halls: [{ id: 'arrillaga' }, { id: 'branner' }, "
                           "{ id: 'wilbur' }] };",
                   tmp_path=tmp_path)
        assert got == [["arrillaga", "wilbur"],
                       ["arrillaga", "wilbur"],
                       ["branner", "wilbur"],
                       []]

    def test_a_dish_matches_a_diet_only_by_carrying_every_tag(self, tmp_path):
        got = call(["matchesDiet"], "return INPUT.map((tags) => matchesDiet({ tags }));",
                   payload=[["vegan", "halal"], ["vegan"], []],
                   prelude="const state = { diet: ['vegan', 'halal'] };", tmp_path=tmp_path)
        assert got == [True, False, False]

    def test_vegetarian_filter_includes_vegan_dishes(self, tmp_path):
        """Vegan is a strict subset of vegetarian: every vegan dish is vegetarian."""
        got = call(["matchesDiet"], "return INPUT.map((tags) => matchesDiet({ tags }));",
                   payload=[["vegan"], ["vegetarian"], ["halal"], []],
                   prelude="const state = { diet: ['vegetarian'] };", tmp_path=tmp_path)
        assert got == [True, True, False, False]

    def test_vegan_filter_does_not_match_non_vegan_vegetarian(self, tmp_path):
        """A vegan cannot eat non-vegan vegetarian food (e.g. eggs/dairy)."""
        got = call(["matchesDiet"], "return INPUT.map((tags) => matchesDiet({ tags }));",
                   payload=[["vegan"], ["vegetarian"], []],
                   prelude="const state = { diet: ['vegan'] };", tmp_path=tmp_path)
        assert got == [True, False, False]

    def test_vegetarian_and_vegan_both_in_diet_matches_vegan(self, tmp_path):
        """If both tags are somehow selected, vegan dishes satisfy both requirements."""
        got = call(["matchesDiet"], "return INPUT.map((tags) => matchesDiet({ tags }));",
                   payload=[["vegan"], ["vegetarian"], []],
                   prelude="const state = { diet: ['vegetarian', 'vegan'] };", tmp_path=tmp_path)
        assert got == [True, False, False]

    def test_vegetarian_with_halal_matches_vegan_halal(self, tmp_path):
        got = call(["matchesDiet"], "return INPUT.map((tags) => matchesDiet({ tags }));",
                   payload=[["vegan", "halal"], ["vegetarian", "halal"], ["vegan"], ["halal"]],
                   prelude="const state = { diet: ['vegetarian', 'halal'] };", tmp_path=tmp_path)
        assert got == [True, True, False, False]

    def test_station_group_matches_diet_and_filters_subitems(self, tmp_path):
        prelude = "const state = { diet: ['vegetarian'] };"
        code = """
        const group = {
            isStationGroup: true,
            items: [
                { id: '1', tags: ['vegan'] },
                { id: '2', tags: ['poultry'] },
                { id: '3', tags: ['vegetarian'] },
            ],
        };
        const matched = matchesDiet(group);
        return { matched, matchingCount: group.matchingItems.length, matchingIds: group.matchingItems.map(i => i.id) };
        """
        got = call(["matchesDiet"], code, prelude=prelude, tmp_path=tmp_path)
        assert got == {"matched": True, "matchingCount": 2, "matchingIds": ["1", "3"]}

    def test_missing_tags_does_not_crash(self, tmp_path):
        got = call(["matchesDiet"], "return matchesDiet(INPUT);",
                   payload={},
                   prelude="const state = { diet: ['vegetarian'] };", tmp_path=tmp_path)
        assert got is False

    def test_open_soon_and_shut_are_read_off_the_viewers_clock(self, tmp_path):
        """A tab left open overnight must not keep calling yesterday "Today",
        so the comparison is against the browser's own time, not build time."""
        prelude = ("const TODAY = '2026-09-17'; const YESTERDAY = '2026-09-16';\n"
                   "Date = class extends Date { constructor() { super('2026-09-17T17:30'); } };")
        got = call(["serviceStatus"],
                   "return INPUT.map(([d, s]) => serviceStatus(d, s));",
                   payload=[["2026-09-17", ["17:00", "20:00"]],
                            ["2026-09-17", ["18:30", "20:00"]],
                            ["2026-09-17", ["07:30", "10:00"]],
                            ["2026-09-18", ["17:00", "20:00"]],
                            ["2026-09-17", None]],
                   prelude=prelude, tmp_path=tmp_path)
        assert got == ["open", "soon", "shut", None, None]

    def test_a_late_night_is_open_past_midnight_only_as_last_nights(self, tmp_path):
        """21:00-02:00 belongs to the evening it opens on. At 01:30 the service
        that is open is yesterday's; today's has not started, and may not run
        at all -- Arrillaga Nights does not open on a Monday."""
        span = ["21:00", "02:00"]
        cases = [["2026-09-17T22:30", "2026-09-17"], ["2026-09-17T20:00", "2026-09-17"],
                 ["2026-09-17T15:00", "2026-09-17"], ["2026-09-17T01:30", "2026-09-17"],
                 ["2026-09-17T01:30", "2026-09-16"], ["2026-09-17T03:00", "2026-09-16"],
                 ["2026-09-17T22:30", "2026-09-16"]]
        got = call(["serviceStatus"],
                   "return INPUT.map(([now, d]) => { NOW = now; return serviceStatus(d, SPAN); });",
                   payload=cases,
                   prelude=("const TODAY = '2026-09-17'; const YESTERDAY = '2026-09-16';\n"
                            f"const SPAN = {json.dumps(span)}; let NOW;\n"
                            "Date = class extends Date { constructor() { super(NOW); } };"),
                   tmp_path=tmp_path)
        assert got == ["open", "soon", "shut", "shut", "open", None, None]

    def test_hall_logo_dynamic_late_night(self, tmp_path):
        prelude = """
        const PAGE = { root: '/' };
        let state = { meal: 'Dinner' };
        function el(tag, attrs, children) {
          const e = { tag, attrs: attrs || {}, children: children || [], style: { setProperty: (k,v) => e[k]=v }, append: (c) => e.children.push(c) };
          return e;
        }
        """
        got = call(["LOGO", "hallLogo", "logoSize"], """
        const arrillaga = {
            logo: { file: 'arrillaga.webp', w: 102, h: 36 },
            late_night_logo: { file: 'arrillaga_late_night.webp', w: 78, h: 36 }
        };
        state.meal = 'Dinner';
        const dinnerImg = hallLogo(arrillaga).children[0].attrs.src;
        state.meal = 'Late Night';
        const lateNightImg = hallLogo(arrillaga).children[0].attrs.src;
        return [dinnerImg, lateNightImg];
        """, prelude=prelude, tmp_path=tmp_path)
        assert got == ['/logo/arrillaga.webp', '/logo/arrillaga_late_night.webp']


    def test_empty_reason_distinguishes_closed_unserved_and_unreleased(self, tmp_path):
        """A hall with no menu items can be:
        1. Closed for the entire day (no scheduled hours at all on that date).
        2. Open that day, but not serving this meal (no hours for this meal).
        3. Scheduled to serve this meal (or date unknown), but with no dishes
           scraped (either unreleased menu or closed)."""
        prelude = """
        const TODAY = '2026-09-20';
        const TOMORROW = '2026-09-21';
        const state = { lang: 'en' };
        const locale = () => (state.lang === 'zh' ? 'zh-Hans' : 'en-US');
        const DATA = {
          hours: {
            '2026-09-20': {
              'arrillaga': { 'Lunch': ['09:00', '13:30'], 'Dinner': ['17:00', '20:00'] },
            },
            '2026-09-21': {
              'arrillaga': { 'Breakfast': ['07:30', '10:00'], 'Lunch': ['11:00', '15:00'], 'Dinner': ['17:00', '20:30'] },
              'gerhardcasper': { 'Lunch': ['11:00', '13:30'], 'Dinner': ['17:00', '20:00'] },
              'branner': { 'Dinner': ['17:00', '19:00'] },
            },
            '2026-09-22': {
              'arrillaga': { 'Dinner': ['17:00', '20:00'] },
            },
          },
        };
        """
        got_en = call(["MEAL_ZH", "UI", "t", "dayLabel", "emptyReason"],
                      "return INPUT.map(([d, h, m]) => emptyReason(d, h, m));",
                      payload=[
                          ["2026-09-20", "gerhardcasper", "Dinner"],
                          ["2026-09-20", "arrillaga", "Breakfast"],
                          ["2026-09-21", "branner", "Dinner"],
                          ["2026-09-22", "gerhardcasper", "Dinner"],
                          ["2026-09-25", "arrillaga", "Dinner"],
                      ],
                      prelude=prelude, tmp_path=tmp_path)
        assert got_en == [
            "Closed today.",
            "No breakfast service here today.",
            "Closed, or no menu released yet.",
            "Closed on Tue.",
            "Closed, or no menu released yet.",
        ]

        prelude_zh = prelude.replace("const state = { lang: 'en' };", "const state = { lang: 'zh' };")
        got_zh = call(["MEAL_ZH", "UI", "t", "dayLabel", "emptyReason"],
                      "return INPUT.map(([d, h, m]) => emptyReason(d, h, m));",
                      payload=[
                          ["2026-09-20", "gerhardcasper", "Dinner"],
                          ["2026-09-20", "arrillaga", "Breakfast"],
                          ["2026-09-21", "branner", "Dinner"],
                          ["2026-09-22", "gerhardcasper", "Dinner"],
                          ["2026-09-25", "arrillaga", "Dinner"],
                      ],
                      prelude=prelude_zh, tmp_path=tmp_path)
        assert got_zh == [
            "今天本食堂不营业。",
            "今天本食堂不供应早餐。",
            "不营业，或尚未发布菜单。",
            "周二本食堂不营业。",
            "不营业，或尚未发布菜单。",
        ]

    def test_dish_card_image_loading_and_fetchpriority(self, tmp_path):
        """Above-the-fold cards must not be lazy-loaded, and the LCP card gets high priority."""
        prelude = """
        const PROTEIN = {};
        const state = { photos: true, meal: 'Dinner' };
        const PAGE = { root: '' };
        const t = (k) => k;
        const zhName = (r) => null;
        const badgesFor = () => null;
        const detailsFor = () => [];
        const openLightbox = () => {};
        const el = (tag, props = {}, kids = []) => {
          const node = Object.assign({
            tag,
            attrs: {},
            children: [],
            setAttribute(k, v) { this.attrs[k] = v; },
            append(child) { if (child) this.children.push(child); },
            addEventListener() {},
          }, props);
          return node;
        };
        """
        code = """
        const rec = { name: 'Roast Chicken', image: 'chicken.webp', category: 'poultry' };
        const getThumb = (card) => card.children.find((c) => c.className === 'thumb');
        const cardLcp = dishCard(rec, false, false, true, true);
        const cardAbove = dishCard(rec, false, false, true, false);
        const cardLazy = dishCard(rec, false, false, false, false);

        return [
          getThumb(cardLcp),
          getThumb(cardAbove),
          getThumb(cardLazy),
        ].map((t) => ({ loading: t.loading, fetchpriority: t.attrs.fetchpriority, fetchPriority: t.fetchPriority }));
        """
        got = call(["dishCard"], code, prelude=prelude, tmp_path=tmp_path)
        assert got == [
            {"fetchpriority": "high", "fetchPriority": "high"},
            {},
            {"loading": "lazy"},
        ]


def test_the_script_keeps_the_title_the_build_wrote(tmp_path):
    """Google reads the title after the script has run, so it is app.js's
    English, not the <title> in the file, that a search result shows. The two
    drifting apart would quietly undo a title chosen for search."""
    from bsdm import build as buildlib

    got = call(["UI"], "return [UI.en.docTitle, UI.en.hallTitle('Branner Dining')];",
               tmp_path=tmp_path)
    assert got == [buildlib.HOME_TITLE, buildlib.hall_title("Branner Dining")]


def test_the_stored_preferences_key_is_versioned(tmp_path):
    """Bumped whenever the persisted shape changes. Stale localStorage once
    looked exactly like a scraper bug."""
    import re

    from jsbridge import APP_JS

    match = re.search(r'const STORE = "bsdm\.prefs\.v(\d+)"', APP_JS.read_text())
    assert match and int(match.group(1)) >= 1


def test_page_timing_keeps_the_names_ga_has_registered():
    """GA reads an event parameter only under the name it was registered with.
    Renaming one in app.js empties its report and raises no error anywhere."""
    import re

    from jsbridge import APP_JS

    src = APP_JS.read_text()
    assert 'trackEvent("page_timing", params)' in src
    for name in ("lcp_ms", "fcp_ms", "photo_ms", "lcp_bucket", "photo_bucket"):
        assert re.search(rf"\b{name}\b", src), name


def test_tour_stops_and_translations(tmp_path):
    """The first-visit tour has six stops, mirrored across languages.
    tourMeal must target #meals directly so the share button beside it in .group is not boxed in."""
    from jsbridge import APP_JS

    src = APP_JS.read_text()
    assert '{ key: "tourMeal", target: () => document.getElementById("meals") }' in src
    assert '{ key: "tourTheme", target: () => document.getElementById("theme") }' in src

    keys = call(
        ["UI"],
        "return [Object.keys(UI.en).filter((k) => k.startsWith('tour')), "
        "        Object.keys(UI.zh).filter((k) => k.startsWith('tour'))];",
        tmp_path=tmp_path,
    )
    expected = ["tourDay", "tourMeal", "tourHalls", "tourShare", "tourLang", "tourTheme", "tourNext", "tourDone", "tourSkip"]
    assert keys[0] == expected
    assert keys[1] == expected


def test_late_night_tip_translations(tmp_path):
    """The Late Night feature notice has translated titles and actions in both UI.en and UI.zh."""
    res = call(
        ["UI"],
        "return [UI.en.lateNightTip, UI.zh.lateNightTip, UI.en.lateNightTipAction, UI.zh.lateNightTipAction];",
        tmp_path=tmp_path,
    )
    en_tip, zh_tip, en_act, zh_act = res
    assert len(en_tip) == 2 and en_tip[0] and en_tip[1]
    assert len(zh_tip) == 2 and zh_tip[0] and zh_tip[1]
    assert en_act and zh_act


def test_late_night_tip_seen_storage():
    from jsbridge import APP_JS
    src = APP_JS.read_text()
    assert 'const LATE_NIGHT_TIP_SEEN = "bsdm.tip.late_night.v1";' in src
    assert 'localStorage.getItem(LATE_NIGHT_TIP_SEEN)' in src
    assert 'localStorage.setItem(LATE_NIGHT_TIP_SEEN, "1")' in src
    assert '...(m === "Late Night" && { id: "meal-late-night" })' in src
    assert "target.disabled" in src, "no tip over a chip that cannot be pressed"


def test_tool_lang_on_phone_zeros_gap():
    """On phone, .tool-lang hides the text node (font-size: 0) and shows ::after.
    It must set gap: 0 so flex gap doesn't insert an asymmetrical 8px space on the left."""
    import re
    from jsbridge import APP_JS

    css = (APP_JS.parent / "app.css").read_text()
    match = re.search(r"\.tool-lang\s*\{([^}]+)\}", css)
    assert match, "found .tool-lang rule"
    rule = match.group(1)
    assert "gap: 0" in rule


def test_the_hall_pager_never_shows_on_a_phone():
    """The buttons that step the board a hall sideways are for a mouse. A phone
    has no room for them and swipes instead, so the one rule that shows them
    must ask for a fine pointer *and* a window wider than the phone layout --
    either lock alone keeps them off."""
    import re

    from jsbridge import APP_JS

    css = (APP_JS.parent / "app.css").read_text()
    shown = re.findall(r"@media ([^{]*)\{\s*\.pager \{ display: grid; \}", css)
    assert len(shown) == 1
    assert "(pointer: fine)" in shown[0] and "(min-width: 721px)" in shown[0]
    # ...and that the default it overrides is hidden.
    base = re.search(r"\n\.pager \{(.*?)\n\}", css, re.S)
    assert base and "display: none;" in base.group(1)
    assert "max-width: 720px" in css


def _css_rules(css: str):
    """Every style rule in a stylesheet, as (selector, the at-rules around it).

    Enough of a parser for app.css, which keeps braces and semicolons out of its
    strings: comments go first, then each `{` opens a block named by whatever
    came since the last `{`, `}` or `;`."""
    import re

    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules, stack, start = [], [], 0
    for i, ch in enumerate(css):
        if ch == "{":
            prelude = css[start:i].strip()
            if not prelude.startswith("@"):
                rules.append((prelude, [p for p in stack if p.startswith("@")]))
            stack.append(prelude)
            start = i + 1
        elif ch == "}":
            stack.pop()
            start = i + 1
        elif ch == ";":
            start = i + 1
    assert not stack, "unbalanced braces in app.css"
    return rules


def test_hover_styles_reach_only_a_pointer_that_can_hover():
    """A phone has no hover, so it fakes one on the first tap and keeps it until
    the next tap lands somewhere else: a hall chip switched off kept its dark
    border, the "show all" button its grey. Every :hover rule therefore sits
    inside a query that asks for a pointer that can hover, precisely."""
    from jsbridge import APP_JS

    rules = _css_rules((APP_JS.parent / "app.css").read_text())
    hover = [(sel, at) for sel, at in rules if ":hover" in sel]
    assert hover, "the parser found no :hover rules at all"
    loose = [sel for sel, at in hover
             if not any("(hover: hover)" in a and "(pointer: fine)" in a for a in at)]
    assert loose == []


def test_every_font_size_is_on_the_type_scale():
    """The scale is written once, in a comment on :root, and every size in the
    stylesheet is one of its steps. It replaced nineteen sizes, half-pixels among
    them, that nobody could have said the reason for."""
    import re

    from jsbridge import APP_JS

    css = (APP_JS.parent / "app.css").read_text()
    scale = re.search(r"type scale:([\d ]+)\n", css)
    assert scale, "the scale is declared on :root"
    steps = {float(n) for n in scale.group(1).split()}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    used = [float(n) for n in re.findall(r"font-size:\s*([\d.]+)px", css)]
    used += [float(n) for n in re.findall(r"\bfont:[^;]*?\s([\d.]+)px", css)]
    assert len(used) > 20, "the patterns stopped matching the stylesheet"
    # 0 is not a size: it is how an icon-only button hides its label.
    assert sorted({n for n in used if n} - steps) == []


def test_every_spacing_is_on_the_spacing_scale():
    """Padding, margin and gap are steps of one scale, the book's, written on
    :root next to the type scale. Under 4px is a nudge or a hairline, which no
    scale has a step for."""
    import re

    from jsbridge import APP_JS

    css = (APP_JS.parent / "app.css").read_text()
    scale = re.search(r"spacing scale:([\d ]+)\n", css)
    assert scale, "the scale is declared on :root"
    steps = {float(n) for n in scale.group(1).split()}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    values = re.findall(r"(?<![-\w])(?:padding|margin|gap|row-gap|column-gap)(?:-[a-z]+)*\s*:([^;}]+)", css)
    values += re.findall(r"--(?:gutter|bleed):([^;}]+)", css)
    used = [abs(float(n)) for v in values for n in re.findall(r"(-?[\d.]+)px", v)]
    assert len(used) > 100, "the patterns stopped matching the stylesheet"
    assert sorted({n for n in used if n >= 4} - steps) == []


def test_every_radius_is_on_the_radius_scale():
    """Corners are steps of a scale too, written on :root beside the other two.
    A circle is 50% and the brand mark keeps the favicon's own 25%; anything in
    pixels is a step. There were ten radii before, 5, 11, 14 and 15 among them."""
    import re

    from jsbridge import APP_JS

    css = (APP_JS.parent / "app.css").read_text()
    scale = re.search(r"radius scale:([\d ]+)\n", css)
    assert scale, "the scale is declared on :root"
    steps = {float(n) for n in scale.group(1).split()}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    values = re.findall(r"(?:border-radius|--radius):([^;}]+)", css)
    used = [float(n) for v in values for n in re.findall(r"([\d.]+)px", v)]
    assert len(used) > 10, "the patterns stopped matching the stylesheet"
    assert sorted(set(used) - steps) == []


def test_the_status_bar_is_painted_with_the_page_background():
    """theme-color is what a phone paints its status bar and browser chrome. It
    is the page's own --bg in each scheme; anything else reads as a strip of
    some other page stuck above this one."""
    import re

    from jsbridge import APP_JS

    css = (APP_JS.parent / "app.css").read_text()
    html = (APP_JS.parent / "index.html").read_text()
    light, dark = re.search(r"--bg: light-dark\((#\w+), (#\w+)\)", css).groups()
    metas = re.findall(r'<meta name="theme-color" media="\(prefers-color-scheme: (\w+)\)" '
                       r'content="(#\w+)">', html)
    assert {k: v.upper() for k, v in metas} == {"light": light.upper(), "dark": dark.upper()}


LINK_PRELUDE = (
    "const MEALS = ['Breakfast', 'Lunch', 'Dinner'];\n"
    "const DATA = { window: ['2026-09-24', '2026-09-25'], "
    "halls: [{ id: 'arrillaga' }, { id: 'florencemoore' }, { id: 'wilbur' }] };"
)


class TestSharedLinks:
    """A link carries the day, the meal and the halls it was sent from, and a
    reader who opens one is shown that view without it becoming theirs."""

    def test_a_link_opens_on_the_view_it_was_sent_from(self, tmp_path):
        """And nothing else: filters, language and theme are the reader's own."""
        link, view = call(["hallOrder", "mealSlug", "readLink", "linkFor"],
                          "const link = linkFor(INPUT); return [link, readLink(link)];",
                          payload={"date": "2026-09-25", "meal": "Lunch",
                                   "halls": ["arrillaga", "wilbur"],
                                   "diet": ["vegan"], "lang": "zh", "theme": "dark"},
                          prelude=LINK_PRELUDE, tmp_path=tmp_path)
        assert link == "?d=2026-09-25&m=lunch&h=arrillaga,wilbur", "short enough to read in a chat"
        assert view == {"date": "2026-09-25", "meal": "Lunch", "halls": ["arrillaga", "wilbur"]}

    def test_a_late_night_link_has_no_space_in_it(self, tmp_path):
        """A chat app ends a link at the first space: `m=late night` arrived as
        `m=late`, with the halls cut off after it."""
        prelude = LINK_PRELUDE.replace("'Dinner']", "'Dinner', 'Late Night']")
        link, views = call(["hallOrder", "mealSlug", "readLink", "linkFor"],
                           "return [linkFor(INPUT), "
                           "['?m=late-night', '?m=late%20night', '?m=Late+Night', '?m=late'].map(readLink)];",
                           payload={"date": "2026-09-25", "meal": "Late Night", "halls": ["arrillaga"]},
                           prelude=prelude, tmp_path=tmp_path)
        assert link == "?d=2026-09-25&m=late-night&h=arrillaga"
        assert views == [{"meal": "Late Night"}] * 3 + [{}]

    def test_what_the_page_cannot_show_is_dropped(self, tmp_path):
        """A day that has left the window falls back to today rather than to an
        empty board; a hall the build no longer publishes would crash render()."""
        got = call(["hallOrder", "mealSlug", "readLink"], "return INPUT.map((q) => readLink(q));",
                   payload=["?d=2026-09-01&m=dinner&h=wilbur",
                            "?d=2026-09-24&m=brunch&h=gone",
                            "?m=DINNER&h=wilbur,arrillaga,wilbur",
                            "?utm_source=wechat",
                            "?d=2026-09-25&m=lunch&h=wilbur&utm_source=share&utm_medium=link",
                            ""],
                   prelude=LINK_PRELUDE, tmp_path=tmp_path)
        assert got == [{"meal": "Dinner", "halls": ["wilbur"]},
                       {"date": "2026-09-24"},
                       {"meal": "Dinner", "halls": ["arrillaga", "wilbur"]},
                       {},
                       {"date": "2026-09-25", "meal": "Lunch", "halls": ["wilbur"]},
                       {}]

    def test_a_friends_link_does_not_overwrite_your_halls(self, tmp_path):
        """What a link put on screen is written back as what you had until you
        touch the hall chips yourself. The date and the meal are never kept,
        and neither is a selection that is only the defaults."""
        got = call(["hallOrder", "save"],
                   "return INPUT.map(([keys, halls]) => { borrowed.clear(); "
                   "keys.forEach((k) => borrowed.add(k)); state.halls = halls; "
                   "save(); return SAVED.prefs; });",
                   payload=[[["halls"], ["wilbur"]],
                            [[], ["wilbur"]],
                            [[], ["arrillaga", "wilbur"]]],
                   prelude=(
                       LINK_PRELUDE + "\nDATA.defaults = { selected: ['arrillaga', 'wilbur'] };\n"
                       "const STORE = 'prefs'; const SAVED = {};\n"
                       "const localStorage = { setItem: (k, v) => { SAVED[k] = JSON.parse(v); } };\n"
                       "const state = { date: '2026-09-25', meal: 'Lunch', lang: 'zh' };\n"
                       "const own = { halls: ['arrillaga', 'florencemoore'] };\n"
                       "const borrowed = new Set();"),
                   tmp_path=tmp_path)
        assert got == [
            {"halls": ["arrillaga", "florencemoore"], "lang": "zh"},
            {"halls": ["wilbur"], "lang": "zh"},
            {"lang": "zh"},
        ]

    def test_an_untouched_v4_selection_follows_the_new_defaults(self, tmp_path):
        """v4 saved Arrillaga, Wilbur and FloMo for everyone who never picked a
        hall; that, and the meal it remembered, are dropped on the way to v5.
        A selection somebody made, and a v5 save, come through as they are."""
        got = call(["legacy", "load"],
                   "return INPUT.map((stores) => { STORED = stores; return load(); });",
                   payload=[{"bsdm.prefs.v4": {"halls": ["arrillaga", "wilbur", "florencemoore"],
                                               "meal": "Lunch", "date": "2026-09-01", "lang": "zh"}},
                            {"bsdm.prefs.v4": {"halls": ["lakeside"], "meal": "Lunch"}},
                            {"bsdm.prefs.v5": {"halls": ["wilbur"], "meal": "Lunch"},
                             "bsdm.prefs.v4": {"halls": ["lakeside"]}},
                            {}],
                   prelude=(
                       "const STORE = 'bsdm.prefs.v5'; let STORED = {};\n"
                       "const localStorage = { getItem: (k) => k in STORED ? JSON.stringify(STORED[k]) : null };\n"
                       "const fallback = { halls: ['arrillaga', 'lakeside', 'wilbur'], lang: 'en' };"),
                   tmp_path=tmp_path)
        assert got == [
            {"halls": ["arrillaga", "lakeside", "wilbur"], "lang": "zh"},
            {"halls": ["lakeside"], "lang": "en"},
            {"halls": ["wilbur"], "lang": "en"},
            {"halls": ["arrillaga", "lakeside", "wilbur"], "lang": "en"},
        ]


UPCOMING_PRELUDE = (
    "const MEALS = ['Breakfast', 'Lunch', 'Dinner'];\n"
    "const TODAY = '2026-10-15'; const TOMORROW = '2026-10-16'; const YESTERDAY = '2026-10-14';\n"
    "let NOW;\n"
    "Date = class extends Date { constructor() { super(NOW); } };\n"
    "const all = { Breakfast: {}, Lunch: {}, Dinner: {} };\n"
    "const DATA = {\n"
    "  window: ['2026-10-15', '2026-10-16'],\n"
    "  menus: { '2026-10-15': { arrillaga: all, wilbur: all, branner: { Lunch: {}, Dinner: {} } },\n"
    "           '2026-10-16': { arrillaga: all, wilbur: all, branner: { Lunch: {}, Dinner: {} } } },\n"
    "  hours: { '2026-10-15': {\n"
    "    arrillaga: { Breakfast: ['07:30', '10:00'], Lunch: ['11:00', '15:00'], Dinner: ['17:00', '20:30'] },\n"
    "    wilbur: { Breakfast: ['07:30', '09:00'], Lunch: ['11:00', '13:30'], Dinner: ['17:00', '20:00'] } } },\n"
    "};"
)


class TestOpeningMeal:
    """The page opens on the next meal the chosen halls are still serving,
    read off the viewer's clock, and on tomorrow once tonight's is over."""

    def _at(self, tmp_path, cases):
        return call(["hoursFor", "upcoming"],
                    "return INPUT.map(([now, halls]) => { NOW = now; return upcoming(halls); });",
                    payload=cases, prelude=UPCOMING_PRELUDE, tmp_path=tmp_path)

    def test_each_meal_holds_until_the_last_chosen_hall_stops_serving_it(self, tmp_path):
        got = self._at(tmp_path, [["2026-10-15T06:00", ["arrillaga", "wilbur"]],
                                  ["2026-10-15T09:30", ["arrillaga", "wilbur"]],
                                  ["2026-10-15T09:30", ["wilbur"]],
                                  ["2026-10-15T14:30", ["arrillaga", "wilbur"]],
                                  ["2026-10-15T14:30", ["wilbur"]],
                                  ["2026-10-15T20:15", ["arrillaga"]]])
        assert [g["meal"] for g in got] == ["Breakfast", "Breakfast", "Lunch",
                                           "Lunch", "Dinner", "Dinner"]
        assert {g["date"] for g in got} == {"2026-10-15"}

    def test_after_dinner_it_is_tomorrows_first_meal(self, tmp_path):
        """Branner serves no breakfast, so its first meal tomorrow is lunch."""
        got = self._at(tmp_path, [["2026-10-15T20:45", ["arrillaga", "wilbur"]],
                                  ["2026-10-15T23:30", ["branner"]]])
        assert got == [{"date": "2026-10-16", "meal": "Breakfast"},
                       {"date": "2026-10-16", "meal": "Lunch"}]

    def test_a_hall_with_no_hours_on_file_closes_at_the_usual_time(self, tmp_path):
        got = self._at(tmp_path, [["2026-10-15T09:45", ["branner"]],
                                  ["2026-10-15T14:15", ["branner"]]])
        assert got == [{"date": "2026-10-15", "meal": "Lunch"},
                       {"date": "2026-10-15", "meal": "Dinner"}]

    def test_a_day_nobody_serves_stays_today(self, tmp_path):
        """A break is for the board to explain, not a reason to skip ahead."""
        got = self._at(tmp_path, [["2026-10-15T12:00", ["stern"]]])
        assert got == [{"date": "2026-10-15", "meal": "Dinner"}]

    def test_late_night_after_dinner_and_last_nights_past_midnight(self, tmp_path):
        """After dinner it is tonight's late night. Past midnight it is last
        night's, while that is still open -- and breakfast when last night had
        none, never tonight's, which would show a hall as open that is shut."""
        prelude = """
        const MEALS = ['Breakfast', 'Lunch', 'Dinner', 'Late Night'];
        const TODAY = '2026-10-15'; const TOMORROW = '2026-10-16'; const YESTERDAY = '2026-10-14';
        let NOW;
        Date = class extends Date { constructor() { super(NOW); } };
        const meals = { Breakfast: {}, Lunch: {}, Dinner: {} };
        const late = { ...meals, 'Late Night': {} };
        const hours = { Breakfast: ['07:30', '10:00'], Lunch: ['11:00', '14:30'], Dinner: ['17:00', '20:30'] };
        const lateHours = { ...hours, 'Late Night': ['21:00', '02:00'] };
        const DATA = {
          window: ['2026-10-14', '2026-10-15', '2026-10-16'],
          menus: { '2026-10-14': { arrillaga: late, wilbur: meals },
                   '2026-10-15': { arrillaga: late, wilbur: meals },
                   '2026-10-16': { arrillaga: late, wilbur: meals } },
          hours: { '2026-10-14': { arrillaga: lateHours, wilbur: hours },
                   '2026-10-15': { arrillaga: lateHours, wilbur: hours } },
        };
        """
        got = call(["hoursFor", "upcoming"],
                   "return INPUT.map(([now, halls]) => { NOW = now; return upcoming(halls); });",
                   payload=[["2026-10-15T20:45", ["arrillaga"]],
                            ["2026-10-15T23:30", ["arrillaga", "wilbur"]],
                            ["2026-10-15T01:30", ["arrillaga"]],
                            ["2026-10-15T02:30", ["arrillaga"]],
                            ["2026-10-15T01:30", ["wilbur"]],
                            ["2026-10-15T20:45", ["wilbur"]]],
                   prelude=prelude, tmp_path=tmp_path)
        assert got == [{"date": "2026-10-15", "meal": "Late Night"},
                       {"date": "2026-10-15", "meal": "Late Night"},
                       {"date": "2026-10-14", "meal": "Late Night"},
                       {"date": "2026-10-15", "meal": "Breakfast"},
                       {"date": "2026-10-15", "meal": "Breakfast"},
                       {"date": "2026-10-16", "meal": "Breakfast"}]

    def test_no_late_night_last_night_means_breakfast_past_midnight(self, tmp_path):
        """Arrillaga Nights does not open on a Monday: at 1am on Tuesday the
        page must not open on Tuesday's late night as if it were on."""
        prelude = """
        const MEALS = ['Breakfast', 'Lunch', 'Dinner', 'Late Night'];
        const TODAY = '2026-10-13'; const TOMORROW = '2026-10-14'; const YESTERDAY = '2026-10-12';
        let NOW;
        Date = class extends Date { constructor() { super(NOW); } };
        const meals = { Breakfast: {}, Lunch: {}, Dinner: {} };
        const DATA = {
          window: ['2026-10-12', '2026-10-13'],
          menus: { '2026-10-12': { arrillaga: meals },
                   '2026-10-13': { arrillaga: { ...meals, 'Late Night': {} } } },
          hours: {},
        };
        """
        got = call(["hoursFor", "upcoming"],
                   "return INPUT.map(([now, halls]) => { NOW = now; return upcoming(halls); });",
                   payload=[["2026-10-13T01:00", ["arrillaga"]]],
                   prelude=prelude, tmp_path=tmp_path)
        assert got == [{"date": "2026-10-13", "meal": "Breakfast"}]

    def test_once_the_page_is_up_only_the_reader_moves_the_meal(self):
        """upcoming() picks the meal on arrival; after that a different day or
        different halls leave it alone, served or not, and the board says why
        it is empty. render() used to swap in the day's last meal, after the
        chips were drawn: Dinner stayed lit over Saturday's lunch, and stepping
        back to Friday brought Lunch along. So every assignment to state.meal
        is a meal the reader pressed: its chip, or the Late Night tip's button."""
        import re

        from jsbridge import APP_JS

        writes = re.findall(r"\bstate\.meal\s*=(?!=)\s*([^;]+);", APP_JS.read_text())
        assert sorted(writes) == ['"Late Night"', "m"]


class TestClosuresUI:
    """Campus-wide closures show a concise break greeting with the reopen date
    both on an all-closed week and on closed days before the reopening day."""

    def test_closure_message_formats_break_and_reopen_date(self, tmp_path):
        cases = [
            {"kind": "winter", "reopens": "2027-01-02"},
            {"kind": "winter"},
            {"kind": "break", "reopens": "2027-01-02"},
            None,
        ]
        got_en = call(
            ["UI", "t", "closureMessage"],
            "return INPUT.map((c) => closureMessage(c));",
            payload=cases,
            prelude="const state = { lang: 'en' };",
            tmp_path=tmp_path,
        )
        assert got_en == [
            {"greeting": "Happy Winter Break!", "body": "No dining halls are open until Jan 2."},
            {"greeting": "Happy Winter Break!", "body": "No dining halls are open."},
            {"greeting": None, "body": "No dining halls are open until Jan 2."},
            None,
        ]

        got_zh = call(
            ["UI", "t", "closureMessage"],
            "return INPUT.map((c) => closureMessage(c));",
            payload=cases,
            prelude="const state = { lang: 'zh' };",
            tmp_path=tmp_path,
        )
        assert got_zh == [
            {"greeting": "寒假愉快！", "body": "各食堂休息至 1月2日恢复供餐。"},
            {"greeting": "寒假愉快！", "body": "各食堂休息中。"},
            {"greeting": None, "body": "各食堂休息至 1月2日恢复供餐。"},
            None,
        ]

    def test_notice_renders_only_when_columns_exist_on_a_closed_day(self, tmp_path):
        prelude = """
        const state = { lang: 'en', meal: 'Dinner', date: '2026-12-30' };
        const DATA = {
          notices: {},
          closures: {
            '2026-12-30': { kind: 'winter', reopens: '2027-01-02' },
            '2027-01-01': { kind: 'winter', reopens: '2027-01-02' },
          },
        };
        const noticesNode = {
          children: [],
          replaceChildren(...kids) { this.children = kids; },
        };
        const document = { getElementById: (id) => (id === 'notices' ? noticesNode : null) };
        const el = (tag, props = {}, kids = []) => ({
          tag, ...props, dataset: {}, kids: [].concat(kids).filter((k) => k != null),
        });
        const noticesFor = () => [];
        const zhSpecial = () => null;
        """
        code = """
        const textOf = (k) => (k == null ? ''
          : typeof k === 'string' ? k
          : (k.textContent ?? (k.kids || []).map(textOf).join('')));
        const findClass = (node, cls) => {
          const out = [];
          const walk = (k) => {
            if (!k || typeof k === 'string') return;
            if ((k.className || '').split(/\\s+/).includes(cls)) out.push(k);
            for (const c of (k.kids || [])) walk(c);
          };
          walk(node);
          return out;
        };
        const snap = () => noticesNode.children.map((n) => ({
          cls: n.className,
          kind: n.dataset.kind || null,
          text: textOf(n),
          dates: findClass(n, 'break-date').map((d) => textOf(d)),
          waveLen: findClass(n, 'break-wave-char').length,
        }));
        renderNotices(new Map(), 0, 0);
        const fullWeekEmptyBoard = snap();
        state.date = '2026-12-30';
        renderNotices(new Map(), 0, 3);
        const closedDayWithColumns = snap();
        state.lang = 'zh';
        renderNotices(new Map(), 0, 3);
        const closedDayZh = snap();
        state.lang = 'en';
        state.date = '2027-01-02';
        renderNotices(new Map(), 3, 3);
        const reopenDay = snap();
        return { fullWeekEmptyBoard, closedDayWithColumns, closedDayZh, reopenDay };
        """
        got = call(
            ["UI", "t", "closureMessage", "closureChildren", "renderNotices"],
            code,
            prelude=prelude,
            tmp_path=tmp_path,
        )
        assert got["fullWeekEmptyBoard"] == []
        assert got["closedDayWithColumns"] == [{
            "cls": "notice notice-break",
            "kind": "winter",
            "text": "Happy Winter Break! No dining halls are open until Jan 2.",
            "dates": ["Jan 2"],
            "waveLen": len("HappyWinterBreak!"),
        }]
        assert got["closedDayZh"] == [{
            "cls": "notice notice-break",
            "kind": "winter",
            "text": "寒假愉快！各食堂休息至 1月2日恢复供餐。",
            "dates": ["1月2日"],
            "waveLen": len("寒假愉快！"),
        }]
        assert got["reopenDay"] == []

    def test_winter_snow_syncs_with_closure_kind(self, tmp_path):
        prelude = """
        const bodyKids = [];
        const makeNode = (tag, props = {}, kids = []) => ({
          tag,
          ...props,
          dataset: {},
          attrs: {},
          style: { props: {}, setProperty(k, v) { this.props[k] = v; } },
          kids: [].concat(kids).filter((k) => k != null),
          setAttribute(k, v) { this.attrs[k] = v; },
          append(...nodes) { this.kids.push(...nodes.filter((n) => n != null)); },
          remove() {
            const idx = bodyKids.indexOf(this);
            if (idx >= 0) bodyKids.splice(idx, 1);
          },
        });
        const document = {
          hidden: false,
          body: { append(...nodes) { bodyKids.push(...nodes); } },
          getElementById(id) { return bodyKids.find((n) => n.id === id) || null; },
          createElementNS(_ns, tag) { return makeNode(tag); },
          addEventListener() {},
        };
        const el = (tag, props = {}, kids = []) => makeNode(tag, props, kids);
        """
        code = """
        syncSnow({ kind: 'winter', reopens: '2027-01-02' });
        const first = document.getElementById('winter-snow');
        const firstCount = first ? first.kids.length : 0;
        syncSnow({ kind: 'winter', reopens: '2027-01-02' });
        const reused = document.getElementById('winter-snow') === first;
        syncSnow({ kind: 'spring', reopens: '2027-04-06' });
        const springNode = document.getElementById('winter-snow');
        syncSnow({ kind: 'winter', reopens: '2027-01-02' });
        const remounted = Boolean(document.getElementById('winter-snow'));
        syncSnow(null);
        const cleared = document.getElementById('winter-snow') === null;
        return { firstCount, reused, springRemoved: springNode === null, remounted, cleared };
        """
        got = call(
            ["WINTER_FLAKES", "snowVisibilityWired", "syncSnow"],
            code,
            prelude=prelude,
            tmp_path=tmp_path,
        )
        assert got == {
            "firstCount": 36,
            "reused": True,
            "springRemoved": True,
            "remounted": True,
            "cleared": True,
        }

    def test_winter_snow_starts_clear_and_ramps_without_a_band_gap(self, tmp_path):
        """Snowflakes wait above the top edge until their positive delay elapses,
        arrive slowly one by one, and keep launching past the first flake's
        wrap-around on both desktop and mobile (even-indexed subset)."""
        import re
        from jsbridge import APP_JS

        css = (APP_JS.parent / "app.css").read_text()
        drop_rule = re.search(r"\.snow-drop\s*\{([^}]+)\}", css)
        sway_rule = re.search(r"\.snow-sway\s*\{([^}]+)\}", css)
        fall_zero = re.search(r"@keyframes winter-fall\s*\{\s*0%\s*\{([^}]+)\}", css)
        assert drop_rule and "backwards" in drop_rule.group(1)
        assert sway_rule and "backwards" in sway_rule.group(1)
        assert fall_zero and "translate3d(0, 0, 0)" in fall_zero.group(1)

        flakes = call(
            ["WINTER_FLAKES"],
            "return WINTER_FLAKES;",
            tmp_path=tmp_path,
        )
        assert len(flakes) == 36
        # Phone hides nth-child(even) (1-based), leaving 0-based even indices.
        for label, subset in [("desktop", flakes), ("mobile", flakes[::2])]:
            ordered = sorted(subset, key=lambda f: float(f["delay"].rstrip("s")))
            delays = [float(f["delay"].rstrip("s")) for f in ordered]
            falls = [float(f["fall"].rstrip("s")) for f in ordered]
            xs = [float(f["x"].rstrip("%")) for f in ordered]

            assert all(d >= 0 for d in delays), f"{label} has negative delay"
            assert delays[0] <= 0.5, f"{label} opens too late"
            assert delays[1] - delays[0] >= 1.0, f"{label} initial flakes not one-by-one"
            assert delays[-1] >= delays[0] + falls[0], (
                f"{label} finishes launching before first flake wraps, creating a gap"
            )
            assert any(f["crystal"] for f in subset) and any(not f["crystal"] for f in subset), (
                f"{label} should mix crystals and dots"
            )
            assert ordered[0]["crystal"] and ordered[1]["crystal"], (
                f"{label} should lead with recognizable crystal flakes"
            )
            assert all(abs(a - b) >= 20 for a, b in zip(xs, xs[1:])), (
                f"{label} consecutive arrivals should jump across the screen"
            )

    def test_all_closed_week_upcoming_and_share_line(self, tmp_path):
        prelude = """
        const MEALS = ['Breakfast', 'Lunch', 'Dinner', 'Late Night'];
        const TODAY = '2026-12-15'; const TOMORROW = '2026-12-16'; const YESTERDAY = '2026-12-14';
        Date = class extends Date { constructor() { super('2026-12-15T11:00'); } };
        const DATA = {
          window: ['2026-12-15', '2026-12-16', '2026-12-17'],
          halls: [
            { id: 'arrillaga', short: 'Arrillaga' },
            { id: 'lakeside', short: 'Lakeside' },
            { id: 'wilbur', short: 'Wilbur' },
          ],
          defaults: { selected: ['arrillaga', 'lakeside', 'wilbur'] },
          menus: { '2026-12-15': {}, '2026-12-16': {}, '2026-12-17': {} },
          hours: { '2026-12-15': {}, '2026-12-16': {}, '2026-12-17': {} },
        };
        const hallById = new Map(DATA.halls.map((h) => [h.id, h]));
        const state = { lang: 'en', halls: ['arrillaga', 'lakeside', 'wilbur'], date: '2026-12-15', meal: 'Dinner' };
        """
        code = """
        const openAt = upcoming(state.halls);
        Object.assign(state, openAt);
        const line = shareLine();
        const resetHalls = hallOrder(['arrillaga', 'gone', 'wilbur']);
        return { openAt, line, resetHalls };
        """
        got = call(["UI", "t", "EMPTY", "resolve", "hallOrder", "hoursFor", "service", "tally", "upcoming", "shareLine"],
                   code, prelude=prelude, tmp_path=tmp_path)
        assert got["openAt"] == {"date": "2026-12-15", "meal": "Dinner"}
        assert "Arrillaga vs Lakeside vs Wilbur" in got["line"]
        assert got["resetHalls"] == ["arrillaga", "wilbur"]
