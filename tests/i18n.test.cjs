// Run with: node --test tests/i18n.test.cjs
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const frontend = path.join(__dirname, "../frontend");
const source = fs.readFileSync(path.join(frontend, "i18n.js"), "utf8");
const html = fs.readFileSync(path.join(frontend, "index.html"), "utf8");

function boot(browserLanguage, savedLanguage) {
  const storage = new Map(savedLanguage ? [["tft_lang", savedLanguage]] : []);
  let reloads = 0;
  const elements = [...html.matchAll(/<[^!/>][^>]*>/g)].map(([tag]) => {
    const attrs = Object.fromEntries([...tag.matchAll(/([\w-]+)="([^"]*)"/g)].map(([, k, v]) => [k, v]));
    return { attrs, getAttribute: (key) => attrs[key] ?? null };
  });
  const document = {
    documentElement: {},
    querySelectorAll: (query) => elements.filter(el => query.slice(1, -1) in el.attrs),
    getElementById: (id) => elements.find(el => el.attrs.id === id),
    addEventListener: (_, callback) => callback(),
  };
  const context = {
    document, navigator: { language: browserLanguage },
    localStorage: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) },
    location: { reload: () => reloads++ },
  };
  context.window = context;
  vm.runInNewContext(source, context);
  return { context, storage, document, elements, reloads: () => reloads };
}

test("browser language detection, saved preference and unsupported fallback", () => {
  for (const [browser, saved, expected] of [
    ["vi-VN", null, "vi"], ["zh-TW", null, "zh"], ["en-US", null, "en"],
    ["fr-FR", null, "en"], ["vi-VN", "zh", "zh"], ["en-US", "vi", "vi"],
    ["vi-VN", "invalid", "vi"], [undefined, null, "en"],
  ]) {
    assert.equal(boot(browser, saved).context.LANG, expected);
  }
});

test("every static translated label, title and placeholder has Vietnamese text", () => {
  const { elements } = boot("vi-VN");
  let count = 0;
  for (const el of elements) {
    for (const suffix of ["", "-title", "-ph"]) {
      if (!("data-en" + suffix in el.attrs)) continue;
      assert.ok(el.attrs["data-vi" + suffix], el.attrs["data-en" + suffix]);
      count++;
    }
  }
  assert.ok(count > 50);
});

test("static UI and HTML language reflect each supported locale", () => {
  for (const [lang, htmlLang] of [["zh", "zh-CN"], ["en", "en"], ["vi", "vi"]]) {
    const { context, document, elements } = boot("en-US", lang);
    assert.equal(document.documentElement.lang, htmlLang);
    assert.equal(document.getElementById("lang-select").value, lang);
    assert.equal(context.T("中文", "English", "Tiếng Việt"), { zh: "中文", en: "English", vi: "Tiếng Việt" }[lang]);
    for (const el of elements) {
      for (const [suffix, property] of [["", "textContent"], ["-title", "title"], ["-ph", "placeholder"]]) {
        if ("data-en" + suffix in el.attrs) assert.equal(el[property], el.attrs["data-" + lang + suffix]);
      }
    }
  }
});

test("selector saves Vietnamese across reloads without changing board, session or API preferences", () => {
  const app = boot("en-US");
  for (const key of ["tft_state", "tft_session", "tft_api_prefs"]) app.storage.set(key, "existing");
  const select = app.document.getElementById("lang-select");
  select.value = "vi";
  select.onchange();
  assert.equal(app.storage.get("tft_lang"), "vi");
  assert.equal(app.reloads(), 1);
  assert.equal(boot("en-US", app.storage.get("tft_lang")).context.LANG, "vi");
  for (const key of ["tft_state", "tft_session", "tft_api_prefs"]) assert.equal(app.storage.get(key), "existing");
});

test("invalid or unchanged selections do not reload, missing translations fall back", () => {
  const app = boot("vi-VN");
  app.context.setLang("unsupported");
  app.context.setLang("vi");
  assert.equal(app.reloads(), 0);
  assert.equal(app.context.T("中文", "English"), "English");
  assert.equal(app.context.T("中文"), "中文");
});
