(() => {
  "use strict";

  const DATA = JSON.parse(document.getElementById("menu-data").textContent);
  // Which page this is: the home board, or a hall's own page one directory
  // down (bsdm/build.py, page_html). `root` is how to get from here back to
  // the site's top, which every picture and logo path starts from.
  const PAGE = DATA.page || { hall: null, root: "" };
  const MEALS = ["Breakfast", "Lunch", "Dinner", "Late Night"];
  // v4 added `lang` to the persisted shape; v5 stopped keeping `meal`.
  const STORE = "bsdm.prefs.v5";

  const DIET = [
    { key: "vegetarian", label: "Vegetarian", zh: "素食", cls: "badge-v", short: "Veg", shortZh: "素" },
    { key: "vegan", label: "Vegan", zh: "纯素", cls: "badge-vgn", short: "Vegan", shortZh: "纯素" },
    { key: "gluten-free", label: "Gluten-free", zh: "无麸质", cls: "badge-gf", short: "GF", shortZh: "无麸质" },
    { key: "halal", label: "Halal", zh: "清真", cls: "badge-halal", short: "Halal", shortZh: "清真" },
    { key: "kosher", label: "Kosher", zh: "犹太洁食", cls: "badge-kosher", short: "Kosher", shortZh: "洁食" },
  ];

  const PROTEIN = {
    beef: "Beef", pork: "Pork", poultry: "Poultry", seafood: "Seafood", lamb: "Lamb",
  };
  const PROTEIN_ZH = {
    beef: "牛肉", pork: "猪肉", poultry: "禽肉", seafood: "海鲜", lamb: "羊肉",
  };

  const MEAL_ZH = { Breakfast: "早餐", Lunch: "午餐", Dinner: "晚餐", Brunch: "早午餐", "Late Night": "夜宵" };

  // R&DE's allergen codes, spelt the way R&DE spells them: the nuts are plural.
  // Anything not listed shows as it came, which is how PEANUTS and TREENUTS went
  // out raw in every shared-equipment line while this said PEANUT and TREENUT.
  // A golden test now holds every code in the data to a name in both tables.
  const ALLERGEN_EN = {
    MILK: "Milk", EGG: "Egg", WHEAT: "Wheat", SOY: "Soy", FISH: "Fish", SHELLFISH: "Shellfish",
    SESAME: "Sesame", COCONUT: "Coconut", PEANUTS: "Peanuts", TREENUTS: "Tree nuts",
    TRACEALLERGENS: "Trace allergens",
  };
  const ALLERGEN_ZH = {
    MILK: "乳制品", EGG: "蛋类", WHEAT: "小麦", SOY: "大豆", FISH: "鱼类", SHELLFISH: "甲壳贝类",
    SESAME: "芝麻", COCONUT: "椰子", PEANUTS: "花生", TREENUTS: "坚果",
    TRACEALLERGENS: "微量过敏原",
  };

  const ICONS = {
    soup: "🍲", grill: "🔥", sandwich: "🥪", salad: "🥗", bread: "🍞",
    pizza: "🍕", dessert: "🍰", pasta: "🍝", plate: "🍽️",
  };

  // ---------- language ----------
  //
  // English is the default because the menus, and the signs at the counters,
  // are in English. So Chinese mode does not replace a dish name, it adds one:
  // the Chinese name is what you read, the English line under it is what you
  // match against the sign. Ingredients, allergens and the interface have no
  // sign to match against, so those are replaced outright.
  const UI = {
    en: {
      langChip: "中文",
      langShort: "中文",
      langLabel: "切换到中文",
      docTitle: "Stanford Dining Hall Menus, Side by Side",
      brandA: "Stanford Dining Hall Menus, ",
      brandB: "Side by Side",
      lblDay: "Day", lblMeal: "Meal", lblHalls: "Halls", lblFilter: "Filter",
      today: "Today", tomorrow: "Tomorrow",
      // A phone gives each day an equal seventh of the row, and "Tomorrow" is
      // wider than that at 360 px: there the chip names the weekday instead.
      tomorrowShort: (weekday) => weekday,
      meal: (m) => m,
      diet: (d) => d.label,
      dietShort: (d) => d.short,
      protein: (c) => PROTEIN[c],
      onlyHere: "Only here",
      meatFirst: "Meat first", photos: "Show photos", reset: "Reset",
      theme: (mode) => ({ auto: "Auto", light: "Light", dark: "Dark" }[mode]),
      status: (s) => ({ open: "Open now", soon: "Opens soon", shut: "Closed" }[s]),
      count: (n) => `${n} on the menu`,
      onlyCount: (n) => `${n} only here`,
      map: "Map",
      special: "Special",
      specialBadge: "Special",
      specialTip: (meal) => `${meal} special, from R&DE's specials calendar`,
      // One line: it sits on every special, and the badge and the card's
      // tooltip already say where the dish came from.
      specialNote: "No ingredient list — ask at the counter.",
      alwaysHere: "Always here",
      toggle: (shown) => (shown ? "Hide" : "Show"),
      stationBadge: "Station",
      stationOptions: (n) => `${n} option${n === 1 ? "" : "s"} available`,
      allergens: "Allergens: ",
      allergenList: (list) => list.map((a) => ALLERGEN_EN[a] || a).join(", "),
      ingredients: "Ingredients",
      traces: (list) => "Shared equipment with: " + list.map((a) => ALLERGEN_EN[a] || a).join(", "),
      varies: "Changes daily — ask at the counter.",
      variesShort: "Varies daily",
      variesTip: "This entry changes daily, so it is deliberately not illustrated.",
      pending: "Image pending",
      pendingTip: "No image generated for this dish yet.",
      viewLargePhoto: "Click to view full photo",
      noService: (meal, day) => (day === "Today" || day === "Tomorrow"
        ? `No ${meal.toLowerCase()} service here ${day.toLowerCase()}.`
        : `No ${meal.toLowerCase()} service here on ${day}.`),
      closedDay: (day) => (day === "Today" || day === "Tomorrow"
        ? `Closed ${day.toLowerCase()}.`
        : `Closed on ${day}.`),
      unreleased: "Closed, or no menu released yet.",
      noMatch: "Nothing on this menu matches the filters.",
      noneListed: "Nothing specific listed for this meal.",
      allShut: "Every dining hall is closed this week.",
      breakGreeting: (kind) => ({
        winter: "Happy Winter Break!",
        spring: "Happy Spring Break!",
        thanksgiving: "Happy Thanksgiving!",
      }[kind] || null),
      breakBody: (reopens) => (reopens
        ? `No dining halls are open until ${reopens}.`
        : "No dining halls are open."),
      monthDay: (d) => d.toLocaleDateString("en-US", { month: "short", day: "numeric" }),
      identical: "These menus are identical — go wherever is closest.",
      share: "Share",
      shareTip: "Share this day, meal and these halls",
      pager: (dir) => (dir < 0 ? "Previous hall" : "Next hall"),
      hallTitle: (name) => `${name} Menu · Stanford Dining, Side by Side`,
      footHalls: "Each hall on its own page",
      shareWhen: (meal, day) => `${day.toLocaleDateString(undefined, { weekday: "long" })} ` +
        `${meal.toLowerCase()}, ${day.toLocaleDateString(undefined, { month: "short", day: "numeric" })}`,
      shareHalls: (n) => `${n} halls`,
      shareSpecial: (hall, dish) => `Special at ${hall}: ${dish}`,
      shareOnly: (n) => `${n} dish${n === 1 ? "" : "es"} at only one of them`,
      copied: "Link copied — paste it into a chat",
      tourDay: ["Pick a day",
        "Menus run a week ahead. Tap a day, or use ← → on a keyboard. The page always opens on today."],
      tourMeal: ["Pick a meal",
        "Breakfast, lunch or dinner. A greyed-out meal is one none of your halls serve that day."],
      tourHalls: ["Pick your halls",
        "Tap a hall to add or drop it; each gets a column, side by side. Your halls, meal, language and theme are remembered."],
      tourShare: ["Send it to a friend",
        "Share sends the day, the meal and these halls, so a friend opens exactly this view. Nothing else of yours goes along."],
      // 语言 in the title so a Chinese reader spots the stop meant for them.
      tourLang: ["Language · 语言", "Switch to another language here."],
      tourTheme: ["Theme", "Switch between auto, light, and dark mode here."],
      tourNext: "Next", tourDone: "Got it", tourSkip: "Skip",
      lateNightTip: [
        "New: Late Night Dining",
        "Arrillaga Nights and Lakeside Late Night are now available! Tap here to see late-night hours, menus, and Shake Smart Shakes.",
      ],
      lateNightTipAction: "View Late Night",
      footerFeedback: (a) => ["Something wrong? ", a("Tell me here"), "."],
      reportDish: "Something wrong with this dish? Tell me here",
      footerSrc: (a, built) => [
        "Menus from the ",
        a("https://rdeapps.stanford.edu/dininghallmenu/", "R&DE Dining Hall Menu"),
        ", hours from ",
        a("https://rde.stanford.edu/dining-hospitality/dining-locations-hours",
          "Dining Locations & Hours"),
        `. Updated ${built}. `,
        a("https://github.com/NeilMin/better-stanford-dining-menu", "Source on GitHub"),
        ".",
      ],
      footerNote: "Dish pictures are AI-generated from the name and ingredients: they show what " +
        "a dish usually looks like, not what is being served. Allergens and ingredients come " +
        "from R&DE and can change; if you have an allergy, check at the hall.",
    },
    zh: {
      langChip: "English",
      // What a phone shows instead: "English" left the Chinese masthead too
      // little room at 360 px.
      langShort: "EN",
      langLabel: "Switch to English",
      docTitle: "舌尖上的斯坦福，一站式食堂菜单",
      brandA: "舌尖上的斯坦福，",
      brandB: "一站式食堂菜单",
      lblDay: "日期", lblMeal: "餐次", lblHalls: "食堂", lblFilter: "筛选",
      today: "今天", tomorrow: "明天", tomorrowShort: "明天",
      meal: (m) => MEAL_ZH[m] || m,
      diet: (d) => d.zh,
      dietShort: (d) => d.shortZh,
      protein: (c) => PROTEIN_ZH[c] || PROTEIN[c],
      onlyHere: "只此一家",
      meatFirst: "荤菜靠前", photos: "显示图片", reset: "重置",
      theme: (mode) => ({ auto: "自动", light: "浅色", dark: "深色" }[mode]),
      status: (s) => ({ open: "供应中", soon: "即将开餐", shut: "休息中" }[s]),
      count: (n) => `共 ${n} 道菜`,
      onlyCount: (n) => `独有 ${n} 道`,
      map: "地图",
      special: "限定",
      specialBadge: "限定",
      specialTip: (meal) => `${meal}限定菜品，出自 R&DE 的限定菜日历`,
      specialNote: "未公布配料，过敏请问窗口。",
      alwaysHere: "常设窗口",
      toggle: (shown) => (shown ? "收起" : "展开"),
      stationBadge: "自选档口",
      stationOptions: (n) => `提供 ${n} 款主料选项`,
      allergens: "过敏原：",
      allergenList: (list) => list.map((a) => ALLERGEN_ZH[a] || a).join("、"),
      ingredients: "配料",
      traces: (list) => "共用加工设备：" + list.map((a) => ALLERGEN_ZH[a] || a).join("、"),
      varies: "每日更换，请到窗口询问。",
      variesShort: "每日不同",
      variesTip: "此项每日更换，因此不配图。",
      pending: "图片待生成",
      pendingTip: "这道菜暂时还没有图片。",
      viewLargePhoto: "点击查看大图",
      noService: (meal, day) => `${day}本食堂不供应${MEAL_ZH[meal] || meal}。`,
      closedDay: (day) => `${day}本食堂不营业。`,
      unreleased: "不营业，或尚未发布菜单。",
      noMatch: "这份菜单中没有符合筛选条件的菜品。",
      noneListed: "这一餐未列出具体菜品。",
      allShut: "本周各食堂均休息。",
      breakGreeting: (kind) => ({
        winter: "寒假愉快！",
        spring: "春假愉快！",
        thanksgiving: "感恩节快乐！",
      }[kind] || null),
      breakBody: (reopens) => (reopens
        ? `各食堂休息至 ${reopens}恢复供餐。`
        : "各食堂休息中。"),
      monthDay: (d) => d.toLocaleDateString("zh-CN", { month: "long", day: "numeric" }),
      identical: "这几家的菜单完全相同——去离你最近的那家就好。",
      share: "分享",
      shareTip: "分享当前的日期、餐次和食堂",
      pager: (dir) => (dir < 0 ? "上一个食堂" : "下一个食堂"),
      hallTitle: (name) => `${name} 菜单 · 舌尖上的斯坦福`,
      footHalls: "各食堂单独页面",
      shareWhen: (meal, day) => `${day.toLocaleDateString("zh-CN", { month: "long", day: "numeric" })}` +
        `（${day.toLocaleDateString("zh-CN", { weekday: "short" })}）${meal}`,
      shareHalls: (n) => `${n} 家食堂`,
      shareSpecial: (hall, dish) => `${hall} 限定：${dish}`,
      shareOnly: (n) => `${n} 道菜仅此一家`,
      copied: "链接已复制，粘贴到聊天里发送",
      tourDay: ["选日期", "菜单提前一周公布。点日期切换，电脑上也可以按 ← →。每次打开都从今天开始。"],
      tourMeal: ["选餐次", "早餐、午餐、晚餐任选。灰掉的餐次是你选的食堂当天都不供应。"],
      tourHalls: ["选食堂", "点一下添加或移除，每家食堂占一列，并排对比。食堂、餐次、语言和主题都会记住。"],
      tourShare: ["发给朋友", "分享会带上当前的日期、餐次和食堂，朋友打开就是同一个视图；你的其他设置不会跟着发出去。"],
      tourLang: ["语言 · Language", "在这里可以切换成其他语言。"],
      tourTheme: ["换主题", "在这里可以在自动、浅色和深色模式之间切换。"],
      tourNext: "下一步", tourDone: "知道了", tourSkip: "跳过",
      lateNightTip: [
        "全新上线：夜宵",
        "Arrillaga Nights 与 Lakeside 夜宵现已加入！点此查看夜宵时间、菜单及特供 Shake Smart 奶昔。",
      ],
      lateNightTipAction: "查看夜宵",
      footerFeedback: (a) => ["有问题就", a("点这里告诉我"), "。"],
      reportDish: "这道菜有问题？点这里告诉我",
      footerSrc: (a, built) => [
        "菜单来自 ",
        a("https://rdeapps.stanford.edu/dininghallmenu/", "R&DE 食堂菜单"),
        "，营业时间来自 ",
        a("https://rde.stanford.edu/dining-hospitality/dining-locations-hours",
          "R&DE 餐饮地点与营业时间"),
        `。更新于 ${built}。源代码在 `,
        a("https://github.com/NeilMin/better-stanford-dining-menu", "GitHub"),
        "。",
      ],
      footerNote: "菜品图片由 AI 根据菜名和配料生成，只是示意，不是实际出餐的照片。" +
        "过敏原和配料来自 R&DE，可能会变；如有过敏，请到食堂确认。",
      // Dish names and ingredients are translated offline into data/zh.json;
      // anything that run has not reached yet stays English on the page.
    },
  };

  /** A string from the table for the current language; arguments fill it in. */
  const t = (key, ...args) => {
    const value = (UI[state.lang] || UI.en)[key];
    return typeof value === "function" ? value(...args) : value;
  };

  const hallById = new Map(DATA.halls.map((h) => [h.id, h]));

  /** A hall's colours, on anything drawn for it: the poster's pastel, which a
   *  special is washed in on a light page; the deeper shade its dot and the bar
   *  under its name take there, where some of the pastels all but vanish; and
   *  the panel a special sits on in the dark, picked by hand (config/halls.json). */
  function hallColours(node, hall) {
    node.style.setProperty("--hall", hall.accent);
    node.style.setProperty("--hall-mark", hall.mark || hall.accent);
    if (hall.dark_wash) node.style.setProperty("--hall-dark-wash", hall.dark_wash);
  }

  // Derived from the viewer's clock, not from build time: the site is rebuilt
  // daily but a tab left open overnight must not keep calling yesterday "Today".
  const isoLocal = (d) => d.toLocaleDateString("en-CA");
  const TODAY = isoLocal(new Date());
  const TOMORROW = isoLocal(new Date(Date.now() + 86400000));
  // A late night belongs to the evening it opens on, so the one being served
  // at 1am is yesterday's.
  const YESTERDAY = isoLocal(new Date(Date.now() - 86400000));

  // ---------- preferences ----------

  // Which language the page opens in is the browser's answer, not ours: a
  // reader whose browser asks for Chinese first is shown Chinese, everyone
  // else English -- the tour included, since it reads the same table. It
  // decides the first visit only; after that the switch is a preference and a
  // saved one wins. `UI` is the list of languages the page actually speaks, so
  // a browser asking for a third one falls through to English.
  function preferredLang() {
    const asked = navigator.languages?.length ? navigator.languages : [navigator.language];
    for (const tag of asked) {
      const base = String(tag || "").toLowerCase().split("-")[0];
      if (Object.hasOwn(UI, base)) return base;
    }
    return "en";
  }

  const fallback = {
    halls: DATA.defaults.selected.slice(),
    diet: [],
    meatFirst: true,
    photos: true,
    stations: true,
    theme: "auto",
    lang: preferredLang(),
  };

  // Which day and meal the page opens on is a question about the clock, not a
  // preference: the next meal the chosen halls are still serving, and once
  // tonight's dinner is over, the first meal tomorrow. The meal used to be
  // fixed at Dinner and then remembered, and four visitors in ten changed it
  // by hand -- mostly to Lunch, at lunchtime. A meal counts as over when the
  // last of the chosen halls stops serving it; a hall with no hours on file
  // for it is read against the usual campus close.
  function upcoming(halls) {
    const now = new Date();
    const clock = [now.getHours(), now.getMinutes()]
      .map((n) => String(n).padStart(2, "0")).join(":");
    const usual = { Breakfast: "10:00", Lunch: "14:00", Dinner: "20:00" };
    const offered = (date) => MEALS.filter((meal) =>
      halls.some((id) => meal in ((DATA.menus[date] || {})[id] || {})));

    // Past midnight, last night's late night is still on until it closes.
    // Only last night's: tonight's opens at 9pm and may not run at all --
    // Arrillaga Nights does not open on a Monday, so 1am Tuesday is shut.
    if (DATA.window.includes(YESTERDAY) && offered(YESTERDAY).includes("Late Night")) {
      const closes = halls.map((id) => hoursFor(YESTERDAY, id, "Late Night")?.[1])
        .filter((c) => c && c < "12:00");
      if (closes.length && clock < closes.sort().at(-1)) return { date: YESTERDAY, meal: "Late Night" };
    }
    if (!DATA.window.includes(TODAY)) {
      const first = DATA.window[0];
      return { date: first, meal: offered(first)[0] || "Dinner" };
    }
    const today = offered(TODAY);
    for (const meal of today) {
      // The last of the day, and it runs past midnight: once the meals
      // before it are over, it is the one coming up.
      if (meal === "Late Night") return { date: TODAY, meal };
      const closes = halls.map((id) => hoursFor(TODAY, id, meal)?.[1]).filter(Boolean);
      if (clock <= (closes.length ? closes.sort().at(-1) : usual[meal])) return { date: TODAY, meal };
    }
    // Nobody serving today is a break, and the board says so; jumping to
    // tomorrow is only for a day whose meals have all been served.
    const next = DATA.window.includes(TOMORROW) ? offered(TOMORROW)[0] : null;
    if (today.length && next) return { date: TOMORROW, meal: next };
    return { date: TODAY, meal: today.at(-1) || "Dinner" };
  }

  // v4 kept the meal, and kept the halls even when nobody had picked any, so
  // a reader who never touched a chip carried the defaults of the day --
  // Arrillaga, Wilbur and FloMo -- for good. Read once on the way to v5, with
  // that selection dropped so it follows the defaults like a new visitor.
  function legacy() {
    const saved = JSON.parse(localStorage.getItem("bsdm.prefs.v4") || "{}");
    if (String(saved.halls) === "arrillaga,wilbur,florencemoore") delete saved.halls;
    return saved;
  }

  // Neither the date nor the meal is remembered (upcoming() above). Older
  // saves still carry them, so they are dropped on the way in as well as out.
  function load() {
    try {
      const stored = localStorage.getItem(STORE);
      const { date, meal, ...saved } = stored === null ? legacy() : JSON.parse(stored);
      return { ...fallback, ...saved };
    } catch {
      return { ...fallback };
    }
  }

  function save() {
    try {
      const { date, meal, ...kept } = state;
      // What a shared link put on screen is shown, not adopted (see readLink).
      for (const key of borrowed) kept[key] = own[key];
      // A selection that is just the defaults is not kept, so that it moves
      // when they do rather than pinning whatever they were on the day.
      if (String(kept.halls) === String(hallOrder(DATA.defaults.selected))) delete kept.halls;
      localStorage.setItem(STORE, JSON.stringify(kept));
    } catch {
      /* private browsing or blocked storage -- preferences just don't persist */
    }
  }

  const state = load();

  // The board lays its columns out in the order state.halls carries and the
  // chips are laid out in DATA.halls order, so the selection is kept in that
  // one order rather than in the order it was clicked: a hall picked last
  // slots its column in where its chip sits, which is what the row of chips
  // above the board says it will do.
  //
  // Unknown ids drop out of the filter for free, and that matters for the
  // defaults as much as for a stored selection: over a break the build
  // publishes a window in which no hall serves anything, and handing render()
  // a hall id that is not in the data is a crash, not an empty board.
  const hallOrder = (ids) => {
    const want = new Set(ids);
    return DATA.halls.filter((h) => want.has(h.id)).map((h) => h.id);
  };

  state.halls = hallOrder(state.halls);
  if (!state.halls.length) state.halls = hallOrder(DATA.defaults.selected);
  if (!state.halls.length && DATA.halls.length) state.halls = [DATA.halls[0].id];
  Object.assign(state, upcoming(state.halls));
  if (!UI[state.lang]) state.lang = fallback.lang;
  const validDiets = new Set(DIET.map((d) => d.key));
  state.diet = Array.isArray(state.diet) ? state.diet.filter((d) => validDiets.has(d)) : [];
  if (state.diet.includes("vegan") && state.diet.includes("vegetarian")) {
    state.diet = state.diet.filter((d) => d !== "vegetarian");
  }

  // ---------- analytics ----------

  const isLocalhost = () => {
    const host = window.location.hostname;
    return host === "localhost" || host === "127.0.0.1" || host === "0.0.0.0" || host === "";
  };

  // On a laptop the event goes to the console instead of GA, so a new one can
  // be checked on :8777 without counting the developer as a visitor.
  const trackEvent = (name, params = {}) => {
    if (isLocalhost()) {
      console.debug("[bsdm] event " + name, params);
      return;
    }
    window.gtag?.("event", name, params);
  };

  const setUserProperty = (name, value) => {
    if (isLocalhost()) return;
    window.gtag?.("set", "user_properties", { [name]: value });
  };

  // How long the first screen takes, sent once a page as `page_timing`. GA
  // showed engagement on phones falling four weeks running (Nov 2026) and had
  // nothing to say whether the page had got slower, and Search Console has too
  // little traffic to report Core Web Vitals. `lcp_ms` is the browser's own
  // Largest Contentful Paint, where it has one. `photo_ms` is ours -- the
  // first dish picture loaded and a frame drawn after it -- and is measured in
  // every browser, so the ones that report both say how far to trust it in
  // the ones that report only ours. Both come with a bucket, cut where Google
  // cuts LCP (2.5 s good, 4 s poor), because GA's reports sum a number and a
  // bucket is what a report can split by device. The five names are registered
  // in GA as custom definitions: rename one and its report goes empty without
  // an error, as with FEEDBACK_VIEW.
  const timingBucket = (ms) =>
    ms == null ? "n/a"
      : ms < 1000 ? "<1s"
      : ms < 2500 ? "1-2.5s"
      : ms < 4000 ? "2.5-4s"
      : ms < 6000 ? "4-6s"
      : "6s+";

  function watchPageTiming() {
    // A page opened in a background tab paints when it is looked at, which
    // times the viewer rather than the page.
    if (document.visibilityState !== "visible") return;
    let lcp = null;
    let photo = null;
    let sent = false;
    try {
      new PerformanceObserver((list) => {
        const entries = list.getEntries();
        if (entries.length) lcp = entries[entries.length - 1].startTime;
      }).observe({ type: "largest-contentful-paint", buffered: true });
    } catch {
      // No LCP in this browser; photo_ms still says something.
    }
    const send = () => {
      if (sent) return;
      sent = true;
      const fcp = performance.getEntriesByName("first-contentful-paint")[0]?.startTime;
      const params = { lcp_bucket: timingBucket(lcp), photo_bucket: timingBucket(photo) };
      if (lcp != null) params.lcp_ms = Math.round(lcp);
      if (photo != null) params.photo_ms = Math.round(photo);
      if (fcp != null) params.fcp_ms = Math.round(fcp);
      trackEvent("page_timing", params);
    };
    // Whichever comes first: the picture is up, the viewer leaves, or 20 s.
    // A slow load cut short by leaving is still sent, with what it had.
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") send();
    });
    setTimeout(send, 20000);
    // The picture the build marked as the likely LCP; none with photos off.
    const img = document.querySelector('img.thumb[fetchpriority="high"]');
    if (!img) return;
    const painted = () => requestAnimationFrame(() => setTimeout(() => {
      photo = performance.now();
      // The browser's LCP entry for that frame is queued just after it.
      setTimeout(send, 1000);
    }));
    if (img.complete && img.naturalWidth) painted();
    else img.addEventListener("load", painted, { once: true });
  }

  setUserProperty("app_lang", state.lang);
  trackEvent("filter_snapshot", {
    selected_halls: state.halls.join(","),
    hall_count: state.halls.length,
    meal: state.meal,
    app_lang: state.lang,
  });

  const viewedHalls = new Set();
  const hallTimers = new Map();
  let lastViewKey = "";

  let hallObserver = null;
  if (typeof IntersectionObserver !== "undefined") {
    hallObserver = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const hallId = entry.target.dataset?.hall;
        if (!hallId || viewedHalls.has(hallId)) continue;

        const w = entry.boundingClientRect.width;
        const visibleRatioX = w > 0 ? entry.intersectionRect.width / w : 0;
        const isFocused = entry.isIntersecting && visibleRatioX >= 0.5 && entry.intersectionRect.height > 80;

        if (isFocused) {
          if (!hallTimers.has(hallId)) {
            const timer = setTimeout(() => {
              hallTimers.delete(hallId);
              if (!viewedHalls.has(hallId)) {
                viewedHalls.add(hallId);
                trackEvent("view_hall", {
                  hall_id: hallId,
                  meal: state.meal,
                });
              }
            }, 1500);
            hallTimers.set(hallId, timer);
          }
        } else {
          if (hallTimers.has(hallId)) {
            clearTimeout(hallTimers.get(hallId));
            hallTimers.delete(hallId);
          }
        }
      }
    }, {
      threshold: [0, 0.25, 0.5, 0.75, 1.0],
    });
  }

  function observeColumns(board) {
    if (!hallObserver) return;
    hallObserver.disconnect();
    for (const timer of hallTimers.values()) clearTimeout(timer);
    hallTimers.clear();
    const currentKey = `${state.date}:${state.meal}`;
    if (currentKey !== lastViewKey) {
      viewedHalls.clear();
      lastViewKey = currentKey;
    }
    for (const col of board.children) {
      if (col.dataset?.hall) hallObserver.observe(col);
    }
  }

  // ---------- shared links ----------
  //
  // A link carries the view it was sent from -- the day, the meal, the halls --
  // and nothing that is a preference: filters, meat-first, photos, language and
  // theme stay the reader's own. The date is written out rather than "today",
  // because Thursday's dinner in a group chat still means Thursday when it is
  // read on Friday; one that has left the window falls back to today.

  /** The part of the view a query string can set; anything unknown is dropped. */
  function readLink(query) {
    const params = new URLSearchParams(query);
    const view = {};
    const date = params.get("d");
    if (DATA.window.includes(date)) view.date = date;
    const asked = mealSlug(params.get("m") || "");
    const meal = MEALS.find((m) => mealSlug(m) === asked);
    if (meal) view.meal = meal;
    const halls = hallOrder((params.get("h") || "").split(","));
    if (halls.length) view.halls = halls;
    return view;
  }

  // Appended by the share button only, never part of the view: it is what
  // lets GA4 file the visit under "share / link" instead of Direct, which is
  // where a link opened from a chat app otherwise lands.
  const SHARE_UTM = "&utm_source=share&utm_medium=link";

  // "Late Night" goes into a link as late-night: a chat app ends a link at the
  // first space, which left a friend's link at ?d=...&m=late with no halls.
  // readLink takes "late night" and "late%20night" as well.
  function mealSlug(meal) {
    return meal.trim().toLowerCase().replace(/[\s_-]+/g, "-");
  }

  function linkFor(view) {
    return `?d=${view.date}&m=${mealSlug(view.meal)}` +
      `&h=${view.halls.map(encodeURIComponent).join(",")}`;
  }

  // The feedback form: Google Forms on the owner's account, because it takes
  // no sign-in and most readers have no GitHub account. The entry is its
  // "page info" question, which the link fills in with the view on screen and,
  // from a dish, the dish and its hall, so "this picture is wrong" arrives
  // saying which one. Remake that question and its id changes; the page info
  // then just arrives empty.
  const FEEDBACK = "https://docs.google.com/forms/d/e/" +
    "1FAIpQLSfyfNV88WrqzPeE1CX2G51WM-iRTr-SHSqo9b5zOe5f9wjmtA/viewform";
  const FEEDBACK_VIEW = "entry.1018217171";

  /** The form, filled in with what is on screen; `dish` is { name, hall }. */
  function feedbackUrl(dish) {
    const view = [
      ...(dish ? [dish.hall ? `${dish.name} (${dish.hall})` : dish.name] : []),
      location.origin + location.pathname + linkFor(state),
      state.lang,
      `${window.innerWidth}px`,
      ...(/MicroMessenger/i.test(navigator.userAgent) ? ["WeChat"] : []),
      `built ${DATA.generated_at}`,
    ].join(" · ");
    // hl puts Google's own words on the form (Submit, Other) in the same language.
    const query = new URLSearchParams({
      usp: "pp_url", hl: state.lang === "zh" ? "zh-CN" : "en", [FEEDBACK_VIEW]: view,
    });
    return `${FEEDBACK}?${query}`;
  }

  // Your halls are remembered, and a friend's link must not overwrite them:
  // until you touch the hall chips yourself, save() writes back what you had.
  // The day and the meal it names are simply shown, since neither is ever
  // remembered. The query is cleared on arrival, so a reload or a bookmark
  // does not pin the page to one day.
  const own = { halls: state.halls };
  const borrowed = new Set();
  {
    const query = new URLSearchParams(location.search);
    const arrived = readLink(query);
    if (Object.keys(arrived).length) {
      Object.assign(state, arrived);
      if ("halls" in arrived) borrowed.add("halls");
      trackEvent("open_shared_link", {
        meal: state.meal,
        hall_count: state.halls.length,
        on_its_day: "date" in arrived,
      });
    }
    // A hall's own page opens on that hall alone, borrowed the same way: the
    // reader who lands on /arrillaga/ from a search keeps the halls they had.
    // A shared link's halls, should one be opened here, still win.
    if (PAGE.hall && !("halls" in arrived) && hallById.has(PAGE.hall)) {
      state.halls = [PAGE.hall];
      borrowed.add("halls");
      // Its meals, not those of the halls you had: Branner serves no breakfast.
      if (!("date" in arrived) && !("meal" in arrived)) Object.assign(state, upcoming(state.halls));
    }
    if (["d", "m", "h"].some((k) => query.has(k))) {
      // GA4 has read the utm tags by now, as it has the rest of the address.
      for (const k of ["d", "m", "h", "utm_source", "utm_medium"]) query.delete(k);
      const rest = query.toString();
      try {
        history.replaceState(history.state, "", location.pathname + (rest ? "?" + rest : "") + location.hash);
      } catch {
        /* opened from disk, where some browsers refuse it -- the link just stays */
      }
    }
  }

  // ---------- helpers ----------

  const el = (tag, props = {}, kids = []) => {
    const node = Object.assign(document.createElement(tag), props);
    for (const kid of [].concat(kids)) {
      if (kid != null) node.append(kid);
    }
    return node;
  };

  const locale = () => (state.lang === "zh" ? "zh-CN" : undefined);

  const fmtTime = (hhmm) => {
    // Chinese dining hours are written on a 24-hour clock, which the stored
    // "17:00" already is.
    if (state.lang === "zh") return hhmm.replace(/^0/, "");
    const [h, m] = hhmm.split(":").map(Number);
    const suffix = h < 12 || h === 24 ? "am" : "pm";
    const hour = h % 12 === 0 ? 12 : h % 12;
    return m ? `${hour}:${String(m).padStart(2, "0")}${suffix}` : `${hour}${suffix}`;
  };

  const dayLabel = (iso) => {
    if (iso === TODAY) return t("today");
    if (iso === TOMORROW) return t("tomorrow");
    return new Date(iso + "T12:00:00").toLocaleDateString(locale(), { weekday: "short" });
  };

  const dayFull = (iso) =>
    new Date(iso + "T12:00:00").toLocaleDateString(locale(), {
      weekday: "long", month: "long", day: "numeric",
    });

  // ---------- Chinese ingredient lists ----------

  const ZH_TERMS = new Map(Object.entries(DATA.zh_terms || {}));
  const ZH_PUNCT = new Map([
    [",", "、"], ["(", "（"], [")", "）"], ["[", "（"], ["]", "）"],
  ]);

  /** Rebuild an ingredient list in Chinese, term by term.
   *
   * Mirrors bsdm/zh.py, which has to split the same way to know which terms to
   * offer for translation: same separators, same lookup key. A term the table
   * has never seen keeps its English, which reads as one stray word in a
   * Chinese list rather than as a hole in it.
   */
  function zhIngredients(text) {
    let out = "";
    for (const piece of text.split(/([,()\[\]])/)) {
      const punct = ZH_PUNCT.get(piece);
      if (punct !== undefined) {
        out += punct;
        continue;
      }
      const term = piece.replace(/\s+/g, " ").trim();
      if (term) out += ZH_TERMS.get(term.toLowerCase()) || term;
    }
    return out;
  }

  const ingredientText = (text) => (state.lang === "zh" ? zhIngredients(text) : text);

  /** The Chinese name to lead a dish with, or null to lead with the English. */
  const zhName = (rec) => (state.lang === "zh" && rec.zh) || null;

  /** Resolve a menu entry ("<dishId>.<variantIndex>" or { station, items }) to a display record. */
  function resolve(ref) {
    if (typeof ref === "object" && ref !== null && ref.station) {
      const station = resolve(ref.station);
      const items = (ref.items || []).map(resolve);
      return {
        ...station,
        isStationGroup: true,
        items,
        matchingItems: items,
      };
    }
    const dot = ref.lastIndexOf(".");
    const id = ref.slice(0, dot);
    return { id, ...DATA.dishes[id], ...DATA.dishes[id].v[Number(ref.slice(dot + 1))] };
  }

  const EMPTY = { specials: [], daily: [], stations: [] };

  /** What the specials calendar says to the whole campus, for this date.
   *
   *  Guarded on the meal: the calendar is a dinner calendar, and a dinner
   *  notice has no business on the lunch board. A hall's own specials need no
   *  guard -- the build files them under the calendar's meal already.
   */
  function noticesFor(date) {
    const day = DATA.notices[date];
    if (!day || day.meal !== state.meal) return [];
    return day.notes || [];
  }

  /** Chinese for a notice, or English if it has not been translated yet. */
  function zhSpecial(text) {
    return state.lang === "zh" ? DATA.zh_specials[text] || null : null;
  }

  function service(date, hallId, meal) {
    return ((DATA.menus[date] || {})[hallId] || {})[meal] || EMPTY;
  }

  /** Meals any selected hall serves that day, in breakfast..dinner order. */
  function availableMeals(date) {
    const seen = new Set();
    for (const hallId of state.halls) {
      for (const meal of Object.keys((DATA.menus[date] || {})[hallId] || {})) seen.add(meal);
    }
    return MEALS.filter((m) => seen.has(m));
  }

  function hoursFor(date, hallId, meal) {
    return ((DATA.hours[date] || {})[hallId] || {})[meal] || null;
  }

  /** Explain why a hall's service has no dishes:
   *  - closed for the entire day (no scheduled hours on that day)
   *  - closed for this specific meal (scheduled for other meals, but not this one)
   *  - scheduled to be open (or hours unknown), but no menu scraped yet (unreleased or closed)
   */
  function emptyReason(date, hallId, meal) {
    const dayHours = DATA.hours && DATA.hours[date];
    if (dayHours) {
      const hallMeals = dayHours[hallId];
      if (!hallMeals || Object.keys(hallMeals).length === 0) {
        return t("closedDay", dayLabel(date));
      }
      if (!(meal in hallMeals)) {
        return t("noService", meal, dayLabel(date));
      }
    }
    return t("unreleased");
  }

  /** open | soon | shut | null, compared against the viewer's clock.
   *  A span that closes before it opens (21:00-02:00) runs into the next
   *  morning, where it is still `date`'s: open after midnight only when
   *  `date` is yesterday, and not yet open after midnight when it is today. */
  function serviceStatus(date, span) {
    if (!span) return null;
    const now = new Date();
    const minutes = now.getHours() * 60 + now.getMinutes();
    const toMin = (s) => {
      const [h, m] = s.split(":").map(Number);
      return h * 60 + m;
    };
    const [open, close] = [toMin(span[0]), toMin(span[1])];
    const overnight = close < open;
    if (overnight && date === YESTERDAY) return minutes <= close ? "open" : null;
    if (date !== TODAY) return null;
    if (overnight) {
      if (minutes >= open) return "open";
      if (open - minutes > 0 && open - minutes <= 90) return "soon";
      return "shut";
    }
    if (minutes >= open && minutes <= close) return "open";
    if (open - minutes > 0 && open - minutes <= 90) return "soon";
    return "shut";
  }

  function matchesDiet(rec) {
    if (rec.isStationGroup) {
      const matching = (rec.items || []).filter(matchesDiet);
      rec.matchingItems = matching;
      return matching.length > 0;
    }
    const tags = rec.tags || [];
    return state.diet.every((d) => (
      d === "vegetarian"
        ? (tags.includes("vegetarian") || tags.includes("vegan"))
        : tags.includes(d)
    ));
  }

  function badgesFor(rec, onlyHere, special = false) {
    const badges = el("div", { className: "badges" });
    if (special) {
      badges.append(el("span", { className: "badge badge-special", textContent: t("specialBadge") }));
    }
    // A special is the hall's own already; "only here" beside it said so twice.
    // One two halls share is not only here anyway.
    if (onlyHere && !special) {
      badges.append(el("span", { className: "badge badge-only", textContent: t("onlyHere") }));
    }
    if (PROTEIN[rec.category]) {
      badges.append(el("span", {
        className: "badge badge-protein",
        textContent: t("protein", rec.category),
      }));
    }
    const tags = rec.tags || [];
    for (const d of DIET) {
      if (tags.includes(d.key)) {
        badges.append(el("span", { className: "badge " + d.cls, textContent: t("dietShort", d) }));
      }
    }
    return badges;
  }

  /** A way into the feedback form. `from` is which one, for GA; a dish's
   *  link carries its name, and the click listener at the bottom of the file
   *  fills in the address when it is followed. */
  function reportLink(from, text, dish) {
    const a = el("a", { href: FEEDBACK, target: "_blank", rel: "noopener", textContent: text });
    a.dataset.feedback = from;
    if (dish) a.dataset.dish = dish;
    return a;
  }

  /** `opens` is whether the card's picture opens the dish's details. */
  function detailsFor(rec, special = false, opens = false) {
    const out = [];
    // The poster names the dish and nothing else. Saying so is better than an
    // empty body that reads as "no allergens".
    if (special && !rec.ing) {
      out.push(el("p", { className: "special-note", textContent: t("specialNote") }));
    }
    if (rec.alg && rec.alg.length) {
      const line = el("p", { className: "allergens" });
      line.append(el("b", { textContent: t("allergens") }), t("allergenList", rec.alg));
      out.push(line);
    }
    if (rec.placeholder) {
      out.push(el("p", { className: "placeholder-note", textContent: t("varies") }));
    } else if (rec.ing && !opens) {
      // A picture that opens shows the ingredients, the shared equipment and
      // the report link, so a toggle on its card only said them twice. A dish
      // with no picture to open -- none drawn yet, pictures switched off, an
      // item at a counter -- has nowhere else to say them.
      const more = el("details", { className: "more" }, [
        el("summary", { textContent: t("ingredients") }),
        el("p", { className: "ingredients", textContent: ingredientText(rec.ing) }),
      ]);
      if (rec.trace && rec.trace.length) {
        more.append(el("p", { className: "ingredients", textContent: t("traces", rec.trace) }));
      }
      // Here rather than on the card: whoever opens the ingredients is already
      // checking this dish, and a closed list costs the board nothing.
      const report = reportLink("ingredients", t("reportDish"), rec.name);
      report.className = "report";
      more.append(el("p", { className: "report-line" }, [report]));
      out.push(more);
    }
    return out;
  }

  // ---------- lightbox modal ----------

  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightbox-img");
  const lightboxClose = document.getElementById("lightbox-close");
  const lightboxTitle = document.getElementById("lightbox-title");
  const lightboxSubtitle = document.getElementById("lightbox-subtitle");
  const lightboxBadges = document.getElementById("lightbox-badges");
  const lightboxAllergens = document.getElementById("lightbox-allergens");
  const lightboxIng = document.getElementById("lightbox-ingredients");
  const lightboxTraces = document.getElementById("lightbox-traces");
  const lightboxReport = document.getElementById("lightbox-report");

  /** `hall` is the column the picture was opened from: the dialog sits outside
   *  the board, so its report link cannot read it off the page itself. */
  function openLightbox(rec, onlyHere = false, special = false, hall) {
    if (!lightbox || !rec.image) return;
    const zh = zhName(rec);
    if (lightboxImg) {
      lightboxImg.src = PAGE.root + "img/" + rec.image;
      lightboxImg.alt = zh || rec.name;
    }
    if (lightboxTitle) lightboxTitle.textContent = zh || rec.name;
    if (lightboxSubtitle) {
      if (zh) {
        lightboxSubtitle.textContent = rec.name;
        lightboxSubtitle.style.display = "";
      } else {
        lightboxSubtitle.textContent = "";
        lightboxSubtitle.style.display = "none";
      }
    }
    if (lightboxBadges) {
      lightboxBadges.replaceChildren(badgesFor(rec, onlyHere, special));
    }
    // The card's own line, said again: the picture opened is the dish looked
    // at most closely, and it listed what the dish shares equipment with but
    // not what is in it.
    if (lightboxAllergens) {
      const alg = Boolean(rec.alg && rec.alg.length);
      lightboxAllergens.replaceChildren(
        ...(alg ? [el("b", { textContent: t("allergens") }), t("allergenList", rec.alg)] : []));
      lightboxAllergens.style.display = alg ? "" : "none";
    }
    if (lightboxIng) {
      if (rec.ing) {
        lightboxIng.textContent = ingredientText(rec.ing);
        lightboxIng.style.display = "";
      } else if (special) {
        lightboxIng.textContent = t("specialNote");
        lightboxIng.style.display = "";
      } else {
        lightboxIng.textContent = "";
        lightboxIng.style.display = "none";
      }
    }
    if (lightboxTraces) {
      const traces = Boolean(rec.trace && rec.trace.length);
      lightboxTraces.textContent = traces ? t("traces", rec.trace) : "";
      lightboxTraces.style.display = traces ? "" : "none";
    }
    if (lightboxReport) {
      // The big picture is where a wrong one gets noticed.
      const report = reportLink("photo", t("reportDish"), rec.name);
      report.className = "report";
      if (hall) report.dataset.hall = hall;
      lightboxReport.replaceChildren(report);
    }
    if (typeof lightbox.showModal === "function") {
      lightbox.showModal();
    }
  }

  if (lightbox) {
    if (lightboxClose) {
      lightboxClose.addEventListener("click", () => lightbox.close());
    }
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      lightbox.addEventListener("click", (event) => {
        if (event.target !== lightbox) return;
        const content = lightbox.querySelector(".lightbox-content");
        if (!content) return;
        const rect = content.getBoundingClientRect();
        const inContent = (
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width
        );
        if (!inContent) lightbox.close();
      });
    }
  }

  // ---------- rendering ----------

  /** A dish cooked today. The picture leads, so the pictures in one row start
   *  level across the halls whatever length the names beneath them run to; the
   *  box is reserved at its final size, so the name does not jump when it loads.
   *  A special is the same card, marked out: it is the dish you walk over for. */
  function dishCard(rec, onlyHere, special = false, aboveFold = false, lcp = false) {
    const card = el("article", {
      className: "card" + (PROTEIN[rec.category] ? " card-meat" : "") +
        (special ? " card-special" : ""),
    });
    if (special) card.title = t("specialTip", t("meal", state.meal));

    const zh = zhName(rec);
    const head = el("div", { className: "card-head" }, [
      el("h3", { className: "dish-name", textContent: zh || rec.name }),
    ]);
    // Bilingual, not translated: the counter's sign still says "Magnolia Boil".
    if (zh) head.append(el("p", { className: "dish-name-en", textContent: rec.name }));
    // Appended even when empty: the badge row is reserved space in the
    // stylesheet, so a dish with no tags keeps the same card as the one beside
    // it in the next hall.
    head.append(badgesFor(rec, onlyHere, special));

    if (state.photos) {
      if (rec.image) {
        const imgProps = {
          className: "thumb",
          src: PAGE.root + "img/" + rec.image,
          alt: zh || rec.name,
          decoding: "async",
          width: 1024,
          height: 576,
        };
        if (!aboveFold) {
          imgProps.loading = "lazy";
        }
        if (aboveFold && lcp) {
          imgProps.fetchPriority = "high";
        }
        const thumb = el("img", imgProps);
        if (aboveFold && lcp) {
          thumb.setAttribute("fetchpriority", "high");
        }
        thumb.tabIndex = 0;
        thumb.setAttribute("role", "button");
        thumb.title = t("viewLargePhoto");
        thumb.setAttribute("aria-label", (zh || rec.name) + " - " + t("viewLargePhoto"));
        const open = () =>
          openLightbox(rec, onlyHere, special, thumb.closest("[data-hall]")?.dataset.hall);
        thumb.addEventListener("click", open);
        thumb.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            open();
          }
        });
        card.append(thumb);
      } else {
        card.append(el("div", {
          className: "thumb-none",
          title: rec.placeholder ? t("variesTip") : t("pendingTip"),
        }, [
          el("span", { className: "glyph", textContent: ICONS[rec.icon] || ICONS.plate }),
          rec.placeholder ? t("variesShort") : t("pending"),
        ]));
      }
    }
    card.append(head);

    // Likewise: a dish that lists no allergens still gets the body, which
    // reserves that line.
    card.append(el("div", { className: "card-body" },
      detailsFor(rec, special, state.photos && Boolean(rec.image))));
    return card;
  }

  /** A counter that is there every day. Rendered dense: it is not the news. */
  function stationRow(rec, onlyHere) {
    const zh = zhName(rec);
    const row = el("div", { className: "station" }, [
      el("span", { className: "station-name", textContent: zh || rec.name }),
    ]);
    if (zh) row.append(el("span", { className: "station-name-en", textContent: rec.name }));

    if (rec.isStationGroup) {
      const items = rec.matchingItems || rec.items || [];
      if (items.length) {
        row.append(el("span", {
          className: "station-count-sub",
          textContent: `(${items.length})`,
        }));
      }
      const tags = new Set();
      for (const item of items) {
        for (const t of (item.tags || [])) tags.add(t);
      }
      const badges = badgesFor({ tags: [...tags] }, onlyHere);
      if (badges.childElementCount) row.append(badges);

      const subList = el("div", { className: "station-subitems" });
      for (const item of items) {
        const itemZh = zhName(item);
        const sub = el("div", { className: "station-subitem" });
        const head = el("div", { className: "station-subitem-head" }, [
          el("span", { className: "station-subitem-name", textContent: itemZh || item.name }),
        ]);
        if (itemZh) head.append(el("span", { className: "station-subitem-name-en", textContent: item.name }));
        const itemBadges = badgesFor(item, false);
        if (itemBadges.childElementCount) head.append(itemBadges);
        sub.append(head);

        const det = detailsFor(item);
        if (det.length) {
          sub.append(el("div", { className: "station-subitem-detail" }, det));
        }
        subList.append(sub);
      }

      return el("details", { className: "station-wrap" }, [
        el("summary", {}, [row]),
        el("div", { className: "station-detail" }, [subList]),
      ]);
    }

    const badges = badgesFor(rec, onlyHere);
    if (badges.childElementCount) row.append(badges);

    const detail = detailsFor(rec);
    if (!detail.length) return row;

    return el("details", { className: "station-wrap" }, [
      el("summary", {}, [row]),
      el("div", { className: "station-detail" }, detail),
    ]);
  }

  const stationAccordion = stationRow;

  /** The colour a phone paints its status bar and browser chrome. Each
   *  theme-color tag in index.html answers for one OS scheme, which is right on
   *  Auto; a theme picked by hand paints both with the page's own background,
   *  read off the body so the colour is not written down a third time. */
  function syncThemeColor() {
    const bg = getComputedStyle(document.body).backgroundColor;
    for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
      meta.dataset.auto ??= meta.content;
      meta.content = state.theme === "auto" ? meta.dataset.auto : bg;
    }
  }

  function render() {
    document.documentElement.dataset.theme = state.theme;
    syncThemeColor();
    renderChrome();
    renderControls();

    const board = document.getElementById("board");
    board.replaceChildren();
    // The hall page's written-out week is for readers that run no script.
    document.getElementById("prerender")?.remove();

    // The meal is the reader's: a day or a hall that does not serve it leaves
    // it picked, and each column says why it is empty. render() once swapped
    // in that day's last meal, after the chips were drawn -- the bar said
    // Dinner over a board of Saturday's lunch, and stepping back to Friday
    // brought Lunch along. Only upcoming(), on arrival, chooses a meal.

    const { spread, serving: servingHalls } = tally(matchesDiet);

    for (const [colIndex, hallId] of state.halls.entries()) {
      board.append(column(hallId, spread, servingHalls.length, colIndex));
    }

    // The columns are laid on the board's own rows so that the slots line up
    // across the halls (.board, in the stylesheet). The deepest column decides
    // how many rows there are: one for the header, one per card, and a last one
    // for the standing counters to run into.
    let cards = 1;
    let standing = false;
    for (const col of board.children) {
      const tail = col.lastElementChild.classList.contains("stations");
      if (tail) standing = true;
      cards = Math.max(cards, col.childElementCount - 1 - (tail ? 1 : 0));
    }
    board.style.setProperty("--rows", String(1 + cards + (standing ? 1 : 0)));

    // No columns at all means no hall served anything anywhere in the published
    // window -- a closure, not a fault. Said plainly, because a blank board
    // looks like something went wrong. Counted before the message is appended,
    // so the row arithmetic above never sees it.
    const closure = (DATA.closures || {})[state.date] || null;
    const columns = board.childElementCount;
    if (!columns) {
      const msg = closureMessage(closure);
      const emptyNode = msg
        ? el("p", { className: "empty empty-break" }, closureChildren(msg, closure))
        : el("p", { className: "empty", textContent: t("allShut") });
      if (msg && closure?.kind && emptyNode.dataset) emptyNode.dataset.kind = closure.kind;
      board.append(emptyNode);
    }

    // ...and how many halls are up decides how wide the board asks to be, which
    // on a wide enough screen is wider than the page (--width, in the
    // stylesheet). It goes on the board and nowhere else: the top bar, the title
    // and the chips keep the page's width whatever is selected, because controls
    // that move when you pick a hall are worse than a board you have to scroll.
    // A lone message is laid out as three columns would be, so it reads as a
    // notice across the board rather than one narrow orphaned card.
    board.style.setProperty("--cols", String(columns || 3));

    // Drawn again with the board: the strip stands in for these headers once
    // they have scrolled away. The board's width changes with it, and with
    // that whether there is a hall off either edge.
    renderPins();
    syncPagers();

    renderNotices(spread, servingHalls.length, columns);
    syncSnow(closure);
    // A render can switch the language under the tip or resize the row it points at.
    if (tour) drawTour(false);
    if (lateNightTip) drawLateNightTip();
    save();
    observeColumns(board);
  }

  /** How many of the selected halls serve each dish that passes `keep`, and
   *  which halls serve anything at all. A dish shown by exactly one of them is
   *  the reason to walk there. Counted over the day's menu only: every hall has
   *  a salad bar. */
  function tally(keep) {
    const spread = new Map();
    const serving = [];
    for (const hallId of state.halls) {
      const svc = service(state.date, hallId, state.meal);
      const dishes = [...svc.specials, ...svc.daily].map(resolve).filter(keep);
      if (dishes.length) serving.push(hallId);
      for (const rec of dishes) spread.set(rec.id, (spread.get(rec.id) || 0) + 1);
    }
    return { spread, serving };
  }

  /** Break greeting and reopen notice for a campus-wide closed day, or null. */
  function closureMessage(closure) {
    if (!closure) return null;
    const greeting = t("breakGreeting", closure.kind);
    const reopens = closure.reopens
      ? t("monthDay", new Date(closure.reopens + "T12:00:00"))
      : null;
    return { greeting, body: t("breakBody", reopens) };
  }

  function closureChildren(msg, closure = null) {
    const svgEl = (tag, attrs = {}, kids = []) => {
      if (typeof document === "undefined" || typeof document.createElementNS !== "function") {
        return null;
      }
      const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
      for (const kid of [].concat(kids)) {
        if (kid) node.append(kid);
      }
      return node;
    };
    const sparkleSvg = (size) => svgEl("svg", {
      viewBox: "0 0 24 24",
      width: size,
      height: size,
      fill: "currentColor",
      "aria-hidden": "true",
    }, [svgEl("path", { d: "M12 2L14.2 9.8L22 12L14.2 14.2L12 22L9.8 14.2L2 12L9.8 9.8L12 2Z" })]);

    const waveNodes = (text) => {
      let idx = 0;
      const out = [];
      const words = text.split(" ");
      words.forEach((word, wi) => {
        const chars = Array.from(word).map((ch) => {
          const chNode = el("span", { className: "break-wave-char", textContent: ch });
          chNode.style?.setProperty("--i", String(idx++));
          return chNode;
        });
        out.push(el("span", { className: "break-wave-word" }, chars));
        if (wi < words.length - 1) out.push(" ");
      });
      return out;
    };

    const bodyNodes = () => {
      const reopens = closure?.reopens
        ? t("monthDay", new Date(closure.reopens + "T12:00:00"))
        : null;
      if (reopens && msg.body.includes(reopens)) {
        const at = msg.body.indexOf(reopens);
        const before = msg.body.slice(0, at);
        const after = msg.body.slice(at + reopens.length);
        const dateCls = /^[.,。！]/.test(after) ? "break-date before-punct" : "break-date";
        return [
          before || null,
          el("strong", { className: dateCls, textContent: reopens }),
          after || null,
        ].filter(Boolean);
      }
      return [msg.body];
    };

    const innerKids = [];
    if (msg.greeting) {
      const emblem = el("span", { className: "break-emblem" }, sparkleSvg(16));
      emblem.setAttribute?.("aria-hidden", "true");
      const tag = el("span", { className: "break-tag" }, waveNodes(msg.greeting));
      tag.setAttribute?.("aria-label", msg.greeting);
      innerKids.push(el("span", { className: "break-head" }, [emblem, tag]));
      // Kept for screen-reader/plain-text concatenation; flex column collapses it visually.
      if (!/[！。]$/.test(msg.greeting)) innerKids.push(" ");
    }
    innerKids.push(el("span", { className: "break-body" }, bodyNodes()));

    const kids = [];
    if (msg.greeting) {
      const sparkles = [
        ["break-sparkle break-sparkle-1", 12],
        ["break-sparkle break-sparkle-2", 10],
        ["break-sparkle break-sparkle-3", 9],
      ];
      for (const [cls, size] of sparkles) {
        const node = el("span", { className: cls }, sparkleSvg(size));
        node.setAttribute?.("aria-hidden", "true");
        kids.push(node);
      }
    }
    kids.push(el("span", { className: "break-inner" }, innerKids));
    return kids;
  }

  // `delay` is when each flake enters at the top, so the screen starts clear
  // and fills progressively: one crystal at first, then closer together until
  // all 36 span the viewport by ~19s. `max(delay)` exceeds the earliest flake's
  // fall duration on both desktop and phone (1st, 3rd, 5th... entries, the only
  // ones `<= 720px` keeps), so early wraps overlap late entries without leaving
  // an empty band at the top. Both subsets mix crystals and dots evenly.
  const WINTER_FLAKES = [
    { x: "3.0%", size: 4, crystal: false, fall: "15.8s", sway: "3.8s", amp: "9px", delay: "6.2s", alpha: 0.44 },
    { x: "5.7%", size: 13, crystal: true, fall: "20.0s", sway: "5.3s", amp: "17px", delay: "12.8s", alpha: 0.30 },
    { x: "8.4%", size: 5, crystal: false, fall: "15.2s", sway: "3.6s", amp: "10px", delay: "18.6s", alpha: 0.40 },
    { x: "11.1%", size: 6, crystal: false, fall: "16.6s", sway: "3.7s", amp: "10px", delay: "8.0s", alpha: 0.36 },
    { x: "13.7%", size: 5, crystal: false, fall: "16.4s", sway: "3.7s", amp: "11px", delay: "14.1s", alpha: 0.42 },
    { x: "16.4%", size: 15, crystal: true, fall: "19.2s", sway: "4.5s", amp: "15px", delay: "1.1s", alpha: 0.36 },
    { x: "19.1%", size: 15, crystal: true, fall: "16.0s", sway: "4.7s", amp: "15px", delay: "9.5s", alpha: 0.38 },
    { x: "21.8%", size: 6, crystal: false, fall: "16.8s", sway: "3.8s", amp: "12px", delay: "15.5s", alpha: 0.38 },
    { x: "24.5%", size: 5, crystal: false, fall: "14.2s", sway: "3.4s", amp: "10px", delay: "3.6s", alpha: 0.42 },
    { x: "27.2%", size: 14, crystal: true, fall: "18.4s", sway: "4.6s", amp: "14px", delay: "11.0s", alpha: 0.42 },
    { x: "29.9%", size: 14, crystal: true, fall: "16.4s", sway: "4.8s", amp: "14px", delay: "16.8s", alpha: 0.40 },
    { x: "32.5%", size: 5, crystal: false, fall: "14.4s", sway: "3.3s", amp: "9px", delay: "5.6s", alpha: 0.39 },
    { x: "35.2%", size: 5, crystal: false, fall: "14.8s", sway: "3.5s", amp: "10px", delay: "12.3s", alpha: 0.38 },
    { x: "37.9%", size: 12, crystal: true, fall: "18.0s", sway: "4.7s", amp: "16px", delay: "18.2s", alpha: 0.37 },
    { x: "40.6%", size: 12, crystal: true, fall: "18.8s", sway: "5.2s", amp: "13px", delay: "7.4s", alpha: 0.34 },
    { x: "43.3%", size: 4, crystal: false, fall: "15.6s", sway: "3.4s", amp: "9px", delay: "13.7s", alpha: 0.43 },
    { x: "46.0%", size: 14, crystal: true, fall: "15.4s", sway: "4.6s", amp: "16px", delay: "0.0s", alpha: 0.44 },
    { x: "48.7%", size: 11, crystal: true, fall: "15.8s", sway: "5.0s", amp: "16px", delay: "9.0s", alpha: 0.33 },
    { x: "51.3%", size: 13, crystal: true, fall: "20.4s", sway: "5.1s", amp: "16px", delay: "15.0s", alpha: 0.35 },
    { x: "54.0%", size: 4, crystal: false, fall: "17.0s", sway: "3.9s", amp: "11px", delay: "2.8s", alpha: 0.44 },
    { x: "56.7%", size: 4, crystal: false, fall: "17.2s", sway: "4.0s", amp: "8px", delay: "10.5s", alpha: 0.46 },
    { x: "59.4%", size: 15, crystal: true, fall: "21.2s", sway: "5.0s", amp: "13px", delay: "16.4s", alpha: 0.39 },
    { x: "62.1%", size: 16, crystal: true, fall: "17.2s", sway: "4.4s", amp: "18px", delay: "5.0s", alpha: 0.42 },
    { x: "64.8%", size: 5, crystal: false, fall: "17.6s", sway: "4.0s", amp: "11px", delay: "11.9s", alpha: 0.41 },
    { x: "67.5%", size: 6, crystal: false, fall: "17.8s", sway: "4.1s", amp: "12px", delay: "17.7s", alpha: 0.37 },
    { x: "70.1%", size: 16, crystal: true, fall: "21.0s", sway: "4.3s", amp: "13px", delay: "6.8s", alpha: 0.45 },
    { x: "72.8%", size: 17, crystal: true, fall: "17.6s", sway: "4.2s", amp: "13px", delay: "13.2s", alpha: 0.46 },
    { x: "75.5%", size: 4, crystal: false, fall: "16.2s", sway: "3.6s", amp: "11px", delay: "19.1s", alpha: 0.40 },
    { x: "78.2%", size: 6, crystal: false, fall: "13.8s", sway: "3.1s", amp: "12px", delay: "8.5s", alpha: 0.36 },
    { x: "80.9%", size: 17, crystal: true, fall: "16.8s", sway: "4.4s", amp: "15px", delay: "14.6s", alpha: 0.48 },
    { x: "83.6%", size: 13, crystal: true, fall: "16.6s", sway: "4.9s", amp: "14px", delay: "2.0s", alpha: 0.40 },
    { x: "86.3%", size: 4, crystal: false, fall: "13.6s", sway: "3.0s", amp: "8px", delay: "10.0s", alpha: 0.46 },
    { x: "88.9%", size: 4, crystal: false, fall: "14.0s", sway: "3.2s", amp: "9px", delay: "15.9s", alpha: 0.45 },
    { x: "91.6%", size: 12, crystal: true, fall: "17.8s", sway: "5.4s", amp: "18px", delay: "4.3s", alpha: 0.32 },
    { x: "94.3%", size: 11, crystal: true, fall: "19.6s", sway: "5.5s", amp: "17px", delay: "11.4s", alpha: 0.31 },
    { x: "97.0%", size: 5, crystal: false, fall: "14.6s", sway: "3.2s", amp: "10px", delay: "17.3s", alpha: 0.42 },
  ];
  let snowVisibilityWired = false;

  /** Full-screen drifting snowfall while viewing a winter-break day. */
  function syncSnow(closure) {
    if (typeof document === "undefined" || !document.body) return;
    const existing = document.getElementById("winter-snow");
    if (closure?.kind !== "winter") {
      existing?.remove();
      return;
    }
    if (existing) return;

    const crystalSvg = (size) => {
      if (typeof document.createElementNS !== "function") return null;
      const svgNode = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svgNode.setAttribute("viewBox", "0 0 24 24");
      svgNode.setAttribute("width", String(size));
      svgNode.setAttribute("height", String(size));
      svgNode.setAttribute("fill", "none");
      svgNode.setAttribute("stroke", "currentColor");
      svgNode.setAttribute("stroke-width", "1.7");
      svgNode.setAttribute("stroke-linecap", "round");
      svgNode.setAttribute("stroke-linejoin", "round");
      svgNode.setAttribute("aria-hidden", "true");
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute(
        "d",
        "M12 2V22M3.34 7L20.66 17M20.66 7L3.34 17" +
        "M9.5 4.5L12 7L14.5 4.5M9.5 19.5L12 17L14.5 19.5" +
        "M4.5 10L7.5 9.5L6.8 6.5M19.5 14L16.5 14.5L17.2 17.5" +
        "M17.2 6.5L16.5 9.5L19.5 10M6.8 17.5L7.5 14.5L4.5 14",
      );
      svgNode.append(path);
      return svgNode;
    };

    const flakes = WINTER_FLAKES.map((f) => {
      const glyph = f.crystal
        ? crystalSvg(f.size)
        : (() => {
            const dot = el("span", { className: "snow-dot" });
            dot.style?.setProperty("--size", `${f.size}px`);
            return dot;
          })();
      const sway = el("span", { className: "snow-sway" }, glyph);
      sway.style?.setProperty("--sway-dur", f.sway);
      sway.style?.setProperty("--sway", f.amp);
      sway.style?.setProperty("--alpha", String(f.alpha));
      const drop = el("span", { className: "snow-drop" }, sway);
      drop.style?.setProperty("--x", f.x);
      drop.style?.setProperty("--fall-dur", f.fall);
      drop.style?.setProperty("--delay", f.delay);
      return drop;
    });

    const layer = el("div", { id: "winter-snow", className: "winter-snow" }, flakes);
    layer.setAttribute?.("aria-hidden", "true");
    if (layer.dataset) layer.dataset.paused = document.hidden ? "true" : "false";
    document.body.append(layer);

    if (!snowVisibilityWired && typeof document.addEventListener === "function") {
      snowVisibilityWired = true;
      document.addEventListener("visibilitychange", () => {
        const node = document.getElementById("winter-snow");
        if (node?.dataset) node.dataset.paused = document.hidden ? "true" : "false";
      });
    }
  }

  /** Whatever the specials calendar says to the whole campus at once, and the
   *  one thing the line of counts over the board used to say that nothing else
   *  does: that the halls picked are serving exactly the same menu, so there is
   *  nothing to compare. The counts themselves are in every column's header. */
  function renderNotices(spread, servingCount, columns = 0) {
    const node = document.getElementById("notices");
    const items = [];
    const closure = columns > 0 ? (DATA.closures || {})[state.date] : null;
    const msg = closureMessage(closure);
    if (msg) {
      const notice = el("p", { className: "notice notice-break" }, closureChildren(msg, closure));
      if (closure?.kind && notice.dataset) notice.dataset.kind = closure.kind;
      items.push(notice);
    }
    for (const text of noticesFor(state.date)) {
      const zh = zhSpecial(text);
      const line = el("p", { className: "notice" }, [
        el("span", { className: "special-tag", textContent: t("special") }),
        el("span", { textContent: zh || text }),
      ]);
      if (zh) line.append(el("span", { className: "special-en", textContent: text }));
      items.push(line);
    }
    // Not said of a late night: its one listed item is the shakes, which is
    // all R&DE publishes, not all that is served -- the two late nights cook
    // different food, and "go to the nearest one" would be our invention.
    const identical = state.meal !== "Late Night" && servingCount >= 2 && spread.size > 0 &&
      [...spread.values()].every((n) => n === servingCount);
    if (identical) items.push(el("p", { className: "notice", textContent: t("identical") }));
    node.replaceChildren(...items);
  }

  // The logos run from Branner's roundel, taller than it is wide, to Lakeside's
  // 5:1 wordmark. One height for all of them makes the wordmarks run long and
  // one width makes the roundels tower, so the height gives way to the aspect
  // ratio part of the way: a wide logo gets shorter but not so short that its
  // lettering goes illegible. Capped so no logo pushes into the name.
  const LOGO = { h: 38, give: 0.45, maxW: 80, maxH: 36 };
  function logoSize(ratio) {
    let h = Math.min(LOGO.h / ratio ** LOGO.give, LOGO.maxH);
    let w = h * ratio;
    if (w > LOGO.maxW) { w = LOGO.maxW; h = w / ratio; }
    return [Math.round(w), Math.round(h)];
  }

  /** The hall's logo, in the slot that holds a header's top line to one height.
   *  The slot is returned whether or not this hall has a logo: with nothing in
   *  it, it still holds this hall's hours level with the ones beside it. R&DE
   *  publishes the logos only inside one map image, so a new hall has none
   *  until someone reads its box off that map. */
  function hallLogo(hall) {
    const slot = el("div", { className: "col-logo" });
    const logoData = (state.meal === "Late Night" && hall.late_night_logo)
      ? hall.late_night_logo
      : hall.logo;
    if (!logoData) return slot;

    const [w, h] = logoSize(logoData.w / logoData.h);
    const img = el("img", {
      src: PAGE.root + "logo/" + logoData.file,
      // Decorative: the hall's name is right beside it, and reading the logo
      // out as well would just say it twice.
      alt: "",
      width: w,
      height: h,
      decoding: "async",
    });
    img.style.setProperty("--logo-w", w + "px");
    img.style.setProperty("--logo-h", h + "px");
    slot.append(img);
    return slot;
  }

  function column(hallId, spread, servingCount = 0, colIndex = 0) {
    const hall = hallById.get(hallId);
    const col = el("section", { className: "column" });
    hallColours(col, hall);
    // Which hall this column is drawn for, for the pinned row to read back.
    col.dataset.hall = hallId;

    const svc = service(state.date, hallId, state.meal);
    // Specials lead, whatever the sort: meat-first reorders the rest only.
    const specials = svc.specials.map(resolve).filter(matchesDiet);
    let daily = svc.daily.map(resolve).filter(matchesDiet);
    const stations = svc.stations.map(resolve).filter(matchesDiet);

    if (state.meatFirst) {
      daily = daily
        .map((r, i) => [r, i])
        .sort((a, b) => (PROTEIN[b[0].category] ? 1 : 0) - (PROTEIN[a[0].category] ? 1 : 0)
          || a[1] - b[1])
        .map(([r]) => r);
    }

    const span = hoursFor(state.date, hallId, state.meal);
    const status = serviceStatus(state.date, span);

    // Beside the name rather than above it, so the logo costs no height of its own.
    const logo = hallLogo(hall);

    // The name is underlined in the hall's colour -- the specials poster prints
    // it on a bar of that colour -- so the board and the poster read as one key.
    const title = el("div", { className: "col-title" }, [
      el("h2", { className: "col-name" }, [el("span", { textContent: hall.short })]),
    ]);
    let concept = (state.lang === "zh" && hall.concept_zh) || hall.concept;
    if (state.meal === "Late Night" && hall.late_night) {
      concept = (state.lang === "zh" && hall.late_night.name_zh) || hall.late_night.name;
    }
    if (concept) {
      title.append(el("p", { className: "col-concept", textContent: concept }));
    }
    const head = el("header", { className: "col-head" }, [
      el("div", { className: "col-top" }, [title, logo]),
    ]);

    // Two lines, each read across the headers: when it serves, then what it has.
    const when = el("p", { className: "col-when" });
    if (span) {
      when.append(el("span", {
        className: "hours",
        textContent: `${fmtTime(span[0])} – ${fmtTime(span[1])}`,
      }));
    }
    if (status) {
      when.append(el("span", {
        className: `status status-${status}`,
        textContent: t("status", status),
      }));
    }
    const stats = el("p", { className: "col-stats" }, [
      el("span", { className: "count", textContent: t("count", specials.length + daily.length) }),
    ]);
    const onlyHere = servingCount >= 2
      ? [...specials, ...daily].filter((r) => spread.get(r.id) === 1).length
      : 0;
    if (onlyHere) {
      stats.append(el("span", { className: "only-count", textContent: t("onlyCount", onlyHere) }));
    }
    if (hall.address) {
      stats.append(el("a", {
        className: "maplink",
        href: "https://maps.google.com/?q=" + encodeURIComponent(hall.address),
        target: "_blank",
        rel: "noopener",
        textContent: t("map"),
      }));
    }
    head.append(el("div", { className: "col-meta" }, [when, stats]));
    col.append(head);

    if (!svc.specials.length && !svc.daily.length && !svc.stations.length) {
      col.append(el("div", {
        className: "empty",
        textContent: emptyReason(state.date, hallId, state.meal),
      }));
      return col;
    }

    const isUnique = (rec) => servingCount >= 2 && spread.get(rec.id) === 1;

    if (!specials.length && !daily.length) {
      if (!stations.length) {
        col.append(el("div", {
          className: "empty",
          textContent: state.diet.length ? t("noMatch") : t("noneListed"),
        }));
      } else if (!state.diet.length) {
        col.append(el("div", {
          className: "empty",
          textContent: t("noneListed"),
        }));
      }
    } else {
      let cardCount = 0;
      let imageCount = 0;
      const isAboveFold = () => colIndex < 2 && cardCount < 2;
      const isLcp = (rec) => colIndex === 0 && Boolean(rec.image) && imageCount === 0;

      for (const rec of specials) {
        col.append(dishCard(rec, isUnique(rec), true, isAboveFold(), isLcp(rec)));
        if (rec.image) imageCount++;
        cardCount++;
      }
      for (const rec of daily) {
        if (rec.isStationGroup) {
          col.append(stationRow(rec, isUnique(rec)));
        } else {
          col.append(dishCard(rec, isUnique(rec), false, isAboveFold(), isLcp(rec)));
          if (rec.image) imageCount++;
          cardCount++;
        }
      }
    }

    if (stations.length) {
      const wrap = el("section", { className: "stations" });
      const head = el("div", { className: "stations-head" }, [
        el("span", { className: "stations-title", textContent: t("alwaysHere") }),
        el("span", { className: "stations-count", textContent: String(stations.length) }),
      ]);
      const toggle = el("button", {
        className: "stations-toggle",
        type: "button",
        textContent: t("toggle", state.stations),
      });
      toggle.addEventListener("click", () => {
        state.stations = !state.stations;
        render();
      });
      head.append(toggle);
      wrap.append(head);
      // Runs from the row under this hall's last card to the bottom of the
      // board; see .stations in the stylesheet. Read before the block is
      // appended, so the count is the header plus this hall's cards.
      wrap.style.gridRow = `${col.childElementCount + 1} / -1`;

      if (state.stations) {
        const list = el("div", { className: "station-list" });
        for (const rec of stations) {
          list.append(stationRow(rec, false));
        }
        wrap.append(list);
      }
      col.append(wrap);
    }

    return col;
  }

  // ---------- the hall row, pinned ----------
  //
  // A few dishes down a column and its header is gone, and with it the one
  // thing that says which hall you are reading. The header cannot simply be
  // made sticky -- .board scrolls sideways, which makes it the scrollport a
  // sticky child would anchor to, not the page -- so the two parts worth
  // keeping, the name and the logo, are drawn again in a strip laid over the
  // board. The hours, the concept line and the counts are read once at the top
  // and not again, which is why the collapsed tile is not a smaller header but
  // only those two things.
  //
  // An overlay, like the tour's ring and for the same reason: the board's own
  // layout is untouched, so nothing here can knock the columns out of step.
  // Its tiles are placed from the columns' own measurements rather than from a
  // second copy of the grid arithmetic, so a sideways scroll, a resize or any
  // change to how wide a column is comes out right for free.

  const pinned = document.getElementById("pinned");
  let pinQueued = false;

  const columns = () =>
    document.getElementById("board").querySelectorAll(":scope > .column");

  /** Whether the strip belongs on screen, from where the page's sticky bottom
   *  edge is: the headers have gone under it, and the board has not itself
   *  scrolled past it -- a strip left hanging over the footer names columns
   *  that are no longer there. */
  function pinsFit(line, height, headBottom, boardBottom) {
    return headBottom <= line && boardBottom >= line + height;
  }

  /** Rebuilt with the board, so the tiles are the columns that are up now. */
  function renderPins() {
    pinned.replaceChildren(...[...columns()].map((col) => {
      const hall = hallById.get(col.dataset.hall);
      const pin = el("div", { className: "pin" }, [
        el("p", { className: "pin-name" }, [el("span", { textContent: hall.short })]),
        hallLogo(hall),
      ]);
      hallColours(pin, hall);
      return pin;
    }));
    syncPins();
  }

  /** Where the window stops being covered by what is pinned at its top. The
   *  whole top bar on a desktop; on a phone that bar is display: contents and
   *  has no box of its own, and only the day and meal row stays pinned.
   *  Whichever of the two is really there reaches furthest down the page. */
  function stickyLine() {
    return Math.max(...[".top", ".bar"].map((sel) => {
      const node = document.querySelector(sel);
      return node.getClientRects().length ? node.getBoundingClientRect().bottom : 0;
    }));
  }

  /** Hang the strip off whatever is pinned at the top of the page and lay each
   *  tile over its column. */
  function syncPins() {
    const cols = columns();
    if (!cols.length) {
      pinned.classList.remove("is-on");
      return;
    }

    const line = stickyLine();

    // Every header is in the board's first row, so one of them answers for all.
    const head = cols[0].querySelector(".col-head").getBoundingClientRect();
    const box = document.getElementById("board").getBoundingClientRect();
    const on = pinsFit(line, pinned.offsetHeight, head.bottom, box.bottom);
    pinned.classList.toggle("is-on", on);
    if (!on) return;

    pinned.style.top = `${line}px`;
    pinned.style.left = `${box.left}px`;
    pinned.style.width = `${box.width}px`;
    [...pinned.children].forEach((pin, i) => {
      const col = cols[i].getBoundingClientRect();
      pin.style.left = `${col.left - box.left}px`;
      pin.style.width = `${col.width}px`;
    });
  }

  function pinsMoved() {
    if (pinQueued) return;
    pinQueued = true;
    requestAnimationFrame(() => {
      pinQueued = false;
      syncPins();
      syncPagers();
    });
  }

  // ---------- sideways, with a mouse ----------
  //
  // A mouse wheel only scrolls down, and the board's scrollbar is under its
  // last row, so with more halls up than the window holds a mouse had no way
  // across short of scrolling to the bottom of the menu and back. A button on
  // each edge steps one hall that way. Like the strip, it is an overlay placed
  // from measurements, and CSS keeps it off anything without a fine pointer
  // (see .pager).

  const pagers = [
    [document.getElementById("pager-prev"), -1],
    [document.getElementById("pager-next"), 1],
  ];
  // Where the last step is headed while it is still sliding there, so a second
  // click goes one hall past it rather than to the same hall again. It expires
  // instead of waiting on scrollend, which Safari has only lately had.
  let aim = null;

  /** Where each column starts, in the board's own scroll coordinates: the
   *  scrollLeft that puts it at the snapping edge. */
  function columnStarts(board) {
    const edge = board.getBoundingClientRect().left +
      parseFloat(getComputedStyle(board).paddingLeft);
    return [...columns()].map((col) =>
      col.getBoundingClientRect().left - edge + board.scrollLeft);
  }

  function step(dir) {
    const board = document.getElementById("board");
    const from = aim && performance.now() < aim.until ? aim.left : board.scrollLeft;
    const starts = columnStarts(board);
    const to = dir > 0
      ? starts.find((x) => x > from + 2)
      : starts.filter((x) => x < from - 2).pop();
    if (to === undefined) return;
    const left = Math.max(0, Math.min(to, board.scrollWidth - board.clientWidth));
    aim = { left, until: performance.now() + 600 };
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    board.scrollTo({ left, behavior: still ? "auto" : "smooth" });
  }

  for (const [button, dir] of pagers) button.addEventListener("click", () => step(dir));

  /** Show a button only while there is a hall its way, and hold the pair in the
   *  middle of the window below the top bar -- carried down with the headers at
   *  the top of the page and up with the board's last row at the bottom, so it
   *  never hangs over the footer or the title. */
  function syncPagers() {
    const board = document.getElementById("board");
    // The stylesheet decides where they exist at all (never on a phone); a
    // button it has hidden has no height and nothing here to place.
    const size = pagers[0][0].offsetHeight;
    if (!size) return;
    const box = board.getBoundingClientRect();
    const head = board.querySelector(".col-head");
    const line = stickyLine();
    const y = Math.min(
      Math.max((line + innerHeight) / 2, (head ? head.getBoundingClientRect().bottom : box.top) + size),
      box.bottom - 2 * size,
    );
    const inView = y >= line + size / 2 && y <= innerHeight - size;
    const room = board.scrollWidth - board.clientWidth;
    const inset = parseFloat(getComputedStyle(board).paddingLeft);

    for (const [button, dir] of pagers) {
      const more = dir < 0 ? board.scrollLeft > 2 : board.scrollLeft < room - 2;
      const on = Boolean(head) && inView && room > 2 && more;
      button.classList.toggle("is-on", on);
      if (!on) continue;
      // Centred on the edge the columns are cut at.
      const x = dir < 0 ? box.left + inset : box.right - inset;
      button.style.left = `${x - size / 2}px`;
      button.style.top = `${y - size / 2}px`;
    }
  }

  // Captured, because the board scrolling sideways does not bubble its scroll.
  document.addEventListener("scroll", pinsMoved, { capture: true, passive: true });
  addEventListener("resize", pinsMoved);

  // ---------- controls ----------

  function chip(label, pressed, onClick, extra = {}) {
    const b = el("button", {
      className: "chip" + (extra.className ? " " + extra.className : ""),
      type: "button",
      ...extra.props,
    });
    b.setAttribute("aria-pressed", String(pressed));
    b.append(el("span", { className: "label", textContent: label }));
    if (extra.short) b.lastChild.dataset.short = extra.short;
    if (extra.sub) b.append(el("span", { className: "sub", textContent: extra.sub }));
    if (extra.hall) hallColours(b, extra.hall);
    b.addEventListener("click", onClick);
    return b;
  }

  function renderControls() {
    // A calendar strip: the day's name over its date, and the full date on
    // hover. No month: the week in view is this one, and a 31 followed by a 1
    // says where the month turns.
    document.getElementById("days").replaceChildren(...DATA.window.map((iso) =>
      chip(dayLabel(iso), iso === state.date, () => {
        state.date = iso;
        render();
      }, {
        className: "chip-day",
        sub: String(Number(iso.slice(8))),
        short: iso === TOMORROW && t("tomorrowShort",
          new Date(iso + "T12:00:00").toLocaleDateString(locale(), { weekday: "short" })),
        props: { title: dayFull(iso) },
      })));

    const meals = availableMeals(state.date);
    document.getElementById("meals").replaceChildren(...MEALS.map((m) =>
      chip(t("meal", m), m === state.meal, () => {
        if (lateNightTip) endLateNightTip("chip");
        if (state.meal !== m) {
          state.meal = m;
          trackEvent("select_meal", { meal: m, method: "chip" });
          render();
        }
      }, {
        className: "chip-seg",
        // Spread rather than `id: undefined`, which el() would write out as
        // id="undefined" on the other three.
        props: {
          disabled: !meals.includes(m),
          ...(m === "Late Night" && { id: "meal-late-night" }),
        },
      })));

    document.getElementById("halls").replaceChildren(...DATA.halls.map((h) =>
      chip(h.short, state.halls.includes(h.id), () => {
        const picked = new Set(state.halls);
        if (!picked.delete(h.id)) picked.add(h.id);
        state.halls = hallOrder(picked.size ? picked : [h.id]);
        borrowed.delete("halls");
        const actuallySelected = state.halls.includes(h.id);
        trackEvent("toggle_hall_filter", {
          hall_id: h.id,
          hall_name: h.short,
          action: actuallySelected ? "turn_on" : "turn_off",
          total_selected: state.halls.length,
        });
        render();
      }, { className: "chip-hall", hall: h })));

    // Nothing to pick over a break. Hide the row rather than leave a label with
    // an empty line under it, which reads as a control that failed to load.
    document.getElementById("halls").parentElement.hidden = !DATA.halls.length;

    document.getElementById("diet").replaceChildren(
      ...DIET.map((d) =>
        chip(t("diet", d), state.diet.includes(d.key), () => {
          const i = state.diet.indexOf(d.key);
          const willTurnOn = i < 0;
          if (i >= 0) {
            state.diet.splice(i, 1);
          } else {
            if (d.key === "vegan") {
              const vegIdx = state.diet.indexOf("vegetarian");
              if (vegIdx >= 0) state.diet.splice(vegIdx, 1);
            } else if (d.key === "vegetarian") {
              const vgnIdx = state.diet.indexOf("vegan");
              if (vgnIdx >= 0) state.diet.splice(vgnIdx, 1);
            }
            state.diet.push(d.key);
          }
          trackEvent("toggle_diet_filter", {
            diet: d.key,
            action: willTurnOn ? "turn_on" : "turn_off",
          });
          render();
        })),
      chip(t("meatFirst"), state.meatFirst, () => {
        state.meatFirst = !state.meatFirst;
        render();
      }, { className: "chip-view" }),
      chip(t("photos"), state.photos, () => {
        state.photos = !state.photos;
        render();
      }, { className: "chip-view" }),
      chip(t("reset"), false, () => {
        state.diet = [];
        state.meatFirst = fallback.meatFirst;
        state.photos = fallback.photos;
        const resetHalls = hallOrder(fallback.halls);
        state.halls = resetHalls.length ? resetHalls : DATA.halls.slice(0, 1).map((h) => h.id);
        borrowed.delete("halls");
        save();
        render();
      }, { className: "chip-reset" }),
    );

    const theme = document.getElementById("theme");
    theme.textContent = t("theme", state.theme);
    // Picks the drawn icon in app.css.
    theme.dataset.mode = state.theme;
  }

  /** The text that lives in index.html rather than in a chip: labels, the
   *  masthead and the footer. Rebuilt on every render because switching
   *  language rewrites all of it. */
  function renderChrome() {
    // Not just for screen readers: it is what picks the CJK font in app.css.
    document.documentElement.lang = state.lang === "zh" ? "zh-Hans" : "en";
    // A hall's page keeps its own title: it is what a search result shows.
    const pageHall = PAGE.hall && hallById.get(PAGE.hall);
    document.title = pageHall ? t("hallTitle", pageHall.name) : t("docTitle");

    document.getElementById("brand").replaceChildren(
      t("brandA"), el("span", { textContent: t("brandB") }));

    for (const [id, key] of [["lbl-day", "lblDay"], ["lbl-meal", "lblMeal"],
                             ["lbl-halls", "lblHalls"], ["lbl-filter", "lblFilter"]]) {
      document.getElementById(id).textContent = t(key);
    }

    const link = (href, text) =>
      el("a", { href, target: "_blank", rel: "noopener", textContent: text });
    const built = (state.lang === "zh" && DATA.generated_at_zh) || DATA.generated_at;
    document.getElementById("foot-feedback").replaceChildren(
      ...t("footerFeedback", (text) => reportLink("footer", text)));
    document.getElementById("foot-note").textContent = t("footerNote");
    document.getElementById("foot-src").replaceChildren(...t("footerSrc", link, built));

    const lang = document.getElementById("lang");
    lang.textContent = t("langChip");
    lang.dataset.short = t("langShort");
    lang.setAttribute("aria-label", t("langLabel"));

    document.getElementById("foot-halls").textContent = t("footHalls");

    document.getElementById("share-label").textContent = t("share");
    document.getElementById("share").title = t("shareTip");

    // Icons only, so the name is the button's label and, for a mouse, its tooltip.
    for (const [button, dir] of pagers) {
      button.title = t("pager", dir);
      button.setAttribute("aria-label", t("pager", dir));
    }
  }

  // ---------- first-visit tour ----------
  //
  // Six stops, shown once per browser. The flag lives apart from STORE, so
  // Reset or a STORE bump does not replay the tour to someone who has seen it.
  //
  // The ring and the tip are overlays laid over the target, not styles on it:
  // on a phone each control row is a horizontal scroller with a masked edge,
  // which would clip a ring drawn on the row's own children.
  const TOUR_SEEN = "bsdm.tour.v1";
  const TOUR = [
    { key: "tourDay", target: () => document.getElementById("days").parentElement },
    { key: "tourMeal", target: () => document.getElementById("meals") },
    { key: "tourHalls", target: () => document.getElementById("halls").parentElement },
    { key: "tourShare", target: () => document.getElementById("share") },
    { key: "tourLang", target: () => document.getElementById("lang") },
    { key: "tourTheme", target: () => document.getElementById("theme") },
  ];
  let tour = null;

  function startTour() {
    try {
      if (localStorage.getItem(TOUR_SEEN)) {
        startLateNightTip();
        return;
      }
      // Written up front, as on neilmin.github.io: leaving mid-tour counts as seen.
      localStorage.setItem(TOUR_SEEN, "1");
    } catch {
      return; // with nowhere to remember it, it would show on every visit
    }
    // A stop whose control is not on the page is dropped rather than drawn
    // over nothing: over a break there are no halls to pick and that row is
    // hidden. Settled once, here, because DATA does not change under a session.
    const stops = TOUR.filter((s) => {
      const node = s.target();
      return node && node.getClientRects().length;
    });
    if (!stops.length) return;
    tour = {
      step: 0,
      stops,
      ring: el("div", { className: "tour-ring" }),
      tip: el("div", { className: "tour-tip", role: "dialog" }),
      row: null,
    };
    document.body.append(tour.ring, tour.tip);
    addEventListener("resize", placeTour);
    // Captured, because a scrolling control row does not bubble its scroll.
    document.addEventListener("scroll", placeTour, true);
    drawTour(true);
    // Only now, so the ring's first placement is a jump rather than a glide in
    // from the corner.
    requestAnimationFrame(() => tour && tour.ring.classList.add("tour-glide"));
  }

  /** Put the phone's scrolled control row back the way the tour found it. */
  function leaveStep() {
    if (tour.row) tour.row[0].scrollLeft = tour.row[1];
    tour.row = null;
  }

  function stepTour() {
    leaveStep();
    tour.step += 1;
    drawTour(true);
  }

  function endTour() {
    leaveStep();
    tour.ring.remove();
    tour.tip.remove();
    tour = null;
    removeEventListener("resize", placeTour);
    document.removeEventListener("scroll", placeTour, true);
    setTimeout(startLateNightTip, 300);
  }

  /** Fill the tip for the current stop. `arriving` is false when a render
   *  redraws it in place, which must neither scroll the row nor move focus. */
  function drawTour(arriving) {
    const stop = tour.stops[tour.step];
    const [title, body] = t(stop.key);
    const last = tour.step === tour.stops.length - 1;

    const next = el("button", {
      type: "button",
      className: "tour-next",
      textContent: t(last ? "tourDone" : "tourNext"),
    });
    next.addEventListener("click", last ? endTour : stepTour);
    const actions = el("div", { className: "tour-actions" }, [
      el("span", { className: "tour-count", textContent: `${tour.step + 1} / ${tour.stops.length}` }),
    ]);
    if (!last) {
      const skip = el("button", { type: "button", className: "tour-skip", textContent: t("tourSkip") });
      skip.addEventListener("click", endTour);
      actions.append(skip);
    }
    actions.append(next);

    tour.tip.setAttribute("aria-label", title);
    tour.tip.replaceChildren(
      el("p", { className: "tour-title", textContent: title }),
      el("p", { className: "tour-body", textContent: body }),
      actions,
    );

    if (arriving) {
      const target = stop.target();
      const row = target.closest(".controls");
      if (row) {
        tour.row = [row, row.scrollLeft];
      }
      target.scrollIntoView({ block: "nearest", inline: "nearest" });
      next.focus({ preventScroll: true });
    }
    placeTour();
  }

  function placeTour() {
    if (!tour) return;
    const target = tour.stops[tour.step].target();
    const r = target.getBoundingClientRect();
    // Ring only the part you can see: on a phone the week runs off the row's edge.
    const row = target.closest(".controls");
    const clip = row ? row.getBoundingClientRect() : { left: 0, right: innerWidth };
    const left = Math.max(r.left, clip.left, 8);
    const right = Math.min(r.right, clip.right, innerWidth - 8);
    const pad = 5;
    Object.assign(tour.ring.style, {
      left: `${left - pad}px`,
      top: `${r.top - pad}px`,
      width: `${right - left + 2 * pad}px`,
      height: `${r.height + 2 * pad}px`,
    });

    const w = tour.tip.offsetWidth;
    const mid = (left + right) / 2;
    const x = Math.min(Math.max(mid - w / 2, 12), innerWidth - w - 12);
    tour.tip.style.left = `${x}px`;
    tour.tip.style.top = `${r.bottom + pad + 10}px`;
    tour.tip.style.setProperty("--arrow", `${Math.min(Math.max(mid - x, 18), w - 18)}px`);
  }

  // ---------- feature notice: Late Night ----------
  //
  // One-time announcement popup highlighting the "Late Night" tab for visitors
  // who haven't seen it yet. Uses the same overlay classes as the tour (.tour-ring, .tour-tip).
  const LATE_NIGHT_TIP_SEEN = "bsdm.tip.late_night.v1";
  let lateNightTip = null;

  function startLateNightTip() {
    // Only where the tab can be opened. Halls with no late night among the
    // chosen, a day it does not run, a break: the chip is disabled, "View Late
    // Night" would open an empty board, and the one showing is kept for later.
    const target = document.getElementById("meal-late-night");
    if (!target || target.disabled || !target.getClientRects().length) return;
    try {
      if (localStorage.getItem(LATE_NIGHT_TIP_SEEN)) return;
      localStorage.setItem(LATE_NIGHT_TIP_SEEN, "1");
    } catch {
      return;
    }

    target.scrollIntoView({ block: "nearest", inline: "nearest" });

    const ring = el("div", { className: "tour-ring" });
    const tip = el("div", { className: "tour-tip", role: "dialog" });
    lateNightTip = { target, ring, tip };

    document.body.append(ring, tip);
    addEventListener("resize", placeLateNightTip);
    document.addEventListener("scroll", placeLateNightTip, true);

    const onDocClick = (e) => {
      if (tip.contains(e.target) || target.contains(e.target)) return;
      endLateNightTip("dismissed");
    };
    lateNightTip.onDocClick = onDocClick;
    setTimeout(() => {
      if (lateNightTip) document.addEventListener("click", onDocClick, true);
    }, 50);

    drawLateNightTip();
    trackEvent("late_night_tip", { action: "shown" });
    requestAnimationFrame(() => lateNightTip && ring.classList.add("tour-glide"));
  }

  function drawLateNightTip() {
    if (!lateNightTip) return;
    const [title, body] = t("lateNightTip");
    const dismiss = el("button", {
      type: "button",
      className: "tour-next",
      textContent: t("tourDone"),
    });
    dismiss.addEventListener("click", () => endLateNightTip("dismissed"));

    const tryBtn = el("button", {
      type: "button",
      className: "tour-skip",
      textContent: t("lateNightTipAction"),
    });
    tryBtn.addEventListener("click", () => {
      endLateNightTip("opened");
      if (state.meal !== "Late Night") {
        state.meal = "Late Night";
        trackEvent("select_meal", { meal: "Late Night", method: "tip" });
        render();
      }
    });

    const actions = el("div", {
      className: "tour-actions",
      style: "justify-content: flex-end; gap: 8px;",
    }, [tryBtn, dismiss]);

    lateNightTip.tip.setAttribute("aria-label", title);
    lateNightTip.tip.replaceChildren(
      el("p", { className: "tour-title", textContent: title }),
      el("p", { className: "tour-body", textContent: body }),
      actions,
    );
    placeLateNightTip();
  }

  function placeLateNightTip() {
    if (!lateNightTip) return;
    const target = lateNightTip.target;
    const r = target.getBoundingClientRect();
    const row = target.closest(".controls");
    const clip = row ? row.getBoundingClientRect() : { left: 0, right: innerWidth };
    const left = Math.max(r.left, clip.left, 8);
    const right = Math.min(r.right, clip.right, innerWidth - 8);
    const pad = 5;
    Object.assign(lateNightTip.ring.style, {
      left: `${left - pad}px`,
      top: `${r.top - pad}px`,
      width: `${right - left + 2 * pad}px`,
      height: `${r.height + 2 * pad}px`,
    });

    const w = lateNightTip.tip.offsetWidth;
    const mid = (left + right) / 2;
    const x = Math.min(Math.max(mid - w / 2, 12), innerWidth - w - 12);
    lateNightTip.tip.style.left = `${x}px`;
    lateNightTip.tip.style.top = `${r.bottom + pad + 10}px`;
    lateNightTip.tip.style.setProperty("--arrow", `${Math.min(Math.max(mid - x, 18), w - 18)}px`);
  }

  // `late_night_tip` says how often the notice is seen and what is done with
  // it: shown, opened (its button), chip (a meal chip pressed under it),
  // dismissed. `action` and `method` are parameters GA already has custom
  // dimensions for, so neither needs registering.
  function endLateNightTip(action) {
    if (!lateNightTip) return;
    if (action) trackEvent("late_night_tip", { action });
    if (lateNightTip.onDocClick) {
      document.removeEventListener("click", lateNightTip.onDocClick, true);
    }
    lateNightTip.ring.remove();
    lateNightTip.tip.remove();
    lateNightTip = null;
    removeEventListener("resize", placeLateNightTip);
    document.removeEventListener("scroll", placeLateNightTip, true);
  }

  // ---------- sharing ----------
  //
  // The button sits beside the headline because the headline is the name of
  // what gets shared: this day, this meal, these halls (see readLink). A phone
  // gets its own share sheet; anything without one gets the line and the link
  // on the clipboard. So does WeChat's browser, where much of this is headed:
  // its share is the ··· menu, which sends the page as it was opened.

  /** What goes with the link: enough that the chat learns something without opening it. */
  function shareLine() {
    const name = (id) => hallById.get(id)?.short || id;
    const parts = [
      t("shareWhen", t("meal", state.meal), new Date(state.date + "T12:00:00")),
      state.halls.length > 4 ? t("shareHalls", state.halls.length) : state.halls.map(name).join(" vs "),
    ];
    const at = state.halls.find((id) => service(state.date, id, state.meal).specials.length);
    if (at) {
      const rec = resolve(service(state.date, at, state.meal).specials[0]);
      parts.push(t("shareSpecial", name(at), zhName(rec) || rec.name));
    } else {
      // Over the whole menu, not the sharer's diet: the reader brings their own.
      const { spread, serving } = tally(() => true);
      const unique = [...spread.values()].filter((n) => n === 1).length;
      if (serving.length > 1 && unique) parts.push(t("shareOnly", unique));
    }
    return parts.filter(Boolean).join(" · ");
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Older in-app browsers have no async clipboard, or refuse it.
      const area = el("textarea", { value: text, readOnly: true });
      area.style.cssText = "position: fixed; top: 0; opacity: 0;";
      document.body.append(area);
      area.select();
      let done = false;
      try {
        done = document.execCommand("copy");
      } catch {
        /* nothing left to try */
      }
      area.remove();
      return done;
    }
  }

  const toast = document.getElementById("toast");
  let toastTimer = 0;

  /** A line at the foot of the screen that goes away by itself. A link that
   *  could not be copied stays long enough to be copied by hand. */
  function say(text, linger = 2600) {
    toast.textContent = text;
    toast.classList.add("toast-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("toast-on"), linger);
  }

  document.getElementById("share").addEventListener("click", async () => {
    const url = new URL(PAGE.root + linkFor(state) + SHARE_UTM, location.href).href;
    const text = shareLine();
    const stats = { meal: state.meal, hall_count: state.halls.length };
    if (navigator.share && !/MicroMessenger/i.test(navigator.userAgent)) {
      try {
        await navigator.share({ title: t("docTitle"), text, url });
        trackEvent("share", { method: "sheet", ...stats });
        return;
      } catch (e) {
        if (e.name === "AbortError") return; // the sheet was dismissed
      }
    }
    const copied = await copy(`${text}\n${url}`);
    trackEvent("share", { method: copied ? "copy" : "failed", ...stats });
    if (copied) say(t("copied"));
    else say(url, 12000);
  });

  // Every way into the feedback form (see reportLink): the address is written
  // on the way out, because render() can still move the meal after a link is
  // drawn and a dish's hall is only known from the column it sits in. `method`
  // says which way in -- GA already reports it, for the share button.
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-feedback]");
    if (!a) return;
    const dish = a.dataset.dish &&
      { name: a.dataset.dish, hall: a.dataset.hall || a.closest("[data-hall]")?.dataset.hall };
    a.href = feedbackUrl(dish);
    trackEvent("open_feedback", { method: a.dataset.feedback, app_lang: state.lang, meal: state.meal });
  });

  document.getElementById("lang").addEventListener("click", () => {
    const prevLang = state.lang;
    state.lang = state.lang === "zh" ? "en" : "zh";
    setUserProperty("app_lang", state.lang);
    trackEvent("toggle_language", {
      from_lang: prevLang,
      to_lang: state.lang,
    });
    render();
  });

  document.getElementById("theme").addEventListener("click", () => {
    state.theme = { auto: "light", light: "dark", dark: "auto" }[state.theme];
    render();
  });

  // Left/right arrows step through the week, and do nothing else. Left to the
  // browser they would also scroll whatever was last clicked, which with more
  // than three halls up is the board, and its scroll-snap turns the nudge into
  // a whole column: one press moved the day and the halls at once. So the key
  // is taken even on the first and last day, where there is no day to move to.
  // A modifier is left alone -- Cmd/Alt+arrow is the browser's back and forward.
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, textarea, select")) return;
    if (e.key === "Escape") {
      if (tour) {
        endTour();
        return;
      }
      if (lateNightTip) {
        endLateNightTip("dismissed");
        return;
      }
    }
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    const i = DATA.window.indexOf(state.date);
    const next = i + (e.key === "ArrowLeft" ? -1 : 1);
    if (next < 0 || next >= DATA.window.length) return;
    state.date = DATA.window[next];
    render();
  });

  // iOS Safari draws :active -- the pressed look every button has, and on a
  // phone the only sign a tap landed -- only under a touchstart listener. An
  // empty passive one turns it on and costs the scroll nothing.
  document.addEventListener("touchstart", () => {}, { passive: true });

  render();
  watchPageTiming();
  // A beat after the page appears, so the ring reads as something happening.
  setTimeout(startTour, 450);
})();
