/* Standalone local simulation UI. No chat, vision, or model-provider calls. */
'use strict';
const $ = id => document.getElementById(id);
let catalog, result = null, playing = null;
const portraits = new Map();
const itemPictures = new Map();
let championData = new Map(), itemData = new Map(), traitData = new Map();
function picture(cache, api, url) {
  if (!cache.has(api) && url) {
    const image = new Image();
    image.decoding = 'async';
    image.onload = () => { if (result) draw(); };
    cache.set(api, image);
    image.src = url;
  }
  return cache.get(api);
}
const boards = {own: [], enemy: []};
const supported = () => catalog.champions.filter(c => c.skill);
const status = text => { $('status').textContent = text; };
function clearResult() {
  result = null; stop(); $('report').hidden = true; $('replay').hidden = true;
  status('Bàn đấu hoặc cấu hình đã đổi. Chạy lại để có kết quả mới.');
}
function stop() {
  if (playing !== null) clearInterval(playing);
  playing = null;
  $('play').textContent = '▶ Phát';
}
function option(value, text) {
  const o = document.createElement('option');
  o.value = value; o.textContent = text;
  return o;
}
function selector(values, current, change) {
  const select = document.createElement('select');
  for (const [value, text] of values) select.append(option(value, text));
  select.value = String(current);
  select.onchange = () => { change(select.value); clearResult(); };
  return select;
}
function labeled(text, input) {
  const label = document.createElement('label');
  input.setAttribute('aria-label', text);
  label.append(document.createTextNode(text), input);
  return label;
}
function pill(text, cls) {
  const span = document.createElement('span');
  span.className = 'pill ' + cls;
  span.textContent = text;
  return span;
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
  if (skillsMode && ['DA_Gnar19', 'DA_Jhin19', 'DA_Smeech19'].includes(champ.apiName)) {
    startMana = 0;
  } else if (maxMana > 0) {
    startMana = Math.min(maxMana, startMana + bonusStartMana);
  } else {
    startMana = 0;
  }
  return {
    champ, baseHp, itemBonusHp, passiveBonusHp,
    bonusHp: itemBonusHp + passiveBonusHp, totalHp,
    startMana, maxMana, skillsMode,
  };
}
function formatMana(cur, max, api) {
  if (!max) return 'Nội tại (0/0)';
  if (api === 'DA_Gnar19' && max === 3) return `${Math.round(cur)}/${Math.round(max)} đòn`;
  if (api === 'DA_Jhin19' && max === 4) return `${Math.round(cur)}/${Math.round(max)} phát`;
  if (api === 'DA_Smeech19' && max === 4) return `${Math.round(cur)}/${Math.round(max)}s`;
  return `${Math.round(cur)}/${Math.round(max)}`;
}
function buildStatBar(unit) {
  const bar = document.createElement('div');
  bar.className = 'unit-stats';
  const st = previewStats(unit);
  if (!st) return bar;
  bar.append(pill(`Máu: ${Math.round(st.totalHp)} (gốc ${Math.round(st.baseHp)})`, 'hp'));
  if (st.bonusHp > 0.5) {
    const parts = [];
    if (st.itemBonusHp > 0.5) parts.push(`đồ +${Math.round(st.itemBonusHp)}`);
    if (st.passiveBonusHp > 0.5) parts.push(`nội tại +${Math.round(st.passiveBonusHp)}`);
    bar.append(pill(`+${Math.round(st.bonusHp)} máu cộng (${parts.join(' · ')})`, 'bonus'));
  }
  bar.append(pill(`Mana: ${formatMana(st.startMana, st.maxMana, st.champ.apiName)}`, 'mana'));
  if (st.champ.skill) {
    const tag = st.champ.has_passive ? '✦ Kỹ năng + Nội tại' : '✦ Kỹ năng thử nghiệm';
    const el = pill(tag, 'skill');
    if (st.champ.skill_note) el.title = st.champ.skill_note;
    bar.append(el);
  } else {
    const miss = st.champ.has_passive ? 'Chưa có kỹ năng/nội tại' : 'Chưa có kỹ năng';
    bar.append(pill(miss, 'warn'));
  }
  return bar;
}
function computeBoardTraits(side) {
  const counts = new Map();
  const unitTraits = boards[side].map(unit => {
    const champ = catalog.champions.find(c => c.name === unit.unit);
    const set = new Set(champ?.traits || []);
    for (const itemName of unit.items || []) {
      const it = catalog.items.find(i => i.name === itemName);
      if (it?.emblem_trait) set.add(it.emblem_trait);
    }
    return {unit, champ, set};
  });
  for (const row of unitTraits) {
    for (const api of row.set) {
      const inc = api === 'DA_KDA19' ? (row.unit.star || 1) : 1;
      counts.set(api, (counts.get(api) || 0) + inc);
    }
  }
  const rows = [];
  for (const [api, count] of counts.entries()) {
    const meta = traitData.get(api);
    if (!meta) continue;
    let active = 0;
    for (const t of meta.thresholds) if (count >= t) active = t;
    rows.push({...meta, count, active});
  }
  rows.sort((a, b) => (b.active > 0) - (a.active > 0) || (a.unique - b.unique) || (b.active - a.active) || (b.count - a.count) || a.display.localeCompare(b.display));
  return rows;
}
function renderTraits(side) {
  const box = $(side + '-traits');
  if (!box) return;
  box.replaceChildren();
  const rows = computeBoardTraits(side);
  if (!rows.length) return;
  const activeMode = $('mode').value === 'skills';
  for (const r of rows) {
    const nextBp = r.thresholds.find(t => t > r.count) || r.thresholds[r.thresholds.length - 1];
    const unitSuffix = r.count_mode === 'stars' ? '★' : '';
    const el = document.createElement('span');
    el.className = 'trait-pill' + (activeMode && r.active > 0 ? (r.unique ? ' active unique' : ' active') : '');
    el.textContent = r.active > 0 ? `${r.display} · ${r.count}${unitSuffix}/${r.active}` : `${r.display} · ${r.count}${unitSuffix}/${nextBp}`;
    el.title = r.desc || r.display;
    box.append(el);
  }
}
function render(side) {
  const box = $(side); box.replaceChildren();
  renderTraits(side);
  boards[side].forEach((unit, index) => {
    const row = document.createElement('div'); row.className = 'unit';
    const champion = catalog.champions.find(c => c.name === unit.unit);
    const portrait = document.createElement('img');
    portrait.className = 'portrait'; portrait.loading = 'lazy'; portrait.decoding = 'async';
    portrait.alt = champion?.display || unit.unit; portrait.src = champion?.icon || '';
    const unitLabel = labeled('Tướng', selector(
      catalog.champions.map(c => [c.name, `${c.display} (${c.cost}v${c.skill ? ' ✦' : ''})`]),
      unit.unit,
      value => { unit.unit = value; render(side); }
    ));
    unitLabel.className = 'champion-choice'; unitLabel.prepend(portrait); row.append(unitLabel);
    row.append(labeled('Sao', selector([1,2,3].map(v => [v, v + '★']), unit.star, value => { unit.star = Number(value); render(side); })));
    row.append(labeled('Hàng', selector([0,1,2,3].map(v => [v, String(v)]), unit.pos[0], value => { unit.pos[0] = Number(value); })));
    row.append(labeled('Cột', selector([0,1,2,3,4,5,6].map(v => [v, String(v)]), unit.pos[1], value => { unit.pos[1] = Number(value); })));
    const remove = document.createElement('button'); remove.type = 'button'; remove.textContent = '×'; remove.title = 'Bỏ tướng';
    remove.onclick = () => { boards[side].splice(index, 1); render(side); clearResult(); };
    row.append(remove);
    const gear = document.createElement('div'); gear.className = 'gear';
    const slots = [...unit.items]; while (slots.length < 3) slots.push('');
    slots.forEach((item, i) => {
      const pic = document.createElement('img'); pic.className = 'item-picture';
      const updatePicture = value => {
        const selected = catalog.items.find(g => g.name === value);
        pic.hidden = !selected; pic.src = selected?.icon || ''; pic.alt = selected?.display || '';
      };
      updatePicture(item);
      const known = catalog.items.some(g => g.name === item);
      const input = selector(
        [['', '— Không đồ —'], ...catalog.items.map(it => [it.name, it.display]), ...(!known && item ? [[item, item + ' • chưa hỗ trợ']] : [])],
        item,
        value => { slots[i] = value; unit.items = slots.filter(Boolean); render(side); }
      );
      input.setAttribute('aria-label', 'Trang bị ' + (i + 1));
      const slot = document.createElement('div'); slot.className = 'gear-slot';
      slot.append(pic, input); gear.append(slot);
    });
    row.append(gear);
    row.append(buildStatBar(unit));
    box.append(row);
  });
}
function add(side) {
  const choices = $('mode').value === 'skills' ? supported() : catalog.champions;
  const champion = choices.find(c => !boards[side].some(u => u.unit === c.name));
  const occupied = new Set(boards[side].map(u => u.pos.join(',')));
  let pos;
  for (let r = 0; r < 4 && !pos; r++) for (let c = 0; c < 7; c++) if (!occupied.has([r, c].join(','))) { pos = [r, c]; break; }
  if (!champion || !pos) { status('Không còn tướng/ô trống phù hợp.'); return; }
  boards[side].push({unit: champion.name, star: 2, pos, items: []}); render(side); clearResult();
}
function loadSample() {
  const name = api => catalog.champions.find(c => c.apiName === api).name;
  const item = api => catalog.items.find(c => c.apiName === api).name;
  boards.own = [
    {unit: name('DA_Taric19'), star: 2, pos: [0, 3], items: [item('DA_WarmogsArmor')]},
    {unit: name('DA_Ziggs19'), star: 2, pos: [3, 3], items: [item('DA_SpearOfShojin')]},
  ];
  boards.enemy = [
    {unit: name('DA_Lillia19'), star: 2, pos: [0, 3], items: [item('DA_WarmogsArmor')]},
    {unit: name('DA_Neeko19'), star: 2, pos: [3, 3], items: [item('DA_SpearOfShojin')]},
  ];
  render('own'); render('enemy'); clearResult();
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
    boards.own = own; boards.enemy = enemy;
    render('own'); render('enemy'); clearResult();
    status('Đã lấy bàn. Kiểm tra vị trí, số sao và bỏ trang bị chưa được hỗ trợ trước khi chạy.');
  } catch (error) { status(error.message); }
}
async function run() {
  clearResult(); $('controls').disabled = true; status('Đang giả lập trên CPU…');
  try {
    const response = await fetch('/api/simulation', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({...boards, mode: $('mode').value, trials: Number($('trials').value), seed: Number($('seed').value)}),
    });
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
    result = data; showReport(); status('Đã chạy xong. Có thể đổi đồ/vị trí rồi chạy lại cùng seed để so sánh.');
  } catch (error) { status(error.message); } finally { $('controls').disabled = false; }
}
function showReport() {
  $('report').hidden = false; $('replay').hidden = false;
  $('rate').textContent = 'Tôi thắng trong mô hình: ' + (result.model_win_pct === null ? 'Chưa phân định' : result.model_win_pct.toFixed(1) + '%');
  $('outcomes').textContent = `${result.own_wins} thắng · ${result.enemy_wins} thua · ${result.draws} hòa · ${result.unresolved} chưa phân định / ${result.trials} lượt. Chưa phải xác suất thắng trận thật.`;
  $('timing').textContent = `Giao tranh TB: ${result.mean_combat_seconds.toFixed(1)}s · CPU: ${result.compute_seconds.toFixed(2)}s · Seed: ${result.seed} · 0 lượt gọi LLM`;
  $('interval').textContent = result.model_sampling_interval_95 ? `Khoảng lấy mẫu 95%: ${result.model_sampling_interval_95.map(v => v.toFixed(1)).join('–')}%. Chỉ đo nhiễu của mô hình, không đo độ chính xác với game.` : '';
  const rt = $('report-traits');
  if (rt) {
    rt.replaceChildren();
    for (const [key, label] of [['own', 'Tộc/hệ tôi:'], ['enemy', 'Tộc/hệ địch:']]) {
      const activeList = (result.traits?.[key] || []).filter(t => t.active > 0);
      const wrap = document.createElement('div');
      const strong = document.createElement('strong'); strong.textContent = label; wrap.append(strong);
      if (!activeList.length) {
        const none = document.createElement('span'); none.className = 'dim'; none.textContent = 'Không kích hoạt'; wrap.append(none);
      } else {
        for (const t of activeList) {
          const el = document.createElement('span');
          el.className = 'trait-pill active' + (t.unique ? ' unique' : '');
          el.textContent = `${t.display} (${t.count}${t.count_mode === 'stars' ? '★' : ''}/${t.active})`;
          wrap.append(el);
        }
      }
      rt.append(wrap);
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
      const b = document.createElement('span');
      b.className = 'bonus-val';
      const detail = [];
      if (Math.round(unit.item_bonus_hp || 0) > 0) detail.push(`đồ +${Math.round(unit.item_bonus_hp)}`);
      if (Math.round(unit.trait_bonus_hp || 0) > 0) detail.push(`tộc/hệ +${Math.round(unit.trait_bonus_hp)}`);
      if (Math.round(unit.skill_bonus_hp || 0) > 0) detail.push(`chiêu/NT +${Math.round(unit.skill_bonus_hp)}`);
      b.textContent = ` (+${bonusHp}${detail.length ? ': ' + detail.join(', ') : ''})`;
      hpCell.append(b);
    }
    const manaCell = document.createElement('td');
    manaCell.className = 'mana-val';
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
  draw();
}
function showLimits(lines) {
  $('limitations').replaceChildren(...lines.map(line => { const p = document.createElement('p'); p.textContent = line; return p; }));
}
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
      const img = document.createElement('img');
      img.src = championData.get(unit.apiName)?.icon || ''; img.alt = unit.name;
      const name = document.createElement('strong'); name.textContent = unit.name;
      const star = document.createElement('span'); star.className = 'frame-star'; star.textContent = '★'.repeat(unit.star);
      head.append(img, name, star);
      if (unit.hp <= 0) {
        const tag = document.createElement('span'); tag.className = 'frame-tag'; tag.textContent = 'Đã hạ gục'; head.append(tag);
      } else if (unit.stunned) {
        const tag = document.createElement('span'); tag.className = 'frame-tag'; tag.textContent = 'Choáng'; head.append(tag);
      }
      card.append(head);

      const bars = document.createElement('div'); bars.className = 'frame-bars';
      // HP bar
      const hpGroup = document.createElement('div'); hpGroup.className = 'bar-group';
      const hpLabel = document.createElement('div'); hpLabel.className = 'bar-label';
      const hpLeft = document.createElement('span');
      hpLeft.textContent = `Máu: ${Math.round(unit.hp)} / ${Math.round(unit.max_hp)}`;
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

      // Mana bar
      const manaGroup = document.createElement('div'); manaGroup.className = 'bar-group';
      const manaLabel = document.createElement('div'); manaLabel.className = 'bar-label';
      const manaLeft = document.createElement('span'); manaLeft.className = 'mana-val';
      manaLeft.textContent = `Mana: ${formatMana(unit.mana, unit.max_mana, unit.apiName)}`;
      const manaRight = document.createElement('span');
      manaRight.textContent = `Chiêu: ${unit.casts}`;
      manaLabel.append(manaLeft, manaRight);
      const manaTrack = document.createElement('div'); manaTrack.className = 'bar-track';
      const manaFill = document.createElement('div'); manaFill.className = 'bar-fill mana';
      const manaPct = unit.max_mana > 0 ? Math.max(0, Math.min(100, (unit.mana / unit.max_mana) * 100)) : 0;
      manaFill.style.width = `${manaPct}%`;
      manaTrack.append(manaFill);
      manaGroup.append(manaLabel, manaTrack);

      bars.append(hpGroup, manaGroup);
      card.append(bars);

      const meta = document.createElement('div'); meta.className = 'frame-meta';
      const details = [`Gốc: ${Math.round(unit.base_max_hp || unit.max_hp)}`];
      if (Math.round(unit.item_bonus_hp || 0) > 0) details.push(`Đồ: +${Math.round(unit.item_bonus_hp)} máu`);
      if (Math.round(unit.trait_bonus_hp || 0) > 0) details.push(`Tộc/hệ: +${Math.round(unit.trait_bonus_hp)} máu`);
      if (Math.round(unit.skill_bonus_hp || 0) > 0) details.push(`Kỹ năng/NT: +${Math.round(unit.skill_bonus_hp)} máu`);
      if (Math.round(unit.shield || 0) > 0) details.push(`Lá chắn: +${Math.round(unit.shield)}`);
      if (Math.round(unit.healing || 0) > 0) details.push(`Đã hồi: +${Math.round(unit.healing)}`);
      details.push(`ST: ${Math.round(unit.damage || 0)}`);
      meta.textContent = details.join(' · ');
      card.append(meta);
      col.append(card);
    }
    container.append(col);
  }
}
function draw() {
  if (!result) return;
  const frame = result.replay[Number($('timeline').value)], ctx = $('board').getContext('2d');
  const W = 840, H = 620;
  ctx.clearRect(0, 0, W, H);
  $('clock').textContent = frame.time.toFixed(1) + 's';
  const center = (c, r) => [76 + (c + (r % 2) * 0.5) * 98, 48 + r * 74];
  const drawHex = (x, y, rad) => {
    ctx.beginPath();
    for (let n = 0; n < 6; n++) {
      const a = (30 + n * 60) * Math.PI / 180;
      ctx.lineTo(x + rad * Math.cos(a), y + rad * Math.sin(a));
    }
    ctx.closePath();
  };
  for (let row = 0; row < 8; row++) for (let col = 0; col < 7; col++) {
    const [x, y] = center(col, row);
    drawHex(x, y, 43);
    ctx.fillStyle = row < 4 ? '#302336' : '#172c3c'; ctx.fill();
    ctx.strokeStyle = '#3b4a61'; ctx.stroke();
  }
  const hexDistance = (a, b) => {
    const q = p => p[0] - (p[1] - (p[1] & 1)) / 2;
    const dq = q(a) - q(b), dr = a[1] - b[1];
    return Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq + dr));
  };
  for (const effect of frame.effects || []) {
    ctx.strokeStyle = effect.side ? '#ffafc4' : '#9be8db';
    ctx.lineWidth = 2;
    if (['web', 'confetti'].includes(effect.kind)) {
      const [x, y] = center(...effect.source), [tx, ty] = center(...effect.center);
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(tx, ty); ctx.stroke();
    } else if (Array.isArray(effect.cells) && effect.cells.length) {
      for (const [c, r] of effect.cells) {
        const [x, y] = center(c, r);
        drawHex(x, y, 43);
        ctx.fillStyle = effect.side ? '#ffafc444' : '#9be8db44';
        ctx.fill(); ctx.stroke();
      }
    } else {
      for (let r = 0; r < 8; r++) for (let c = 0; c < 7; c++) {
        if (hexDistance([c, r], effect.center) <= effect.radius) {
          const [x, y] = center(c, r);
          drawHex(x, y, 43);
          ctx.fillStyle = effect.side ? '#ffafc444' : '#9be8db44';
          ctx.fill(); ctx.stroke();
        }
      }
    }
  }
  ctx.lineWidth = 1;
  for (const unit of frame.units) {
    if (unit.hp <= 0) continue;
    const [x, y] = center(...unit.pos);
    // Team ring + portrait
    ctx.fillStyle = unit.side ? '#a04d65' : '#247f83';
    ctx.beginPath(); ctx.arc(x, y - 5, 27, 0, Math.PI * 2); ctx.fill();
    const portrait = picture(portraits, unit.apiName, championData.get(unit.apiName)?.icon);
    if (portrait?.complete && portrait.naturalWidth) {
      ctx.save(); ctx.beginPath(); ctx.arc(x, y - 7, 23, 0, Math.PI * 2); ctx.clip();
      ctx.drawImage(portrait, x - 23, y - 30, 46, 46); ctx.restore();
    }
    ctx.textAlign = 'center';
    ctx.font = 'bold 11px Segoe UI';
    ctx.fillStyle = '#edc66d';
    ctx.fillText('★'.repeat(unit.star), x, y - 33);
    // Item icons
    unit.items.forEach((api, idx) => {
      const img = picture(itemPictures, api, itemData.get(api)?.icon);
      if (img?.complete && img.naturalWidth) ctx.drawImage(img, x - unit.items.length * 7.5 + idx * 15, y - 2, 14, 14);
    });
    // HP Bar + Shield overlay
    const bx = x - 31, bw = 62;
    ctx.fillStyle = '#0c1320'; ctx.fillRect(bx, y + 14, bw, 6);
    const hpRatio = Math.max(0, Math.min(1, unit.hp / Math.max(1, unit.max_hp)));
    ctx.fillStyle = '#73de95'; ctx.fillRect(bx, y + 14, bw * hpRatio, 6);
    if (unit.shield > 0) {
      const shRatio = Math.max(0.05, Math.min(1, unit.shield / Math.max(1, unit.max_hp)));
      ctx.fillStyle = '#f3d27a'; ctx.fillRect(bx + bw * (1 - shRatio), y + 14, bw * shRatio, 6);
    }
    // Mana Bar
    ctx.fillStyle = '#0c1320'; ctx.fillRect(bx, y + 21, bw, 5);
    if (unit.max_mana > 0) {
      const manaRatio = Math.max(0, Math.min(1, unit.mana / unit.max_mana));
      ctx.fillStyle = '#47b8ff'; ctx.fillRect(bx, y + 21, bw * manaRatio, 5);
    } else {
      ctx.fillStyle = '#2d3f59'; ctx.fillRect(bx, y + 21, bw, 5);
    }
    // Text: name + exact HP/Mana
    ctx.font = '10.5px Segoe UI';
    ctx.fillStyle = '#ffffff';
    ctx.fillText(`${unit.name.slice(0, 9)}`, x, y + 36);
    ctx.font = 'bold 10px Segoe UI';
    ctx.fillStyle = '#8ad4ff';
    const manaTxt = unit.max_mana > 0 ? `${Math.round(unit.mana)}/${Math.round(unit.max_mana)}` : 'NT';
    ctx.fillText(`${Math.round(unit.hp)}/${Math.round(unit.max_hp)} · ${manaTxt}`, x, y + 46);
    // Bonus HP badge (top-left) & Shield badge (top-right)
    ctx.font = 'bold 10px Segoe UI';
    if (unit.bonus_hp > 0) {
      ctx.fillStyle = '#7ef2a1';
      ctx.fillText('+' + Math.round(unit.bonus_hp), x - 29, y - 22);
    }
    if (unit.shield > 0) {
      ctx.fillStyle = '#f3d27a';
      ctx.fillText('+' + Math.round(unit.shield), x + 29, y - 22);
    }
  }
  renderFrameUnits(frame);
}
function play() {
  if (playing !== null) { stop(); return; }
  if (!result) return;
  if (Number($('timeline').value) === Number($('timeline').max)) $('timeline').value = 0;
  $('play').textContent = 'Ⅱ Dừng';
  playing = setInterval(() => {
    const next = Number($('timeline').value) + 1;
    if (next > Number($('timeline').max)) { stop(); return; }
    $('timeline').value = next;
    draw();
  }, 160);
}
async function init() {
  try {
    const response = await fetch('/api/simulation/catalog'); catalog = await response.json();
    if (!response.ok) throw Error(catalog.detail);
    championData = new Map(catalog.champions.map(c => [c.apiName, c]));
    itemData = new Map(catalog.items.map(i => [i.apiName, i]));
    traitData = new Map((catalog.traits || []).map(t => [t.apiName, t]));
    const counts = catalog.counts || {champions: catalog.champions.length, skills: supported().length, passives_total: 0, passives_implemented: 0, traits: traitData.size, items: catalog.items.length};
    $('version').textContent = `S19 · snapshot ${catalog.patch} · ${catalog.model_version} · ${counts.skills}/${counts.champions} kỹ năng (${counts.passives_implemented}/${counts.passives_total} nội tại) · ${counts.traits}/49 tộc/hệ · ${counts.items}/140 đồ`;
    const skillOpt = $('mode').querySelector('option[value="skills"]');
    if (skillOpt) skillOpt.textContent = `Kỹ năng, nội tại & ${counts.traits} tộc/hệ • ${counts.skills} tướng`;
    $('controls').disabled = false;
    $('sample').onclick = loadSample; $('import').onclick = importMain;
    $('add-own').onclick = () => add('own'); $('add-enemy').onclick = () => add('enemy');
    $('run').onclick = run; $('play').onclick = play; $('timeline').oninput = draw;
    $('mode').onchange = () => { render('own'); render('enemy'); clearResult(); };
    for (const id of ['seed', 'trials']) $(id).onchange = clearResult;
    $('support').onclick = () => {
      showLimits([
        `Tướng có kỹ năng/nội tại thử nghiệm (${counts.skills}/${counts.champions}): ` + supported().map(c => c.display + (c.has_passive ? ' [NT]' : '')).join(', '),
        `Nội tại tướng đã mô phỏng: ${counts.passives_implemented}/${counts.passives_total} tướng có nội tại trong S19.`,
        `Trang bị hỗ trợ (${counts.items}/140): ` + catalog.items.map(c => c.display).join(', '),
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
    loadSample();
    status('Đã nạp bàn mẫu. Chọn Giả lập trận chiến để chạy.');
  } catch (error) { status(error.message); }
}
init();
