/* Interactive all-in-one S19 Battle Simulator UI: pick/place/drag/equip & play right on the hex board. */
'use strict';
const $ = id => document.getElementById(id);
const W = 840, H = 620, HEX_R = 42;
let catalog, result = null, playing = null, playSpeed = 1;
let viewMode = 'edit'; // 'edit' | 'replay'
let selectedUnit = null; // {side, index}
let armedChampion = null; // champion.name to place on next empty hex click
let hoverHex = null; // [col, row] on canvas (row 0..7)
let dragBoardUnit = null; // {side, index, startX, startY, moved}
let dragPayload = null; // {kind:'champ'|'item', name}
let activeCost = 'all', activeCat = 'craftable';
let augTargetSide = 'own', activeAugKind = 'combat', activeAugTier = 'all';

const portraits = new Map();
const itemPictures = new Map();
let championData = new Map(), itemData = new Map(), traitData = new Map(), augmentData = new Map();
const boards = {own: [], enemy: []};
const augments = {own: [], enemy: []};
const expandedTraits = {own: new Set(), enemy: new Set()};

const norm = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const status = text => { $('status').textContent = text; };
const hexCenter = (c, r) => [76 + (c + (r % 2) * 0.5) * 98, 48 + r * 74];
const hexDistance = (a, b) => {
  const q = p => p[0] - (p[1] - (p[1] & 1)) / 2;
  const dq = q(a) - q(b), dr = a[1] - b[1];
  return Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq + dr));
};

// Board coordinates [row 0..3, col 0..6] <-> Canvas coordinates [col 0..6, row 0..7]
function toCanvasPos(side, pos) {
  const [row, col] = pos;
  return side === 'enemy' ? [6 - col, 3 - row] : [col, 4 + row];
}
function fromCanvasPos(col, row) {
  if (row < 4) return {side: 'enemy', pos: [3 - row, 6 - col]};
  return {side: 'own', pos: [row - 4, col]};
}
function pickHex(clientX, clientY) {
  const canvas = $('board');
  const rect = canvas.getBoundingClientRect();
  const x = (clientX - rect.left) * (W / rect.width);
  const y = (clientY - rect.top) * (H / rect.height);
  let best = null, bestD = HEX_R * 1.05;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 7; c++) {
      const [cx, cy] = hexCenter(c, r);
      const d = Math.hypot(x - cx, y - cy);
      if (d < bestD) { bestD = d; best = [c, r]; }
    }
  }
  return best;
}
function findUnitAtCanvas(col, row) {
  const {side, pos} = fromCanvasPos(col, row);
  const idx = boards[side].findIndex(u => u.pos[0] === pos[0] && u.pos[1] === pos[1]);
  return idx >= 0 ? {side, index: idx, unit: boards[side][idx]} : null;
}

function picture(cache, api, url) {
  if (!cache.has(api) && url) {
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => draw();
    cache.set(api, img);
    img.src = url;
  }
  return cache.get(api);
}

function stop() {
  if (playing !== null) clearInterval(playing);
  playing = null;
  $('play').textContent = '▶ Phát';
}
function setEditMode(clearRes = false) {
  stop();
  viewMode = 'edit';
  $('stage-mode-badge').textContent = 'Chế độ xếp bàn • Kéo thả tướng/đồ trực tiếp';
  $('stage-mode-badge').className = 'mode-pill edit';
  $('playback-bar').hidden = true;
  $('live-cards-section').hidden = true;
  $('edit-mode').hidden = true;
  if (clearRes) {
    result = null;
    $('report').hidden = true;
  }
  draw();
}
function setReplayMode() {
  viewMode = 'replay';
  $('stage-mode-badge').textContent = 'Đang phát trận đấu ngay trên bàn';
  $('stage-mode-badge').className = 'mode-pill replay';
  $('playback-bar').hidden = false;
  $('live-cards-section').hidden = false;
  $('edit-mode').hidden = false;
  draw();
}
function onBoardChanged(msg) {
  setEditMode(true);
  renderTraits('own');
  renderTraits('enemy');
  renderAugSlots('own');
  renderAugSlots('enemy');
  renderAugPicker();
  renderInspector();
  draw();
  if (msg) status(msg);
}

function formatMana(cur, max, api) {
  if (!max) return 'Nội tại (0/0)';
  if (api === 'DA_Gnar19' && max === 3) return `${Math.round(cur)}/${Math.round(max)} đòn`;
  if (api === 'DA_Jhin19' && max === 4) return `${Math.round(cur)}/${Math.round(max)} phát`;
  if (api === 'DA_Smeech19' && max === 4) return `${Math.round(cur)}/${Math.round(max)}s`;
  return `${Math.round(cur)}/${Math.round(max)}`;
}
function previewStats(unit) {
  const champ = catalog.champions.find(c => c.name === unit.unit);
  if (!champ || !champ.stats) return null;
  const hpMult = catalog.assumptions?.hp_per_star || 1.8;
  const baseHp = champ.stats.hp * Math.pow(hpMult, (unit.star || 1) - 1);
  let flatHp = 0, hpPct = 0, bonusStartMana = 0;
  for (const itemName of unit.items || []) {
    const item = catalog.items.find(i => i.name === itemName);
    if (!item) continue;
    flatHp += item.stats?.scaleHealth || 0;
    hpPct += item.hp_pct || 0;
    bonusStartMana += item.start_mana || 0;
  }
  const afterItems = (baseHp + flatHp) * (1 + hpPct);
  const itemBonusHp = afterItems - baseHp;
  const skillsMode = $('mode').value === 'skills';
  const passiveBonusHp = (skillsMode && champ.passive_hp_pct) ? afterItems * champ.passive_hp_pct : 0;
  const totalHp = afterItems + passiveBonusHp;
  const maxMana = champ.stats.max_mana || 0;
  let startMana = champ.stats.start_mana || 0;
  if (skillsMode && ['DA_Gnar19', 'DA_Jhin19', 'DA_Smeech19'].includes(champ.apiName)) startMana = 0;
  else if (maxMana > 0) startMana = Math.min(maxMana, startMana + bonusStartMana);
  else startMana = 0;
  return {champ, baseHp, itemBonusHp, passiveBonusHp, bonusHp: itemBonusHp + passiveBonusHp, totalHp, startMana, maxMana};
}

// ==================== TRAITS (REDESIGNED READABLE VIEW) ====================
function computeBoardTraits(side) {
  const counts = new Map();
  const members = new Map();
  const unitRows = boards[side].map(unit => {
    const champ = catalog.champions.find(c => c.name === unit.unit);
    const set = new Set(champ?.traits || []);
    for (const itemName of unit.items || []) {
      const it = catalog.items.find(i => i.name === itemName);
      if (it?.emblem_trait) set.add(it.emblem_trait);
    }
    return {unit, champ, set};
  });
  // Sona Producer adopts highest-count band trait
  const BANDS = new Set(['DA_Heartsteel19','DA_KDA19','DA_Pentakill19','DA_TrueDamage19','DA_OceanSong19','DA_IonicSpark19','DA_Virtuosos19','DA_GlitterBomb19','DA_DemonVision19','DA_Heavenscale19','DA_Illbeats19','DA_Jazz19','DA_EDM19','DA_RnB19']);
  for (const r of unitRows) {
    if (r.champ?.apiName === 'DA_Sona19') {
      const bc = new Map();
      for (const o of unitRows) {
        if (o === r) continue;
        for (const t of o.set) if (BANDS.has(t)) bc.set(t, (bc.get(t) || 0) + (t === 'DA_KDA19' ? (o.unit.star || 1) : 1));
      }
      if (bc.size) {
        const best = [...bc.entries()].sort((a, b) => b[1] - a[1])[0][0];
        r.set.add(best);
      }
    }
  }
  for (const r of unitRows) {
    for (const api of r.set) {
      counts.set(api, (counts.get(api) || 0) + (api === 'DA_KDA19' ? (r.unit.star || 1) : 1));
      if (!members.has(api)) members.set(api, []);
      members.get(api).push(`${r.champ?.display || r.unit.unit} ${'★'.repeat(r.unit.star || 1)}`);
    }
  }
  const rows = [];
  for (const [api, count] of counts.entries()) {
    const meta = traitData.get(api);
    if (!meta) continue;
    let active = 0;
    for (const t of meta.thresholds) if (count >= t) active = t;
    rows.push({...meta, count, active, members: members.get(api) || []});
  }
  rows.sort((a, b) => (b.active > 0) - (a.active > 0) || (a.unique - b.unique) || (b.active - a.active) || (b.count - a.count) || a.display.localeCompare(b.display));
  return rows;
}
function traitTierClass(r) {
  if (!r.active) return '';
  if (r.unique) return 'tier-unique';
  const idx = r.thresholds.indexOf(r.active);
  const total = r.thresholds.length;
  if (total === 1) return 'tier-gold';
  if (idx === 0) return 'tier-bronze';
  if (idx === total - 1 && total >= 4) return 'tier-prismatic';
  if (idx >= total - 1) return 'tier-gold';
  if (idx === 1) return 'tier-silver';
  return 'tier-gold';
}
function traitEffectText(r) {
  const te = r.tier_effects || {};
  if (r.active > 0) {
    if (te[String(r.active)]) return te[String(r.active)];
    const keys = Object.keys(te).map(Number).filter(n => n <= r.active).sort((a, b) => b - a);
    if (keys.length) return te[String(keys[0])];
  }
  const nxt = r.thresholds?.[0];
  return (nxt && te[String(nxt)]) ? `Mốc ${nxt}: ${te[String(nxt)]}` : (r.desc || '');
}
function buildTraitDetail(r) {
  const det = document.createElement('div'); det.className = 'trait-detail';
  const te = r.tier_effects || {};
  const suf = r.count_mode === 'stars' ? '★' : '';
  for (const bp of r.thresholds) {
    if (!te[String(bp)]) continue;
    const line = document.createElement('div');
    line.className = 'trait-detail-tier' + (r.active === bp ? ' cur' : '');
    line.textContent = `(${bp}${suf}) ${te[String(bp)]}`;
    det.append(line);
  }
  if (r.members?.length) {
    const m = document.createElement('div'); m.className = 'trait-members';
    m.textContent = 'Tướng: ' + r.members.join(', ');
    det.append(m);
  }
  return det;
}
function renderTraits(side) {
  const box = $(side + '-traits');
  const badge = $(side + '-traits-count');
  if (!box) return;
  box.replaceChildren();
  const rows = computeBoardTraits(side);
  const activeMode = $('mode').value === 'skills';
  const activeRows = activeMode ? rows.filter(r => r.active > 0) : [];
  const inactiveRows = activeMode ? rows.filter(r => r.active === 0) : rows;
  if (badge) badge.textContent = activeMode ? `${activeRows.length} kích hoạt` : 'Đã tắt (đánh thường)';
  if (!rows.length) {
    const empty = document.createElement('span');
    empty.className = 'dim'; empty.textContent = 'Chưa có tướng trên bàn';
    box.append(empty);
    return;
  }
  for (const r of activeRows) {
    const suf = r.count_mode === 'stars' ? '★' : '';
    const card = document.createElement('div');
    card.className = `trait-card active ${traitTierClass(r)}`;
    card.title = 'Nhấp để xem chi tiết tất cả mốc & tướng đóng góp';
    const top = document.createElement('div'); top.className = 'trait-card-top';
    const num = document.createElement('span'); num.className = 'trait-badge-num';
    num.textContent = `${r.count}${suf}`;
    const title = document.createElement('div'); title.className = 'trait-card-title';
    const nameRow = document.createElement('div'); nameRow.className = 'trait-name-row';
    const nm = document.createElement('span'); nm.className = 'trait-name'; nm.textContent = r.display;
    const steps = document.createElement('span'); steps.className = 'trait-steps';
    r.thresholds.forEach((bp, idx) => {
      if (idx > 0) { const sep = document.createElement('span'); sep.textContent = '/'; steps.append(sep); }
      const st = document.createElement('span');
      st.className = 'trait-step' + (bp === r.active ? ' current' : (bp < r.active ? ' reached' : ''));
      st.textContent = `${bp}${suf}`;
      steps.append(st);
    });
    nameRow.append(nm, steps);
    title.append(nameRow);
    top.append(num, title);
    card.append(top);

    const effText = traitEffectText(r);
    if (effText) {
      const eff = document.createElement('div'); eff.className = 'trait-effect';
      eff.textContent = effText;
      card.append(eff);
    }
    if (expandedTraits[side].has(r.apiName)) {
      card.append(buildTraitDetail(r));
    }
    card.onclick = () => {
      if (expandedTraits[side].has(r.apiName)) expandedTraits[side].delete(r.apiName);
      else expandedTraits[side].add(r.apiName);
      renderTraits(side);
    };
    box.append(card);
  }
  if (inactiveRows.length) {
    const wrap = document.createElement('div'); wrap.className = 'trait-inactive-wrap';
    const lbl = document.createElement('div'); lbl.className = 'trait-inactive-label';
    lbl.textContent = activeMode ? `Chưa kích hoạt (${inactiveRows.length})` : `Tộc/hệ trên bàn (${inactiveRows.length})`;
    const grid = document.createElement('div'); grid.className = 'trait-inactive-grid';
    for (const r of inactiveRows) {
      const suf = r.count_mode === 'stars' ? '★' : '';
      const nxt = r.thresholds.find(t => t > r.count) || r.thresholds[0];
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'trait-chip';
      chip.title = traitEffectText(r);
      chip.innerHTML = '';
      const nSpan = document.createElement('span'); nSpan.textContent = r.display;
      const cStrong = document.createElement('strong'); cStrong.textContent = `${r.count}${suf}/${nxt}${suf}`;
      chip.append(nSpan, cStrong);
      chip.onclick = () => {
        if (expandedTraits[side].has(r.apiName)) expandedTraits[side].delete(r.apiName);
        else expandedTraits[side].add(r.apiName);
        renderTraits(side);
      };
      grid.append(chip);
      if (expandedTraits[side].has(r.apiName)) {
        const preview = document.createElement('div');
        preview.className = 'trait-card';
        preview.style.width = '100%';
        preview.append(buildTraitDetail(r));
        grid.append(preview);
      }
    }
    wrap.append(lbl, grid);
    box.append(wrap);
  }
}

// ==================== AUGMENTS (357 LÕI CÔNG NGHỆ) ====================
function renderAugSlots(side) {
  const box = $(side + '-aug-slots');
  if (!box) return;
  box.replaceChildren();
  const list = augments[side];
  for (let i = 0; i < 3; i++) {
    const api = list[i];
    const aug = api ? augmentData.get(api) : null;
    const slot = document.createElement('div');
    slot.className = 'aug-slot' + (aug ? ` filled tier-${aug.tier}` : '');
    if (aug) {
      const gem = document.createElement('span'); gem.className = 'aug-gem';
      const nm = document.createElement('span'); nm.className = 'aug-slot-name'; nm.textContent = aug.display;
      const x = document.createElement('span'); x.className = 'aug-slot-x'; x.textContent = '×';
      slot.title = `${aug.display} (${aug.tier === 'silver' ? 'Bạc' : aug.tier === 'prismatic' ? 'Kim Cương' : 'Vàng'})\n${aug.summary_vi}\n${aug.desc || ''}\n(Nhấp để tháo)`;
      slot.onclick = () => {
        augments[side].splice(i, 1);
        onBoardChanged(`Đã tháo lõi ${aug.display}.`);
      };
      slot.append(gem, nm, x);
    } else {
      const plus = document.createElement('span'); plus.textContent = `+ Lõi ${i + 1}`;
      slot.title = `Chọn lõi công nghệ cho ${side === 'enemy' ? 'Đối thủ' : 'Tôi'}`;
      slot.onclick = () => {
        augTargetSide = side;
        switchPickerTab('augments');
        renderAugPicker();
      };
      slot.append(plus);
    }
    box.append(slot);
  }
  const ownBtn = $('aug-side-own'), enBtn = $('aug-side-enemy');
  if (ownBtn) {
    ownBtn.textContent = `Gắn cho Tôi (${augments.own.length}/3)`;
    ownBtn.classList.toggle('active', augTargetSide === 'own');
  }
  if (enBtn) {
    enBtn.textContent = `Gắn cho Đối thủ (${augments.enemy.length}/3)`;
    enBtn.classList.toggle('active', augTargetSide === 'enemy');
  }
}
function toggleAugment(side, api) {
  const aug = augmentData.get(api);
  if (!aug) return;
  const idx = augments[side].indexOf(api);
  if (idx >= 0) {
    augments[side].splice(idx, 1);
    onBoardChanged(`Đã tháo lõi ${aug.display}.`);
    return;
  }
  if (augments[side].length >= 3) {
    status(`${side === 'enemy' ? 'Đối thủ' : 'Đội của tôi'} đã đủ 3 lõi. Nhấp vào 1 lõi đang gắn để tháo bớt.`);
    return;
  }
  augments[side].push(api);
  onBoardChanged(`Đã gắn lõi ${aug.display} cho ${side === 'enemy' ? 'Đối thủ' : 'Tôi'}.`);
}
function renderAugPicker() {
  const box = $('aug-list');
  if (!box || !catalog?.augments) return;
  box.replaceChildren();
  const q = norm($('aug-search').value.trim());
  const kindLabel = {combat: 'Giao tranh', emblem_grant: 'Cấp Ấn', economy: 'Kinh tế'};
  const tierOrder = {prismatic: 0, gold: 1, silver: 2};
  const list = catalog.augments
    .filter(a => {
      if (activeAugTier !== 'all' && a.tier !== activeAugTier) return false;
      if (!q && activeAugKind !== 'all' && a.kind !== activeAugKind) return false;
      if (q && !(norm(a.display).includes(q) || norm(a.summary_vi).includes(q) || norm(a.desc).includes(q))) return false;
      return true;
    })
    .sort((a, b) => (a.kind === 'combat' ? 0 : 1) - (b.kind === 'combat' ? 0 : 1) || (tierOrder[a.tier] - tierOrder[b.tier]) || a.display.localeCompare(b.display));
  if (!list.length) {
    const empty = document.createElement('p'); empty.className = 'dim'; empty.textContent = 'Không tìm thấy lõi phù hợp.';
    box.append(empty);
    return;
  }
  const activeSet = new Set(augments[augTargetSide]);
  for (const a of list) {
    const row = document.createElement('div');
    const isSel = activeSet.has(a.apiName);
    row.className = `aug-row tier-${a.tier}` + (isSel ? ' selected' : '');
    row.title = a.desc || a.summary_vi;
    const top = document.createElement('div'); top.className = 'aug-row-top';
    const gem = document.createElement('span'); gem.className = 'aug-gem';
    const nm = document.createElement('span'); nm.className = 'aug-row-name';
    nm.textContent = (isSel ? '✓ ' : '') + a.display;
    const tag = document.createElement('span'); tag.className = `aug-kind-tag ${a.kind}`;
    tag.textContent = kindLabel[a.kind] || a.kind;
    top.append(gem, nm, tag);
    const sum = document.createElement('div'); sum.className = 'aug-row-sum';
    sum.textContent = a.summary_vi || a.desc;
    row.append(top, sum);
    row.onclick = () => toggleAugment(augTargetSide, a.apiName);
    box.append(row);
  }
}

// ==================== INSPECTOR & PICKERS ====================
function renderInspector() {
  const box = $('unit-inspector');
  box.replaceChildren();
  if (!selectedUnit || !boards[selectedUnit.side]?.[selectedUnit.index]) {
    const p = document.createElement('p');
    p.className = 'dim';
    p.textContent = armedChampion
      ? `Đang chọn đặt: ${catalog.champions.find(c => c.name === armedChampion)?.display}. Nhấp vào bất kỳ ô trống nào trên bàn để đặt (nửa trên: đối thủ, nửa dưới: đội tôi).`
      : 'Chọn tướng bên dưới rồi nhấp/kéo vào ô lục giác để đặt, hoặc bấm vào tướng đang trên bàn để đổi sao & gắn trang bị.';
    box.append(p);
    return;
  }
  const {side, index} = selectedUnit;
  const unit = boards[side][index];
  const st = previewStats(unit);
  if (!st) return;

  const head = document.createElement('div'); head.className = 'insp-head';
  const img = document.createElement('img'); img.className = 'insp-portrait';
  img.src = st.champ.icon; img.alt = st.champ.display;
  const title = document.createElement('div'); title.className = 'insp-title';
  const nameEl = document.createElement('strong'); nameEl.textContent = `${st.champ.display} (${st.champ.cost}v)`;
  const sideEl = document.createElement('span');
  sideEl.className = 'insp-side' + (side === 'enemy' ? ' enemy' : '');
  sideEl.textContent = `${side === 'enemy' ? 'Đội đối thủ' : 'Đội của tôi'} · Hàng ${unit.pos[0]}, Cột ${unit.pos[1]}`;
  title.append(nameEl, sideEl);
  const del = document.createElement('button'); del.type = 'button'; del.className = 'danger-btn'; del.textContent = '× Bỏ';
  del.onclick = () => { boards[side].splice(index, 1); selectedUnit = null; onBoardChanged(`Đã bỏ ${st.champ.display} khỏi bàn.`); };
  head.append(img, title, del);
  box.append(head);

  // Star selector
  const starRow = document.createElement('div'); starRow.className = 'star-row';
  for (const s of [1, 2, 3]) {
    const btn = document.createElement('button'); btn.type = 'button';
    btn.className = 'star-btn' + (unit.star === s ? ' active' : '');
    btn.textContent = '★'.repeat(s);
    btn.onclick = () => { unit.star = s; onBoardChanged(`${st.champ.display} → ${s}★`); };
    starRow.append(btn);
  }
  box.append(starRow);

  // 3 visual item slots
  const slots = document.createElement('div'); slots.className = 'insp-slots';
  for (let i = 0; i < 3; i++) {
    const itemName = unit.items[i];
    const itemObj = itemName ? catalog.items.find(it => it.name === itemName) : null;
    const slot = document.createElement('div');
    slot.className = 'insp-slot' + (itemObj ? ' filled' : '');
    if (itemObj) {
      const iImg = document.createElement('img'); iImg.src = itemObj.icon; iImg.alt = itemObj.display;
      const iTxt = document.createElement('span'); iTxt.textContent = itemObj.display;
      slot.title = `${itemObj.display} (nhấp để tháo)\n${itemObj.desc || ''}`;
      slot.onclick = () => { unit.items.splice(i, 1); onBoardChanged(`Đã tháo ${itemObj.display}.`); };
      slot.append(iImg, iTxt);
    } else {
      const empty = document.createElement('span'); empty.className = 'dim'; empty.textContent = `+ Đồ ${i + 1}`;
      slot.title = 'Chọn tab Trang bị bên dưới rồi bấm hoặc kéo đồ vào đây';
      slot.onclick = () => switchPickerTab('items');
      slot.append(empty);
    }
    slots.append(slot);
  }
  box.append(slots);

  // Live stats pills
  const statRow = document.createElement('div'); statRow.className = 'insp-stats';
  const mk = (txt, cls) => { const s = document.createElement('span'); s.className = 'pill ' + cls; s.textContent = txt; return s; };
  statRow.append(mk(`Máu: ${Math.round(st.totalHp)} (gốc ${Math.round(st.baseHp)})`, 'hp'));
  if (st.bonusHp > 0.5) statRow.append(mk(`+${Math.round(st.bonusHp)} máu cộng`, 'bonus'));
  statRow.append(mk(`Mana: ${formatMana(st.startMana, st.maxMana, st.champ.apiName)}`, 'mana'));
  box.append(statRow);

  // Skill/passive description
  if (st.champ.ability_desc) {
    const desc = document.createElement('div'); desc.className = 'insp-desc';
    desc.textContent = st.champ.ability_desc;
    box.append(desc);
  }
}

function switchPickerTab(tab) {
  $('tab-champs').classList.toggle('active', tab === 'champs');
  $('tab-items').classList.toggle('active', tab === 'items');
  $('tab-augments').classList.toggle('active', tab === 'augments');
  $('pane-champs').hidden = tab !== 'champs';
  $('pane-items').hidden = tab !== 'items';
  $('pane-augments').hidden = tab !== 'augments';
}

function renderChampPicker() {
  const grid = $('champ-grid'); grid.replaceChildren();
  const q = norm($('champ-search').value.trim());
  const list = catalog.champions
    .filter(c => (activeCost === 'all' || String(c.cost) === activeCost) && (!q || norm(c.display).includes(q) || norm(c.name).includes(q)))
    .sort((a, b) => a.cost - b.cost || a.display.localeCompare(b.display));
  for (const c of list) {
    const tile = document.createElement('div');
    tile.className = `pick-tile cost-${c.cost}` + (armedChampion === c.name ? ' armed' : '');
    tile.draggable = true;
    tile.title = `${c.display} (${c.cost} vàng) · Mana ${c.stats.start_mana}/${c.stats.max_mana}\n${c.ability_desc || ''}`;
    const img = document.createElement('img'); img.loading = 'lazy'; img.src = c.icon; img.alt = c.display;
    const lbl = document.createElement('span'); lbl.textContent = c.display;
    tile.append(img, lbl);
    tile.onclick = () => {
      armedChampion = (armedChampion === c.name) ? null : c.name;
      if (armedChampion) selectedUnit = null;
      renderChampPicker(); renderInspector();
      if (armedChampion) status(`Đã chọn ${c.display}. Nhấp vào ô lục giác bất kỳ trên bàn để đặt (hoặc kéo thả).`);
    };
    tile.ondragstart = e => {
      dragPayload = {kind: 'champ', name: c.name};
      e.dataTransfer.setData('text/plain', 'champ:' + c.name);
      e.dataTransfer.effectAllowed = 'copy';
    };
    tile.ondragend = () => { dragPayload = null; hoverHex = null; draw(); };
    grid.append(tile);
  }
}

function renderItemPicker() {
  const grid = $('item-grid'); grid.replaceChildren();
  const q = norm($('item-search').value.trim());
  const list = catalog.items
    .filter(it => (q ? (norm(it.display).includes(q) || norm(it.desc).includes(q)) : it.category === activeCat))
    .sort((a, b) => a.display.localeCompare(b.display));
  for (const it of list) {
    const tile = document.createElement('div');
    tile.className = 'pick-tile';
    tile.draggable = true;
    tile.title = `${it.display}\n${it.desc || ''}`;
    const img = document.createElement('img'); img.loading = 'lazy'; img.src = it.icon; img.alt = it.display;
    const lbl = document.createElement('span'); lbl.textContent = it.display;
    tile.append(img, lbl);
    tile.onclick = () => {
      if (!selectedUnit || !boards[selectedUnit.side]?.[selectedUnit.index]) {
        status('Hãy bấm chọn 1 tướng đang đứng trên bàn trước, hoặc kéo thẳng trang bị thả lên tướng trên bàn.');
        return;
      }
      equipItemOn(selectedUnit.side, selectedUnit.index, it.name);
    };
    tile.ondragstart = e => {
      dragPayload = {kind: 'item', name: it.name};
      e.dataTransfer.setData('text/plain', 'item:' + it.name);
      e.dataTransfer.effectAllowed = 'copy';
    };
    tile.ondragend = () => { dragPayload = null; hoverHex = null; draw(); };
    grid.append(tile);
  }
}

function placeChampionAt(champName, col, row) {
  const {side, pos} = fromCanvasPos(col, row);
  const champ = catalog.champions.find(c => c.name === champName);
  if (!champ) return;
  // Prevent duplicate champion on same side -> move existing if already on that side
  const existingIdx = boards[side].findIndex(u => u.unit === champName);
  const occupantIdx = boards[side].findIndex(u => u.pos[0] === pos[0] && u.pos[1] === pos[1]);
  if (existingIdx >= 0) {
    if (occupantIdx >= 0 && occupantIdx !== existingIdx) {
      const oldPos = boards[side][existingIdx].pos;
      boards[side][existingIdx].pos = pos;
      boards[side][occupantIdx].pos = oldPos;
    } else {
      boards[side][existingIdx].pos = pos;
    }
    selectedUnit = {side, index: existingIdx};
    onBoardChanged(`Đã di chuyển ${champ.display} sang [${pos[0]}, ${pos[1]}].`);
    return;
  }
  if (occupantIdx >= 0) {
    boards[side][occupantIdx] = {unit: champName, star: 2, pos, items: []};
    selectedUnit = {side, index: occupantIdx};
  } else {
    boards[side].push({unit: champName, star: 2, pos, items: []});
    selectedUnit = {side, index: boards[side].length - 1};
  }
  onBoardChanged(`Đã đặt ${champ.display} 2★ vào bàn ${side === 'enemy' ? 'đối thủ' : 'của tôi'}.`);
}

function equipItemOn(side, index, itemName) {
  const unit = boards[side][index];
  const item = catalog.items.find(i => i.name === itemName);
  const champ = catalog.champions.find(c => c.name === unit.unit);
  if (!unit || !item) return;
  if (unit.items.length >= 3) {
    status(`${champ?.display || unit.unit} đã đủ 3 trang bị. Nhấp vào 1 ô đồ bên phải để tháo bớt.`);
    return;
  }
  unit.items.push(itemName);
  selectedUnit = {side, index};
  onBoardChanged(`Đã gắn ${item.display} cho ${champ?.display || unit.unit}.`);
}

// ==================== CANVAS INTERACTION ====================
function setupCanvasEvents() {
  const canvas = $('board');

  canvas.addEventListener('pointerdown', e => {
    if (viewMode !== 'edit' || e.button !== 0) return;
    const hex = pickHex(e.clientX, e.clientY);
    if (!hex) return;
    const found = findUnitAtCanvas(hex[0], hex[1]);
    if (found) {
      dragBoardUnit = {side: found.side, index: found.index, startX: e.clientX, startY: e.clientY, moved: false};
      canvas.setPointerCapture(e.pointerId);
    } else if (armedChampion) {
      placeChampionAt(armedChampion, hex[0], hex[1]);
    } else {
      selectedUnit = null;
      renderInspector();
      draw();
    }
  });

  canvas.addEventListener('pointermove', e => {
    if (viewMode !== 'edit') return;
    const hex = pickHex(e.clientX, e.clientY);
    const changed = (hex?.[0] !== hoverHex?.[0]) || (hex?.[1] !== hoverHex?.[1]);
    hoverHex = hex;
    if (dragBoardUnit && Math.hypot(e.clientX - dragBoardUnit.startX, e.clientY - dragBoardUnit.startY) > 6) {
      dragBoardUnit.moved = true;
    }
    if (changed) draw();
  });

  canvas.addEventListener('pointerup', e => {
    if (!dragBoardUnit) return;
    const drag = dragBoardUnit;
    dragBoardUnit = null;
    try { canvas.releasePointerCapture(e.pointerId); } catch {}
    const hex = pickHex(e.clientX, e.clientY);
    if (drag.moved && hex) {
      const dest = fromCanvasPos(hex[0], hex[1]);
      if (dest.side === drag.side) {
        const unit = boards[drag.side][drag.index];
        const occIdx = boards[dest.side].findIndex(u => u.pos[0] === dest.pos[0] && u.pos[1] === dest.pos[1]);
        if (occIdx >= 0 && occIdx !== drag.index) {
          boards[dest.side][occIdx].pos = unit.pos;
        }
        unit.pos = dest.pos;
        selectedUnit = {side: drag.side, index: drag.index};
        onBoardChanged(`Đã chuyển vị trí sang hàng ${dest.pos[0]}, cột ${dest.pos[1]}.`);
      } else {
        // Move unit to opposite team if no duplicate there
        const unit = boards[drag.side][drag.index];
        if (boards[dest.side].some(u => u.unit === unit.unit)) {
          status('Tướng này đã có trên bàn bên kia.');
          draw();
          return;
        }
        boards[drag.side].splice(drag.index, 1);
        const occIdx = boards[dest.side].findIndex(u => u.pos[0] === dest.pos[0] && u.pos[1] === dest.pos[1]);
        const movedUnit = {...unit, pos: dest.pos};
        if (occIdx >= 0) {
          boards[dest.side][occIdx] = movedUnit;
          selectedUnit = {side: dest.side, index: occIdx};
        } else {
          boards[dest.side].push(movedUnit);
          selectedUnit = {side: dest.side, index: boards[dest.side].length - 1};
        }
        onBoardChanged('Đã chuyển tướng sang bàn đối diện.');
      }
    } else {
      selectedUnit = {side: drag.side, index: drag.index};
      armedChampion = null;
      renderChampPicker();
      renderInspector();
      draw();
    }
  });

  canvas.addEventListener('dblclick', e => {
    if (viewMode !== 'edit') return;
    const hex = pickHex(e.clientX, e.clientY);
    if (!hex) return;
    const found = findUnitAtCanvas(hex[0], hex[1]);
    if (found) {
      found.unit.star = (found.unit.star % 3) + 1;
      selectedUnit = {side: found.side, index: found.index};
      onBoardChanged(`Đã đổi sao → ${found.unit.star}★`);
    }
  });

  canvas.addEventListener('contextmenu', e => {
    if (viewMode !== 'edit') return;
    const hex = pickHex(e.clientX, e.clientY);
    if (!hex) return;
    const found = findUnitAtCanvas(hex[0], hex[1]);
    if (found) {
      e.preventDefault();
      boards[found.side].splice(found.index, 1);
      selectedUnit = null;
      onBoardChanged('Đã bỏ tướng khỏi bàn.');
    }
  });

  // HTML5 Drag & Drop from Champion Picker or Item Picker straight onto hexes
  canvas.addEventListener('dragover', e => {
    if (viewMode !== 'edit') return;
    e.preventDefault();
    const hex = pickHex(e.clientX, e.clientY);
    if ((hex?.[0] !== hoverHex?.[0]) || (hex?.[1] !== hoverHex?.[1])) {
      hoverHex = hex;
      draw();
    }
  });
  canvas.addEventListener('dragleave', () => { hoverHex = null; draw(); });
  canvas.addEventListener('drop', e => {
    if (viewMode !== 'edit') return;
    e.preventDefault();
    const hex = pickHex(e.clientX, e.clientY);
    hoverHex = null;
    if (!hex) return;
    let payload = dragPayload;
    if (!payload) {
      const raw = e.dataTransfer.getData('text/plain') || '';
      const sep = raw.indexOf(':');
      if (sep > 0) payload = {kind: raw.slice(0, sep), name: raw.slice(sep + 1)};
    }
    if (!payload) return;
    if (payload.kind === 'champ') {
      placeChampionAt(payload.name, hex[0], hex[1]);
    } else if (payload.kind === 'item') {
      const found = findUnitAtCanvas(hex[0], hex[1]);
      if (found) equipItemOn(found.side, found.index, payload.name);
      else status('Hãy thả trang bị trực tiếp lên 1 tướng đang đứng trên bàn.');
    }
  });
}

// ==================== SIMULATION & REPORT ====================
function loadSample() {
  const name = api => catalog.champions.find(c => c.apiName === api).name;
  const item = api => catalog.items.find(i => i.apiName === api).name;
  boards.own = [
    {unit: name('DA_Taric19'), star: 2, pos: [0, 3], items: [item('DA_WarmogsArmor'), item('DA_SunfireCape')]},
    {unit: name('DA_Ziggs19'), star: 2, pos: [3, 3], items: [item('DA_SpearOfShojin'), item('DA_JeweledGauntlet')]},
  ];
  boards.enemy = [
    {unit: name('DA_Lillia19'), star: 2, pos: [0, 3], items: [item('DA_WarmogsArmor'), item('DA_IonicSpark')]},
    {unit: name('DA_Neeko19'), star: 2, pos: [3, 3], items: [item('DA_SpearOfShojin'), item('DA_RabadonsDeathcap')]},
  ];
  augments.own = [];
  augments.enemy = [];
  selectedUnit = {side: 'own', index: 0};
  armedChampion = null;
  renderChampPicker();
  onBoardChanged('Đã nạp bàn mẫu S19. Kéo thả tướng/đồ, chọn lõi công nghệ rồi bấm ▶ Giả lập ngay trên bàn.');
}
function clearBoard() {
  boards.own = []; boards.enemy = []; augments.own = []; augments.enemy = []; selectedUnit = null;
  onBoardChanged('Đã xóa trống hai bàn và lõi. Chọn tướng bên phải rồi đặt vào ô lục giác.');
}
function importMain() {
  try {
    if (Number(localStorage.getItem('tft_state_set')) !== 19) throw Error('Bàn trang chính chưa phải mùa 19.');
    const source = JSON.parse(localStorage.getItem('tft_state') || '{}');
    if (!Array.isArray(source.units)) throw Error('Chưa có bàn ở trang chính.');
    const own = source.units.map(u => ({unit: u.unit, star: u.star || 1, pos: u.pos, items: u.items || []}));
    const enemy = Array.isArray(source.opp?.units) ? source.opp.units.map(u => ({unit: u.unit, star: u.star || 1, pos: u.pos, items: u.items || []})) : boards.enemy;
    if ([...own, ...enemy].some(u => !Array.isArray(u.pos) || u.pos.length !== 2 || !catalog.champions.some(c => c.name === u.unit))) {
      throw Error('Hãy chọn đủ vị trí và tướng hợp lệ cho hai bàn ở trang chính trước khi lấy vào.');
    }
    const resolveAugs = arr => {
      if (!Array.isArray(arr)) return [];
      const out = [];
      for (const raw of arr) {
        const hit = catalog.augments.find(a => a.apiName === raw || a.name === raw || a.display === raw);
        if (hit && !out.includes(hit.apiName) && out.length < 3) out.push(hit.apiName);
      }
      return out;
    };
    boards.own = own; boards.enemy = enemy;
    augments.own = resolveAugs(source.augments);
    augments.enemy = resolveAugs(source.opp?.augments);
    selectedUnit = null;
    onBoardChanged('Đã nạp bàn & lõi từ trang chính.');
  } catch (error) { status(error.message); }
}

async function run() {
  if (!boards.own.length || !boards.enemy.length) {
    status('Cần đặt ít nhất 1 tướng cho cả bàn Tôi (nửa dưới) và bàn Đối thủ (nửa trên).');
    return;
  }
  stop(); $('controls').disabled = true; status('Đang giả lập trên CPU…');
  try {
    const response = await fetch('/api/simulation', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        ...boards,
        own_augments: augments.own,
        enemy_augments: augments.enemy,
        mode: $('mode').value,
        trials: Number($('trials').value),
        seed: Number($('seed').value),
      }),
    });
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
    result = data;
    showReport();
    setReplayMode();
    play(); // Auto-play right on the interactive board!
    status('Đang phát diễn biến lượt đầu ngay trên bàn. Bấm ✎ Quay lại chỉnh bàn bất cứ lúc nào để thử đội hình khác.');
  } catch (error) { status(error.message); } finally { $('controls').disabled = false; }
}

function showReport() {
  $('report').hidden = false;
  $('rate').textContent = 'Tôi thắng trong mô hình: ' + (result.model_win_pct === null ? 'Chưa phân định' : result.model_win_pct.toFixed(1) + '%');
  $('outcomes').textContent = `${result.own_wins} thắng · ${result.enemy_wins} thua · ${result.draws} hòa · ${result.unresolved} chưa phân định / ${result.trials} lượt. Chưa phải xác suất thắng trận thật.`;
  $('timing').textContent = `Giao tranh TB: ${result.mean_combat_seconds.toFixed(1)}s · CPU: ${result.compute_seconds.toFixed(2)}s · Seed: ${result.seed} · 0 lượt gọi LLM`;
  $('interval').textContent = result.model_sampling_interval_95 ? `Khoảng lấy mẫu 95%: ${result.model_sampling_interval_95.map(v => v.toFixed(1)).join('–')}%. Chỉ đo nhiễu của mô hình, không đo độ chính xác với game.` : '';
  const rt = $('report-traits');
  rt.replaceChildren();
  for (const [key, label] of [['own', 'Tộc/hệ tôi:'], ['enemy', 'Tộc/hệ địch:']]) {
    const activeList = (result.traits?.[key] || []).filter(t => t.active > 0);
    const wrap = document.createElement('div'); wrap.className = 'report-side-row';
    const strong = document.createElement('strong'); strong.textContent = label; wrap.append(strong);
    if (!activeList.length) {
      const none = document.createElement('span'); none.className = 'dim'; none.textContent = 'Không kích hoạt'; wrap.append(none);
    } else {
      for (const t of activeList) {
        const card = document.createElement('div');
        card.className = 'report-trait-card active' + (t.unique ? ' unique' : '');
        const title = document.createElement('strong');
        title.textContent = `${t.display} (${t.count}${t.count_mode === 'stars' ? '★' : ''}/${t.active})`;
        card.append(title);
        if (t.effect_vi) {
          const eff = document.createElement('span'); eff.textContent = t.effect_vi; card.append(eff);
        }
        wrap.append(card);
      }
    }
    rt.append(wrap);
  }
  const ra = $('report-augments');
  if (ra) {
    ra.replaceChildren();
    const ownAugs = result.augments?.own || [], enAugs = result.augments?.enemy || [];
    if (ownAugs.length || enAugs.length) {
      for (const [list, label] of [[ownAugs, 'Lõi của tôi:'], [enAugs, 'Lõi đối thủ:']]) {
        const wrap = document.createElement('div'); wrap.className = 'report-side-row';
        const strong = document.createElement('strong'); strong.textContent = label; wrap.append(strong);
        if (!list.length) {
          const none = document.createElement('span'); none.className = 'dim'; none.textContent = 'Chưa chọn'; wrap.append(none);
        } else {
          for (const a of list) {
            const card = document.createElement('div'); card.className = `report-trait-card tier-${a.tier}`;
            const title = document.createElement('strong'); title.textContent = a.display;
            const eff = document.createElement('span'); eff.textContent = a.summary_vi || '';
            card.append(title, eff);
            wrap.append(card);
          }
        }
        ra.append(wrap);
      }
    }
  }
  $('metrics').replaceChildren();
  for (const unit of result.units) {
    const row = document.createElement('tr');
    const hpCell = document.createElement('td');
    const maxHp = Math.round(unit.max_hp || 0);
    const bonusHp = Math.round(unit.bonus_hp || 0);
    hpCell.textContent = `${maxHp}`;
    if (bonusHp > 0) {
      const b = document.createElement('span'); b.className = 'bonus-val';
      const detail = [];
      if (Math.round(unit.item_bonus_hp || 0) > 0) detail.push(`đồ +${Math.round(unit.item_bonus_hp)}`);
      if (Math.round(unit.trait_bonus_hp || 0) > 0) detail.push(`tộc/hệ +${Math.round(unit.trait_bonus_hp)}`);
      if (Math.round(unit.augment_bonus_hp || 0) > 0) detail.push(`lõi +${Math.round(unit.augment_bonus_hp)}`);
      if (Math.round(unit.skill_bonus_hp || 0) > 0) detail.push(`chiêu/NT +${Math.round(unit.skill_bonus_hp)}`);
      b.textContent = ` (+${bonusHp}${detail.length ? ': ' + detail.join(', ') : ''})`;
      hpCell.append(b);
    }
    const manaCell = document.createElement('td'); manaCell.className = 'mana-val';
    manaCell.textContent = formatMana(unit.start_mana || 0, unit.max_mana || 0, unit.apiName);
    const nameCell = document.createElement('td');
    nameCell.textContent = `${unit.side ? 'Địch' : 'Tôi'} / ${unit.unit} ${'★'.repeat(unit.star || 1)}`;
    row.append(nameCell, hpCell, manaCell);
    for (const text of [unit.damage.toFixed(0), unit.healing.toFixed(0), unit.shielding.toFixed(0), unit.casts.toFixed(1), unit.remaining_hp.toFixed(0)]) {
      const cell = document.createElement('td'); cell.textContent = text; row.append(cell);
    }
    $('metrics').append(row);
  }
  showLimits(result.limitations);
  $('timeline').max = result.replay.length - 1;
  $('timeline').value = 0;
}
function showLimits(lines) {
  $('limitations').replaceChildren(...lines.map(line => { const p = document.createElement('p'); p.textContent = line; return p; }));
}

// ==================== LIVE UNIT CARDS ====================
function renderFrameUnits(frame) {
  const container = $('frame-units');
  container.replaceChildren();
  for (const side of [0, 1]) {
    const col = document.createElement('div');
    col.className = 'frame-col' + (side ? ' enemy' : '');
    const title = document.createElement('h3');
    title.textContent = side ? 'Đội đối thủ — trạng thái hiện tại' : 'Đội của tôi — trạng thái hiện tại';
    col.append(title);
    for (const unit of frame.units.filter(u => u.side === side)) {
      const card = document.createElement('div');
      card.className = 'frame-card' + (unit.hp <= 0 ? ' dead' : '');
      const head = document.createElement('div'); head.className = 'frame-head';
      const iconUrl = championData.get(unit.apiName)?.icon;
      if (iconUrl) {
        const img = document.createElement('img');
        img.src = iconUrl; img.alt = unit.name;
        head.append(img);
      }
      const name = document.createElement('strong'); name.textContent = unit.name;
      const star = document.createElement('span'); star.className = 'frame-star'; star.textContent = unit.is_summon ? 'Triệu hồi' : '★'.repeat(unit.star);
      head.append(name, star);
      const addTag = (txt, cls = '') => { const t = document.createElement('span'); t.className = 'frame-tag ' + cls; t.textContent = txt; head.append(t); };
      if (unit.hp <= 0) addTag('Đã hạ gục');
      else {
        if (unit.invuln) addTag('Bất tử (Zhonya)', 'stasis');
        else if (unit.untargetable) addTag('Ẩn mình', 'stasis');
        if (unit.stunned) addTag('Choáng');
        if (unit.burning) addTag('Thiêu đốt', 'burn');
      }
      card.append(head);

      const bars = document.createElement('div'); bars.className = 'frame-bars';
      const hpGroup = document.createElement('div'); hpGroup.className = 'bar-group';
      const hpLabel = document.createElement('div'); hpLabel.className = 'bar-label';
      const hpLeft = document.createElement('span'); hpLeft.textContent = `Máu: ${Math.round(unit.hp)} / ${Math.round(unit.max_hp)}`;
      const hpRight = document.createElement('span'); hpRight.className = 'bonus-val';
      const bonus = Math.round(unit.bonus_hp || 0);
      hpRight.textContent = bonus > 0 ? `+${bonus} máu cộng` : '';
      hpLabel.append(hpLeft, hpRight);
      const hpTrack = document.createElement('div'); hpTrack.className = 'bar-track';
      const hpFill = document.createElement('div'); hpFill.className = 'bar-fill hp';
      hpFill.style.width = `${Math.max(0, Math.min(100, (unit.hp / Math.max(1, unit.max_hp)) * 100))}%`;
      hpTrack.append(hpFill);
      if (unit.shield > 0) {
        const shFill = document.createElement('div'); shFill.className = 'bar-fill shield';
        shFill.style.width = `${Math.max(2, Math.min(100, (unit.shield / Math.max(1, unit.max_hp)) * 100))}%`;
        hpTrack.append(shFill);
      }
      hpGroup.append(hpLabel, hpTrack);

      const manaGroup = document.createElement('div'); manaGroup.className = 'bar-group';
      const manaLabel = document.createElement('div'); manaLabel.className = 'bar-label';
      const manaLeft = document.createElement('span'); manaLeft.className = 'mana-val';
      manaLeft.textContent = `Mana: ${formatMana(unit.mana, unit.max_mana, unit.apiName)}`;
      const manaRight = document.createElement('span'); manaRight.textContent = `Chiêu: ${unit.casts}`;
      manaLabel.append(manaLeft, manaRight);
      const manaTrack = document.createElement('div'); manaTrack.className = 'bar-track';
      const manaFill = document.createElement('div'); manaFill.className = 'bar-fill mana';
      manaFill.style.width = `${unit.max_mana > 0 ? Math.max(0, Math.min(100, (unit.mana / unit.max_mana) * 100)) : 0}%`;
      manaTrack.append(manaFill);
      manaGroup.append(manaLabel, manaTrack);

      bars.append(hpGroup, manaGroup);
      card.append(bars);

      const meta = document.createElement('div'); meta.className = 'frame-meta';
      const details = [`Gốc: ${Math.round(unit.base_max_hp || unit.max_hp)}`];
      if (Math.round(unit.item_bonus_hp || 0) > 0) details.push(`Đồ: +${Math.round(unit.item_bonus_hp)}`);
      if (Math.round(unit.trait_bonus_hp || 0) > 0) details.push(`Tộc/hệ: +${Math.round(unit.trait_bonus_hp)}`);
      if (Math.round(unit.augment_bonus_hp || 0) > 0) details.push(`Lõi: +${Math.round(unit.augment_bonus_hp)}`);
      if (Math.round(unit.skill_bonus_hp || 0) > 0) details.push(`Chiêu/NT: +${Math.round(unit.skill_bonus_hp)}`);
      if (Math.round(unit.shield || 0) > 0) details.push(`Lá chắn: +${Math.round(unit.shield)}`);
      if (Math.round(unit.healing || 0) > 0) details.push(`Hồi: +${Math.round(unit.healing)}`);
      details.push(`ST: ${Math.round(unit.damage || 0)}`);
      meta.textContent = details.join(' · ');
      card.append(meta);
      col.append(card);
    }
    container.append(col);
  }
}

// ==================== CANVAS RENDERER (EDIT + REPLAY + ITEM VFX) ====================
function drawHex(ctx, x, y, rad) {
  ctx.beginPath();
  for (let n = 0; n < 6; n++) {
    const a = (30 + n * 60) * Math.PI / 180;
    ctx.lineTo(x + rad * Math.cos(a), y + rad * Math.sin(a));
  }
  ctx.closePath();
}

function drawUnitToken(ctx, unit, isSelected = false) {
  const [x, y] = hexCenter(...unit.pos);
  ctx.save();
  if (unit.untargetable || unit.invuln) ctx.globalAlpha = 0.58;

  // Selected / Stasis / Burn glow rings
  if (isSelected) {
    ctx.strokeStyle = '#63e6be'; ctx.lineWidth = 3;
    drawHex(ctx, x, y, HEX_R - 2); ctx.stroke();
  }
  if (unit.invuln) {
    ctx.strokeStyle = '#ffe066'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(x, y - 6, 30, 0, Math.PI * 2); ctx.stroke();
  } else if (unit.burning) {
    ctx.strokeStyle = '#ff6b3d'; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.arc(x, y - 6, 29, 0, Math.PI * 2); ctx.stroke();
  }

  // Team ring + portrait
  ctx.fillStyle = unit.side ? '#a04d65' : '#247f83';
  ctx.beginPath(); ctx.arc(x, y - 6, 26, 0, Math.PI * 2); ctx.fill();
  const portrait = picture(portraits, unit.apiName, championData.get(unit.apiName)?.icon);
  if (portrait?.complete && portrait.naturalWidth) {
    ctx.save(); ctx.beginPath(); ctx.arc(x, y - 8, 22, 0, Math.PI * 2); ctx.clip();
    ctx.drawImage(portrait, x - 22, y - 30, 44, 44); ctx.restore();
  } else if (unit.is_summon) {
    ctx.fillStyle = '#18263b';
    ctx.beginPath(); ctx.arc(x, y - 8, 20, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#edc66d'; ctx.lineWidth = 2; ctx.stroke();
    ctx.font = 'bold 16px Segoe UI'; ctx.fillStyle = '#f5cb5c';
    ctx.fillText('◆', x, y - 2);
  }
  ctx.textAlign = 'center';
  ctx.font = 'bold 11px Segoe UI';
  ctx.fillStyle = '#edc66d';
  ctx.fillText(unit.is_summon ? 'Triệu hồi' : '★'.repeat(unit.star), x, y - 33);

  // Item icons
  unit.items.forEach((api, idx) => {
    const img = picture(itemPictures, api, itemData.get(api)?.icon);
    if (img?.complete && img.naturalWidth) ctx.drawImage(img, x - unit.items.length * 7.5 + idx * 15, y - 3, 14, 14);
  });

  // HP Bar + Shield overlay
  const bx = x - 31, bw = 62;
  ctx.fillStyle = '#0c1320'; ctx.fillRect(bx, y + 13, bw, 6);
  const hpRatio = Math.max(0, Math.min(1, unit.hp / Math.max(1, unit.max_hp)));
  ctx.fillStyle = '#73de95'; ctx.fillRect(bx, y + 13, bw * hpRatio, 6);
  if (unit.shield > 0) {
    const shRatio = Math.max(0.05, Math.min(1, unit.shield / Math.max(1, unit.max_hp)));
    ctx.fillStyle = '#f3d27a'; ctx.fillRect(bx + bw * (1 - shRatio), y + 13, bw * shRatio, 6);
  }
  // Mana Bar
  ctx.fillStyle = '#0c1320'; ctx.fillRect(bx, y + 20, bw, 4);
  if (unit.max_mana > 0) {
    ctx.fillStyle = '#47b8ff'; ctx.fillRect(bx, y + 20, bw * Math.max(0, Math.min(1, unit.mana / unit.max_mana)), 4);
  } else {
    ctx.fillStyle = '#2d3f59'; ctx.fillRect(bx, y + 20, bw, 4);
  }

  // Name & HP/Mana numbers
  ctx.font = '10px Segoe UI'; ctx.fillStyle = '#ffffff';
  ctx.fillText(unit.name.slice(0, 10), x, y + 34);
  ctx.font = 'bold 9.5px Segoe UI'; ctx.fillStyle = '#8ad4ff';
  const manaTxt = unit.max_mana > 0 ? `${Math.round(unit.mana)}/${Math.round(unit.max_mana)}` : 'NT';
  ctx.fillText(`${Math.round(unit.hp)}/${Math.round(unit.max_hp)} · ${manaTxt}`, x, y + 44);

  // Bonus HP (top-left) & Shield (top-right)
  ctx.font = 'bold 10px Segoe UI';
  if (unit.bonus_hp > 0) { ctx.fillStyle = '#7ef2a1'; ctx.fillText('+' + Math.round(unit.bonus_hp), x - 29, y - 22); }
  if (unit.shield > 0) { ctx.fillStyle = '#f3d27a'; ctx.fillText('+' + Math.round(unit.shield), x + 29, y - 22); }
  if (unit.stunned) { ctx.fillStyle = '#ffd43b'; ctx.fillText('✦', x + 24, y - 32); }
  ctx.restore();
}

function drawEffects(ctx, effects) {
  for (const eff of effects || []) {
    ctx.save();
    if (eff.kind === 'item_zap') {
      const [x, y] = hexCenter(...eff.source), [tx, ty] = hexCenter(...eff.center);
      const mx = (x + tx) / 2 + (ty - y) * 0.12, my = (y + ty) / 2 - (tx - x) * 0.12;
      ctx.strokeStyle = '#66d9ff'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(mx, my); ctx.lineTo(tx, ty); ctx.stroke();
      ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1; ctx.stroke();
    } else if (eff.kind === 'item_execute') {
      const [x, y] = hexCenter(...eff.source), [tx, ty] = hexCenter(...eff.center);
      ctx.strokeStyle = '#ff4d6d'; ctx.lineWidth = 3.5;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(tx, ty); ctx.stroke();
    } else if (eff.kind === 'item_burn') {
      const [tx, ty] = hexCenter(...eff.center);
      ctx.fillStyle = '#ff6b3d44'; ctx.strokeStyle = '#ff7b47'; ctx.lineWidth = 2;
      drawHex(ctx, tx, ty, HEX_R - 4); ctx.fill(); ctx.stroke();
    } else if (eff.kind === 'item_thorns') {
      ctx.fillStyle = '#f59f0033'; ctx.strokeStyle = '#fcc419'; ctx.lineWidth = 2;
      for (let r = 0; r < 8; r++) for (let c = 0; c < 7; c++) {
        if (hexDistance([c, r], eff.center) <= (eff.radius || 1)) {
          const [x, y] = hexCenter(c, r); drawHex(ctx, x, y, HEX_R); ctx.fill(); ctx.stroke();
        }
      }
    } else if (eff.kind === 'item_shield' || eff.kind === 'item_stasis') {
      const [tx, ty] = hexCenter(...eff.center);
      ctx.strokeStyle = eff.kind === 'item_stasis' ? '#ffe066' : '#f3d27a'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(tx, ty - 6, 33, 0, Math.PI * 2); ctx.stroke();
    } else if (eff.kind === 'item_heal') {
      const [tx, ty] = hexCenter(...eff.center);
      ctx.strokeStyle = '#5ce88a'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(tx, ty - 6, 32, 0, Math.PI * 2); ctx.stroke();
    } else if (eff.kind === 'projectile') {
      const [x, y] = hexCenter(...eff.source), [tx, ty] = hexCenter(...eff.center);
      ctx.strokeStyle = eff.side ? '#ff85a8' : '#63e6be'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(tx, ty); ctx.stroke();
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.arc((x + tx) / 2, (y + ty) / 2, 4, 0, Math.PI * 2); ctx.fill();
    } else if (eff.kind === 'chandelier') {
      const [tx, ty] = hexCenter(...eff.center);
      ctx.fillStyle = '#ffd43b28'; ctx.strokeStyle = '#ffd43b'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(tx, ty, HEX_R * 3.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.strokeStyle = '#fff3bf'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(tx, ty, HEX_R * 1.8, 0, Math.PI * 2); ctx.stroke();
    } else if (eff.kind === 'disco_ball') {
      const [tx, ty] = hexCenter(...eff.center);
      ctx.fillStyle = '#da77f240'; ctx.strokeStyle = '#e599f7'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(tx, ty, HEX_R * Math.max(0.7, (eff.radius || 1) * 0.75), 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (eff.kind === 'sona_wave') {
      const [tx, ty] = hexCenter(...eff.center);
      ctx.fillStyle = '#ffd43b1f'; ctx.strokeStyle = '#74c0fc'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(tx, ty, HEX_R * 4.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (['web', 'confetti'].includes(eff.kind)) {
      ctx.strokeStyle = eff.side ? '#ffafc4' : '#9be8db'; ctx.lineWidth = 2;
      const [x, y] = hexCenter(...eff.source), [tx, ty] = hexCenter(...eff.center);
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(tx, ty); ctx.stroke();
    } else if (Array.isArray(eff.cells) && eff.cells.length) {
      ctx.fillStyle = eff.side ? '#ffafc444' : '#9be8db44';
      ctx.strokeStyle = eff.side ? '#ffafc4' : '#9be8db'; ctx.lineWidth = 2;
      for (const [c, r] of eff.cells) {
        const [x, y] = hexCenter(c, r); drawHex(ctx, x, y, HEX_R); ctx.fill(); ctx.stroke();
      }
    } else {
      ctx.fillStyle = eff.side ? '#ffafc444' : '#9be8db44';
      ctx.strokeStyle = eff.side ? '#ffafc4' : '#9be8db'; ctx.lineWidth = 2;
      for (let r = 0; r < 8; r++) for (let c = 0; c < 7; c++) {
        if (hexDistance([c, r], eff.center) <= eff.radius) {
          const [x, y] = hexCenter(c, r); drawHex(ctx, x, y, HEX_R); ctx.fill(); ctx.stroke();
        }
      }
    }
    ctx.restore();
  }
}

function draw() {
  if (!catalog) return;
  const ctx = $('board').getContext('2d');
  ctx.clearRect(0, 0, W, H);
  // Draw 8x7 hex grid
  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 7; col++) {
      const [x, y] = hexCenter(col, row);
      drawHex(ctx, x, y, HEX_R);
      const isHover = viewMode === 'edit' && hoverHex && hoverHex[0] === col && hoverHex[1] === row;
      ctx.fillStyle = isHover ? (row < 4 ? '#4d3255' : '#21455c') : (row < 4 ? '#2b2033' : '#15293a');
      ctx.fill();
      ctx.strokeStyle = isHover ? '#edc66d' : '#36465e';
      ctx.lineWidth = isHover ? 2 : 1;
      ctx.stroke();
    }
  }
  // Divider line between enemy half and own half
  ctx.save();
  ctx.strokeStyle = '#edc66d44'; ctx.setLineDash([6, 6]); ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(24, 307); ctx.lineTo(W - 24, 307); ctx.stroke();
  ctx.restore();

  if (viewMode === 'replay' && result) {
    const frame = result.replay[Number($('timeline').value)];
    $('clock').textContent = frame.time.toFixed(1) + 's';
    drawEffects(ctx, frame.effects);
    for (const unit of frame.units) {
      if (unit.hp > 0) drawUnitToken(ctx, unit, false);
    }
    renderFrameUnits(frame);
  } else {
    // Edit mode: render both boards directly on the hex grid with live preview HP & Mana
    for (const side of ['enemy', 'own']) {
      boards[side].forEach((u, index) => {
        const st = previewStats(u);
        if (!st) return;
        const itemApis = (u.items || []).map(n => catalog.items.find(i => i.name === n)?.apiName).filter(Boolean);
        const token = {
          side: side === 'enemy' ? 1 : 0,
          name: st.champ.display,
          apiName: st.champ.apiName,
          star: u.star || 1,
          items: itemApis,
          pos: toCanvasPos(side, u.pos),
          hp: st.totalHp,
          max_hp: st.totalHp,
          bonus_hp: st.bonusHp,
          shield: 0,
          mana: st.startMana,
          max_mana: st.maxMana,
          stunned: false, burning: false, untargetable: false, invuln: false,
        };
        const isSel = selectedUnit && selectedUnit.side === side && selectedUnit.index === index;
        drawUnitToken(ctx, token, isSel);
      });
    }
  }
}

function play() {
  if (playing !== null) { stop(); return; }
  if (!result) return;
  if (viewMode !== 'replay') setReplayMode();
  if (Number($('timeline').value) >= Number($('timeline').max)) $('timeline').value = 0;
  $('play').textContent = 'Ⅱ Dừng';
  const intervalMs = Math.round(160 / playSpeed);
  playing = setInterval(() => {
    const next = Number($('timeline').value) + 1;
    if (next > Number($('timeline').max)) { stop(); return; }
    $('timeline').value = next;
    draw();
  }, intervalMs);
}

// ==================== INIT ====================
async function init() {
  try {
    const response = await fetch('/api/simulation/catalog'); catalog = await response.json();
    if (!response.ok) throw Error(catalog.detail);
    championData = new Map(catalog.champions.map(c => [c.apiName, c]));
    itemData = new Map(catalog.items.map(i => [i.apiName, i]));
    traitData = new Map((catalog.traits || []).map(t => [t.apiName, t]));
    augmentData = new Map((catalog.augments || []).map(a => [a.apiName, a]));
    const counts = catalog.counts;
    $('version').textContent = `S19 · snapshot ${catalog.patch} · ${catalog.model_version} · ${counts.skills}/${counts.champions} tướng (${counts.passives_implemented}/${counts.passives_total} nội tại) · ${counts.traits}/49 tộc/hệ · ${counts.items}/140 đồ · ${counts.combat_augments}/${counts.augments} lõi giao tranh`;
    const skillOpt = $('mode').querySelector('option[value="skills"]');
    if (skillOpt) skillOpt.textContent = `Kỹ năng, nội tại, ${counts.traits} tộc/hệ & lõi`;
    $('tab-champs').textContent = `Tướng (${counts.champions})`;
    $('tab-items').textContent = `Trang bị (${counts.items})`;
    $('tab-augments').textContent = `Lõi (${counts.augments})`;
    $('controls').disabled = false;

    $('sample').onclick = loadSample;
    $('import').onclick = importMain;
    $('clear-board').onclick = clearBoard;
    $('run').onclick = run;
    $('edit-mode').onclick = () => { setEditMode(false); status('Đã quay lại chế độ xếp bàn. Kéo thả tướng/đồ tùy ý.'); };
    $('play').onclick = play;
    $('speed').onclick = () => {
      playSpeed = playSpeed === 1 ? 2 : 1;
      $('speed').textContent = playSpeed + '×';
      if (playing !== null) { stop(); play(); }
    };
    $('timeline').oninput = () => { if (viewMode !== 'replay') setReplayMode(); draw(); };
    $('mode').onchange = () => onBoardChanged('Đã đổi chế độ mô phỏng.');
    for (const id of ['seed', 'trials']) $(id).onchange = () => { if (result) setEditMode(true); };

    $('tab-champs').onclick = () => switchPickerTab('champs');
    $('tab-items').onclick = () => switchPickerTab('items');
    $('tab-augments').onclick = () => switchPickerTab('augments');
    $('champ-search').oninput = renderChampPicker;
    $('item-search').oninput = renderItemPicker;
    $('aug-search').oninput = renderAugPicker;
    $('aug-side-own').onclick = () => { augTargetSide = 'own'; renderAugSlots('own'); renderAugPicker(); };
    $('aug-side-enemy').onclick = () => { augTargetSide = 'enemy'; renderAugSlots('enemy'); renderAugPicker(); };
    $('cost-filters').querySelectorAll('.fpill').forEach(btn => {
      btn.onclick = () => {
        activeCost = btn.dataset.cost;
        $('cost-filters').querySelectorAll('.fpill').forEach(b => b.classList.toggle('active', b === btn));
        renderChampPicker();
      };
    });
    $('cat-filters').querySelectorAll('.fpill').forEach(btn => {
      btn.onclick = () => {
        activeCat = btn.dataset.cat;
        $('cat-filters').querySelectorAll('.fpill').forEach(b => b.classList.toggle('active', b === btn));
        renderItemPicker();
      };
    });
    $('aug-kind-filters').querySelectorAll('.fpill').forEach(btn => {
      btn.onclick = () => {
        activeAugKind = btn.dataset.kind;
        $('aug-kind-filters').querySelectorAll('.fpill').forEach(b => b.classList.toggle('active', b === btn));
        renderAugPicker();
      };
    });
    $('aug-tier-filters').querySelectorAll('.fpill').forEach(btn => {
      btn.onclick = () => {
        activeAugTier = btn.dataset.tier;
        $('aug-tier-filters').querySelectorAll('.fpill').forEach(b => b.classList.toggle('active', b === btn));
        renderAugPicker();
      };
    });

    $('support').onclick = () => {
      showLimits([
        `Tướng (${counts.skills}/${counts.champions}) & Nội tại (${counts.passives_implemented}/${counts.passives_total}): đủ 100% tướng S19.`,
        `Tộc/hệ (${counts.traits}/49): đủ 100% tộc/hệ S19 trong giao tranh.`,
        `Trang bị (${counts.items}/140): đủ 10 mảnh, 39 đồ ghép, 22 Ấn, 32 Tạo Tác và 37 Ánh Sáng.`,
        `Lõi công nghệ (${counts.combat_augments}/${counts.augments} lõi giao tranh): chọn tối đa 3 lõi/bên; lõi kinh tế & cấp Ấn được đánh dấu rõ ngoài giao tranh.`,
        ...catalog.limitations,
      ]);
      $('limits').open = true;
      $('limits').scrollIntoView({behavior: 'smooth'});
    };
    $('export').onclick = () => {
      if (!result) return;
      const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'}));
      const a = document.createElement('a'); a.href = url; a.download = 's19-battle.json'; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };

    setupCanvasEvents();
    renderChampPicker();
    renderItemPicker();
    renderAugPicker();
    const preset = new URLSearchParams(location.search).get('preset');
    if (preset && /^[a-zA-Z0-9_-]+$/.test(preset)) {
      try {
        const pr = await fetch(`/static/${preset}.json`);
        if (!pr.ok) throw Error('Không tìm thấy bàn preset: ' + preset);
        const pdata = await pr.json();
        boards.own = Array.isArray(pdata.own) ? pdata.own : [];
        boards.enemy = Array.isArray(pdata.enemy) ? pdata.enemy : [];
        augments.own = Array.isArray(pdata.own_augments) ? pdata.own_augments.slice(0, 3) : [];
        augments.enemy = Array.isArray(pdata.enemy_augments) ? pdata.enemy_augments.slice(0, 3) : [];
        selectedUnit = boards.own.length ? {side: 'own', index: 0} : null;
        onBoardChanged(`Đã nạp ${pdata.title || preset}. Bấm ▶ Giả lập ngay trên bàn để xem diễn biến.`);
      } catch (err) {
        loadSample();
        status(err.message);
      }
    } else {
      loadSample();
    }
  } catch (error) { status(error.message); }
}
init();
