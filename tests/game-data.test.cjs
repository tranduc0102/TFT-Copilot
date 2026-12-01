const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const root = path.join(__dirname, "..");
const vi = JSON.parse(fs.readFileSync(path.join(root, "data/packs/set18/localization.vi.json"), "utf8"));

function boot(language = "vi") {
  const ctx = vm.createContext({ LANG: language, localStorage: { getItem: () => null } });
  ctx.window = ctx;
  vm.runInContext(fs.readFileSync(path.join(root, "frontend/game-data.js"), "utf8"), ctx);
  ctx.setGameLocalization({ vi });
  return ctx;
}

test("every bundled champion, trait, augment and item has a Vietnamese display label", () => {
  for (const kind of ["champions", "traits", "augments", "items"]) {
    const data = JSON.parse(fs.readFileSync(path.join(root, `data/packs/set18/${kind}.json`), "utf8"));
    const records = Array.isArray(data) ? data : Object.values(data).flat();
    for (const entry of records) {
      assert.ok(vi.names[entry.name], entry.apiName);
      assert.doesNotMatch(vi.names[entry.name], /\p{Script=Han}/u);
    }
  }
});

test("longer names, forms and suffixes translate without partial matches", () => {
  const ctx = boot();
  assert.equal(ctx.gameName("DD街区"), "Khu Giao Dịch");
  assert.equal(ctx.gameText("DD街区+ / DD街区 / 卡尔玛"), "Khu Giao Dịch+ / Khu Giao Dịch / Karma");
  ctx.setGameLocalization({ vi: { names: { "[A]": "Một" } } });
  assert.equal(ctx.gameText("[A] A"), "Một A");
});

test("Chinese and English continue using the canonical data", () => {
  for (const lang of ["zh", "en"]) {
    const ctx = boot(lang);
    assert.equal(ctx.gameName("卡尔玛"), "卡尔玛");
    assert.equal(ctx.gameDescription({ apiName: "DA_TradeSector", desc: "original" }), "original");
  }
});

test("Vietnamese search accepts accents and unaccented text without changing state identifiers", () => {
  const ctx = boot();
  const app = fs.readFileSync(path.join(root, "frontend/app.js"), "utf8").replace(/setupRecognize\(\);\s*init\(\);\s*$/, "");
  vm.runInContext(app, ctx);
  vm.runInContext("DATA = { search: {} };", ctx);
  for (const query of ["khu giao dich", "KHU GIAO DỊCH", "DD街区"]) {
    assert.equal(vm.runInContext(`matches(${JSON.stringify(query)}, "DD街区")`, ctx), true);
  }
  assert.equal(ctx.searchText("Đai Khổng Lồ"), "dai khong lo");
});

test("unknown translations do not show mismatched patch descriptions", () => {
  const ctx = boot();
  assert.match(ctx.gameDescription({ apiName: "not-matched", desc: "原始" }), /Chưa có mô tả tiếng Việt/);
  assert.ok(ctx.gameDescription({ apiName: "DA_OneBuffTwoBuff" }).includes("Bùa Đỏ"));
});

test("deterministic trait-check lines use Vietnamese names and labels", () => {
  const ctx = boot();
  assert.equal(ctx.traitLineText("法师: 3 -> 激活2档, 溢出1个 (差1个到4档)"), "Thuật Sư: 3 -> kích hoạt mốc 2, dư 1 (thiếu 1 để đạt mốc 4)");
});
