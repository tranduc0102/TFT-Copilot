/* Standalone local simulation UI. No chat, vision, or model-provider calls. */
'use strict';
const $ = id => document.getElementById(id);
let catalog, result = null, playing = null;
const portraits = new Map();
const itemPictures = new Map();
let championData = new Map(), itemData = new Map();
function picture(cache, api, url) {
  if (!cache.has(api) && url) {const image=new Image();image.decoding='async';image.onload=()=>{if(result)draw();};cache.set(api,image);image.src=url;}
  return cache.get(api);
}
const boards = {own: [], enemy: []};
const supported = () => catalog.champions.filter(c => c.skill);
const status = text => { $('status').textContent = text; };
function clearResult() {
  result = null; stop(); $('report').hidden = true; $('replay').hidden = true;
  status('Bàn đấu hoặc cấu hình đã đổi. Chạy lại để có kết quả mới.');
}
function stop() {if (playing !== null) clearInterval(playing); playing = null; $('play').textContent = '▶ Phát';}
function option(value, text) {const o = document.createElement('option'); o.value = value; o.textContent = text; return o;}
function selector(values, current, change) {
  const select = document.createElement('select');
  for (const [value, text] of values) select.append(option(value, text));
  select.value = String(current); select.onchange = () => {change(select.value); clearResult();}; return select;
}
function labeled(text, input) {const label = document.createElement('label'); input.setAttribute('aria-label', text); label.append(document.createTextNode(text), input); return label;}
function render(side) {
  const box = $(side); box.replaceChildren();
  boards[side].forEach((unit, index) => {
    const row = document.createElement('div'); row.className = 'unit';
    const champion = catalog.champions.find(c => c.name === unit.unit);
    const portrait = document.createElement('img'); portrait.className = 'portrait'; portrait.loading='lazy';portrait.decoding='async';portrait.alt = champion?.display || unit.unit; portrait.src = champion?.icon || '';
    const unitLabel = labeled('Tướng', selector(catalog.champions.map(c => [c.name, c.display+(c.skill?' ✦':'')]), unit.unit, value => {unit.unit = value; const selected = catalog.champions.find(c => c.name === value); portrait.src=selected.icon; portrait.alt=selected.display;}));
    unitLabel.className = 'champion-choice'; unitLabel.prepend(portrait); row.append(unitLabel);
    row.append(labeled('Sao', selector([1,2,3].map(v => [v,v+'★']), unit.star, value => unit.star = Number(value))));
    row.append(labeled('Hàng', selector([0,1,2,3].map(v => [v,String(v)]), unit.pos[0], value => unit.pos[0] = Number(value))));
    row.append(labeled('Cột', selector([0,1,2,3,4,5,6].map(v => [v,String(v)]), unit.pos[1], value => unit.pos[1] = Number(value))));
    const remove = document.createElement('button'); remove.type = 'button'; remove.textContent = '×'; remove.title = 'Bỏ tướng';
    remove.onclick = () => {boards[side].splice(index, 1); render(side); clearResult();}; row.append(remove);
    const gear = document.createElement('div'); gear.className = 'gear';
    const slots = [...unit.items]; while (slots.length < 3) slots.push('');
    slots.forEach((item, i) => {
      const picture=document.createElement('img');picture.className='item-picture';
      const updatePicture=value=>{const selected=catalog.items.find(gear=>gear.name===value);picture.hidden=!selected;picture.src=selected?.icon||'';picture.alt=selected?.display||'';};
      updatePicture(item);
      const known = catalog.items.some(gear => gear.name === item);
      const input = selector([['','— Không đồ —'], ...catalog.items.map(i => [i.name, i.display]), ...(!known && item ? [[item,item+' • chưa hỗ trợ']] : [])], item,
        value => {slots[i] = value; unit.items = slots.filter(Boolean);updatePicture(value);});
      input.setAttribute('aria-label', 'Trang bị '+(i+1));const slot=document.createElement('div');slot.className='gear-slot';slot.append(picture,input);gear.append(slot);
    });
    row.append(gear); box.append(row);
  });
}
function add(side) {
  const choices = $('mode').value === 'skills' ? supported() : catalog.champions;
  const champion = choices.find(c => !boards[side].some(u => u.unit === c.name));
  const occupied = new Set(boards[side].map(u => u.pos.join(',')));
  let pos;
  for (let r=0; r<4 && !pos; r++) for (let c=0;c<7;c++) if (!occupied.has([r,c].join(','))) {pos=[r,c]; break;}
  if (!champion || !pos) {status('Không còn tướng/ô trống phù hợp.'); return;}
  boards[side].push({unit:champion.name,star:2,pos,items:[]}); render(side); clearResult();
}
function loadSample() {
  const name = api => catalog.champions.find(c => c.apiName === api).name;
  const item = api => catalog.items.find(c => c.apiName === api).name;
  boards.own = [{unit:name('DA_Taric19'),star:2,pos:[0,3],items:[item('DA_WarmogsArmor')]}, {unit:name('DA_Ziggs19'),star:2,pos:[3,3],items:[item('DA_SpearOfShojin')]}];
  boards.enemy = [{unit:name('DA_Lillia19'),star:2,pos:[0,3],items:[item('DA_WarmogsArmor')]}, {unit:name('DA_Neeko19'),star:2,pos:[3,3],items:[item('DA_SpearOfShojin')]}];
  render('own'); render('enemy'); clearResult();
}
function importMain() {
  try {
    if (Number(localStorage.getItem('tft_state_set')) !== 19) throw Error('Bàn trang chính chưa phải mùa 19.');
    const source = JSON.parse(localStorage.getItem('tft_state') || '{}');
    if (!Array.isArray(source.units)) throw Error('Chưa có bàn ở trang chính.');
    const own = source.units.map(u => ({unit:u.unit,star:u.star||1,pos:u.pos,items:u.items||[]}));
    const enemy = Array.isArray(source.opp?.units) ? source.opp.units.map(u => ({unit:u.unit,star:u.star||1,pos:u.pos,items:u.items||[]})) : boards.enemy;
    if ([...own,...enemy].some(u => !Array.isArray(u.pos) || u.pos.length!==2 || !catalog.champions.some(c=>c.name===u.unit))) throw Error('Hãy chọn đủ vị trí và tướng hợp lệ cho hai bàn ở trang chính trước khi lấy vào.');
    boards.own = own; boards.enemy = enemy;
    render('own'); render('enemy'); clearResult(); status('Đã lấy bàn. Kiểm tra vị trí, số sao và bỏ trang bị chưa được hỗ trợ trước khi chạy.');
  } catch (error) {status(error.message);}
}
async function run() {
  clearResult(); $('controls').disabled = true; status('Đang giả lập trên CPU…');
  try {
    const response = await fetch('/api/simulation', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      ...boards, mode:$('mode').value, trials:Number($('trials').value), seed:Number($('seed').value)})});
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
    result = data; showReport(); status('Đã chạy xong. Có thể đổi đồ/vị trí rồi chạy lại cùng seed để so sánh.');
  } catch (error) {status(error.message);} finally {$('controls').disabled = false;}
}
function showReport() {
  $('report').hidden = false; $('replay').hidden = false;
  $('rate').textContent = 'Tôi thắng trong mô hình: '+(result.model_win_pct === null?'Chưa phân định':result.model_win_pct.toFixed(1)+'%');
  $('outcomes').textContent = `${result.own_wins} thắng · ${result.enemy_wins} thua · ${result.draws} hòa · ${result.unresolved} chưa phân định / ${result.trials} lượt. Chưa phải xác suất thắng trận thật.`;
  $('timing').textContent = `Giao tranh TB: ${result.mean_combat_seconds.toFixed(1)}s · CPU: ${result.compute_seconds.toFixed(2)}s · Seed: ${result.seed} · 0 lượt gọi LLM`;
  $('interval').textContent = result.model_sampling_interval_95 ? `Khoảng lấy mẫu 95%: ${result.model_sampling_interval_95.map(v=>v.toFixed(1)).join('–')}%. Chỉ đo nhiễu của mô hình, không đo độ chính xác với game.`:'';
  $('metrics').replaceChildren();
  for (const unit of result.units) {
    const row = document.createElement('tr');
    for (const text of [(unit.side?'Địch':'Tôi')+' / '+unit.unit, unit.damage.toFixed(0), unit.healing.toFixed(0), unit.shielding.toFixed(0), unit.casts.toFixed(1)]) {
      const cell = document.createElement('td'); cell.textContent = text; row.append(cell);
    } $('metrics').append(row);
  }
  showLimits(result.limitations);
  $('timeline').max = result.replay.length-1; $('timeline').value = 0; draw();
}
function showLimits(lines) {$('limitations').replaceChildren(...lines.map(line => {const p=document.createElement('p');p.textContent=line;return p;}));}
function draw() {
  if (!result) return;
  const frame = result.replay[Number($('timeline').value)], ctx = $('board').getContext('2d');
  ctx.clearRect(0,0,800,540); $('clock').textContent = frame.time.toFixed(1)+'s';
  const center = (c,r) => [65+(c+(r%2)*.5)*94,42+r*65];
  for (let row=0;row<8;row++) for (let col=0;col<7;col++) {
    const [x,y] = center(col,row); ctx.beginPath();
    for (let n=0;n<6;n++) {const a=(30+n*60)*Math.PI/180;ctx.lineTo(x+42*Math.cos(a),y+42*Math.sin(a));}
    ctx.closePath();ctx.fillStyle=row<4?'#302336':'#172c3c';ctx.fill();ctx.strokeStyle='#3b4a61';ctx.stroke();
  }
  const hexDistance=(a,b)=>{const q=p=>p[0]-(p[1]-(p[1]&1))/2;const dq=q(a)-q(b),dr=a[1]-b[1];return Math.max(Math.abs(dq),Math.abs(dr),Math.abs(dq+dr));};
  for(const effect of frame.effects||[]){
    ctx.strokeStyle=effect.side?'#ffafc4':'#9be8db';ctx.lineWidth=2;
    if(['web','confetti'].includes(effect.kind)){const [x,y]=center(...effect.source),[tx,ty]=center(...effect.center);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(tx,ty);ctx.stroke();}
    else for(let r=0;r<8;r++)for(let c=0;c<7;c++)if(hexDistance([c,r],effect.center)<=effect.radius){const [x,y]=center(c,r);ctx.beginPath();for(let n=0;n<6;n++){const a=(30+n*60)*Math.PI/180;ctx.lineTo(x+42*Math.cos(a),y+42*Math.sin(a));}ctx.closePath();ctx.fillStyle=effect.side?'#ffafc444':'#9be8db44';ctx.fill();ctx.stroke();}
  }ctx.lineWidth=1;
  for (const unit of frame.units) {
    if (unit.hp<=0) continue;
    const [x,y] = center(...unit.pos);ctx.fillStyle=unit.side?'#a04d65':'#247f83';ctx.beginPath();ctx.arc(x,y,29,0,Math.PI*2);ctx.fill();
    const portrait=picture(portraits,unit.apiName,championData.get(unit.apiName)?.icon);
    if(portrait?.complete && portrait.naturalWidth){ctx.save();ctx.beginPath();ctx.arc(x,y-4,25,0,Math.PI*2);ctx.clip();ctx.drawImage(portrait,x-25,y-29,50,50);ctx.restore();}
    ctx.fillStyle='#fff';ctx.font='12px Segoe UI';ctx.textAlign='center';ctx.fillText(unit.name.slice(0,10),x,y+32);
    ctx.fillStyle='#edc66d';ctx.fillText('★'.repeat(unit.star),x,y-30);
    unit.items.forEach((api,index)=>{const image=picture(itemPictures,api,itemData.get(api)?.icon);if(image?.complete&&image.naturalWidth)ctx.drawImage(image,x-unit.items.length*8+index*16,y+4,15,15);});
    ctx.fillStyle='#101725';ctx.fillRect(x-29,y+21,58,5);ctx.fillStyle='#8de0a6';ctx.fillRect(x-29,y+21,58*Math.max(0,Math.min(1,unit.hp/unit.max_hp)),5);
    if(unit.shield>0){ctx.fillStyle='#edc66d';ctx.fillText('+'+Math.round(unit.shield),x+30,y-15);}
  }
}
function play() {
  if (playing!==null) {stop();return;} if (!result) return;
  if (Number($('timeline').value)===Number($('timeline').max)) $('timeline').value=0;
  $('play').textContent='Ⅱ Dừng'; playing=setInterval(()=>{const next=Number($('timeline').value)+1;if(next>Number($('timeline').max)){stop();return;}$('timeline').value=next;draw();},250);
}
async function init() {
  try {
    const response = await fetch('/api/simulation/catalog');catalog=await response.json();
    if (!response.ok) throw Error(catalog.detail);
    championData=new Map(catalog.champions.map(c=>[c.apiName,c]));itemData=new Map(catalog.items.map(i=>[i.apiName,i]));
    $('version').textContent = `S19 · snapshot ${catalog.patch} · ${catalog.model_version}`;
    $('controls').disabled=false;
    $('sample').onclick=loadSample; $('import').onclick=importMain; $('add-own').onclick=()=>add('own');$('add-enemy').onclick=()=>add('enemy');
    $('run').onclick=run; $('play').onclick=play;$('timeline').oninput=draw;
    for (const id of ['mode','seed','trials']) $(id).onchange=clearResult;
    $('support').onclick=()=>{showLimits(['Kỹ năng thử nghiệm: '+supported().map(c=>c.display).join(', '),'Trang bị: '+catalog.items.map(c=>c.display).join(', '),...catalog.limitations]);$('limits').open=true;$('limits').scrollIntoView({behavior:'smooth'});};
    $('export').onclick=()=>{if(!result)return;const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='s19-battle.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
    loadSample(); status('Đã nạp bàn mẫu. Chọn Giả lập trận chiến để chạy.');
  } catch (error) {status(error.message);}
}
init();
