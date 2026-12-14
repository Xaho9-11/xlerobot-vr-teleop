// Demo Day show mode (demoday-console-spec.md section 7, 2026-12-09).
//   M1  show-mode switch (server state, survives reloads): lists only DEMO / P00, recording form defaults to
//       participant DEMO / scenario demoday, a "Demo" badge; permanent delete of every DEMO recording.
//   M2  after a DEMO recording ends: frozen encoding runs (encoding.py all), "encoding…" while it runs, then the
//       behaviour-pattern card - everything read from encoding.json (no new computation). On a failure the card
//       shows what was recognised (cycles.json) and says how far the encoding got.
//   M3  greeting: replay of a chosen P00 recording from the ready pose (robot replay of the original commands).
//   S2  "robot replays from the encoding": core replay with source "reconstruction" (encoding/reconstruction.csv).
// Words describe what the robot did, never why (spec section 2, rule 2). Text follows the console language.

const $ = (s, r = document) => r.querySelector(s);
const en = () => localStorage.getItem('fmp_lang') === 'en';
const T = (zh, e) => (en() ? e : zh);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const getJSON = (u) => fetch(u, { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const post = (u, b) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })
  .then((r) => r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` })));
const PHASES = ['Reach', 'Approach', 'Place', 'Retreat'];
const PH_COL = { Reach: '#86d3c8', Approach: '#7fb2e6', Place: '#e2b45c', Retreat: '#b49be0' };
const SIDE = (s) => (s === 'left' ? T('左', 'L') : s === 'right' ? T('右', 'R') : '');
const fmtS = (s) => `${(+s).toFixed(1)} s`;

export function createDemo({ send, refresh }) {
  let st = { on: false, greeting: null }, robot = null, lastHandled = null, busy = null, card = null;

  // ------------------------------------------------------------------ top-bar switch + corner badge
  const sw = document.createElement('button');
  sw.id = 'demo-toggle'; sw.className = 'quiet demo-toggle'; sw.dataset.noTr = '';
  $('.top .actions').insertBefore(sw, $('#ui-lang'));
  const badge = document.createElement('div');
  badge.id = 'demo-badge'; badge.dataset.noTr = ''; badge.textContent = 'DEMO'; badge.hidden = true;
  document.body.appendChild(badge);
  sw.addEventListener('click', async () => {
    const on = !st.on;
    if (on && !confirm(T('打开展示模式？\n\n数据页只显示 DEMO 和 P00 的录制，新录制默认记为参与者 DEMO、场景 demoday。',
      'Turn on show mode?\n\nThe data view shows only DEMO and P00 recordings; new recordings are saved as participant DEMO, scenario demoday.'))) return;
    const r = await post('/api/demo', { on });
    if (!r.ok) { alert(r.error || 'failed'); return; }
    st = r;
    if (on) send('rec_session', { participant: 'DEMO', scenario: 'demoday', style: '' });
    else closeCard();
    paint(); refresh?.();
  });

  // ------------------------------------------------------------------ left-rail section (only in show mode)
  const sec = document.createElement('section');
  sec.id = 'demo-sec'; sec.dataset.noTr = ''; sec.hidden = true;
  $('.rail.left').appendChild(sec);
  async function fillSection() {
    const eps = (await getJSON('/api/episodes'))?.episodes || [];
    const p00 = eps.filter((e) => e.participant === 'P00' && e.duration);
    const mine = eps.filter((e) => ['DEMO', 'P00'].includes(e.participant) && e.duration && !e.replay_of);
    const lab = (e) => `${e.participant} #${e.episode} ${e.scenario} v${e.version} · ${Math.round(e.duration)} s`;
    sec.innerHTML = `<h6>${T('展示模式', 'SHOW MODE')}</h6>
      <div class="demo-row"><span>${T('打招呼动作（P00 录制）', 'Greeting (a P00 recording)')}</span>
        <select id="demo-greet"><option value="">${T('— 选择 —', '— choose —')}</option>
          ${p00.map((e) => `<option value="${esc(e.id)}" ${e.id === st.greeting ? 'selected' : ''}>${esc(lab(e))}</option>`).join('')}</select>
        <button class="primary" id="demo-greet-go">${T('打招呼', 'Wave hello')}</button></div>
      <div class="demo-row"><span>${T('模式卡（DEMO / P00 录制）', 'Pattern card (DEMO / P00 recording)')}</span>
        <select id="demo-card-ep">${mine.map((e) => `<option value="${esc(e.id)}">${esc(lab(e))}</option>`).join('')}</select>
        <button class="quiet" id="demo-card-go">${T('显示模式卡', 'Show pattern card')}</button></div>
      <button class="link danger" id="demo-purge">${T('永久删除全部 DEMO 录制…', 'Delete all DEMO recordings for good…')}</button>`;
    $('#demo-greet', sec).addEventListener('change', async (e) => {
      const r = await post('/api/demo', { greeting: e.target.value || null });
      if (!r.ok) alert(r.error); else st = r;
      paintGreet();
    });
    $('#demo-greet-go', sec).addEventListener('click', greet);
    $('#demo-card-go', sec).addEventListener('click', () => { const id = $('#demo-card-ep', sec).value; if (id) runCard(id, null); });
    $('#demo-purge', sec).addEventListener('click', purge);
    paintGreet();
  }
  function paintGreet() {
    const b = $('#demo-greet-go', sec);
    if (!b) return;
    const ready = robot?.mode === 'ready' && !robot?.motion;
    b.disabled = !st.greeting || !ready;
    b.title = !st.greeting ? T('先选一条 P00 录制', 'Choose a P00 recording first') : ready ? '' : T('先上扭矩并展开到就绪姿态', 'Torque on and unfold to the ready pose first');
  }
  function greet() {  // M3: the original commands of the chosen P00 recording, from the ready pose
    if (!st.greeting) return;
    if (!confirm(T('机器人会先移到这条录制的起始姿态，再按原速播放打招呼动作。\n请确认手臂周围没有人和障碍物。',
      'The robot first moves to the start pose of the recording, then plays the greeting at recorded speed.\nMake sure nobody and nothing is near the arms.'))) return;
    send('replay', { episode: st.greeting, source: 'original' });
  }
  async function purge() {
    const pv = await getJSON('/api/demo/purge');
    if (!pv) return alert('failed');
    if (pv.recording) return alert(T('正在录制：先结束录制再删除。', 'Recording: stop it before deleting.'));
    if (!pv.count && !pv.teleop_logs.length) return alert(T('没有 DEMO 录制。', 'There are no DEMO recordings.'));
    const list = [...pv.recordings, ...pv.trash.map((x) => `${T('回收站', 'trash')}/${x}`)];
    const msg = T(`永久删除 ${pv.count} 条 DEMO 录制（${pv.mb} MB，含视频、robot.csv、编码结果），不进回收站，无法恢复：\n\n${list.join('\n')}\n\n另删除展示模式期间的遥操日志 ${pv.teleop_logs.length} 个、编码任务记录 ${pv.jobs.length} 个。P00 和其他会话不受影响。`,
      `Delete ${pv.count} DEMO recordings for good (${pv.mb} MB: videos, robot.csv, encodings). No trash, cannot be undone:\n\n${list.join('\n')}\n\nAlso deleted: ${pv.teleop_logs.length} teleoperation logs from show mode and ${pv.jobs.length} encoding job records. P00 and other sessions are not touched.`);
    if (!confirm(msg)) return;
    const r = await post('/api/demo/purge', { count: pv.count });
    if (!r.ok) return alert(r.error || 'failed');
    alert(T(`已删除 ${r.removed} 条录制、${r.teleop_logs} 个遥操日志。`, `Deleted ${r.removed} recordings and ${r.teleop_logs} teleoperation logs.`));
    closeCard(); refresh?.(); fillSection();
  }

  function paint() {
    sw.textContent = st.on ? T('展示模式 · 开', 'Show mode · on') : T('展示模式', 'Show mode');
    sw.classList.toggle('on', st.on);
    badge.hidden = !st.on; sec.hidden = !st.on;
    document.body.classList.toggle('show-mode', st.on);
    if (st.on) fillSection();
  }

  // ------------------------------------------------------------------ M2: encode after a DEMO recording, then the card
  async function runCard(id, tStop) {
    busy = { id, t0: tStop ?? performance.now() };
    showBusy();
    const enc = await getJSON(`/data/${id}/encoding/encoding.json`);
    const fresh = enc && tStop == null;  // a manual "show card" for an already encoded recording: no re-run
    if (!fresh) {
      const r = await post('/api/encode', { id });
      if (!r.ok) { busy = null; return showCard(id, null, null, r.error); }
      const jid = r.result;
      for (;;) {
        await new Promise((res) => setTimeout(res, 700));
        if (busy?.id !== id) return;  // replaced by a newer one
        const j = ((await getJSON('/api/jobs'))?.jobs || []).find((x) => x.id === jid);
        if (j && j.state !== 'running') break;
        showBusy();
      }
    }
    const [e2, cyc] = await Promise.all([getJSON(`/data/${id}/encoding/encoding.json`), getJSON(`/data/${id}/encoding/cycles.json`)]);
    const ok = cyc ? cyc.ok : !!e2;
    const secs = (performance.now() - busy.t0) / 1000;
    if (tStop != null) post('/api/demo/timing', { episode: id, seconds: secs, ok, note: 'end of recording -> card' });
    busy = null;
    showCard(id, ok ? e2 : null, cyc, ok ? null : cyc?.error, secs);
  }

  function host() {
    if (!card) { card = document.createElement('div'); card.id = 'demo-card'; card.dataset.noTr = ''; document.body.appendChild(card); }
    card.hidden = false; return card;
  }
  function closeCard() { busy = null; if (card) card.hidden = true; }
  function showBusy() {
    if (!busy) return;
    const s = Math.round((performance.now() - busy.t0) / 1000);
    host().innerHTML = `<div class="dc-busy"><i class="spin"></i><div><b>${T('编码中…', 'Encoding…')}</b>
      <span>${T('用冻结的编码规则切分刚才的动作', 'Segmenting the movement with the frozen encoding rules')} · ${s} s</span></div></div>`;
  }

  let shown = null;  // last card arguments, re-rendered on a language switch
  function showCard(id, enc, cyc, error, secs) {
    shown = [id, enc, cyc, error, secs];
    const el = host();
    const title = `<header><div><b>${T('行为模式卡', 'Behaviour pattern card')}</b><span>${esc(id.split('/')[0].replace(/^\d+_/, ''))} · ${esc(id.split('/')[1] || '')}</span></div>
      <button class="dc-x" title="${T('关闭', 'Close')}">×</button></header>`;
    el.innerHTML = title + (enc ? bodyOk(enc) : bodyFail(cyc, error));
    $('.dc-x', el).addEventListener('click', closeCard);
    const rb = $('#dc-replay', el);
    if (rb) rb.addEventListener('click', () => {
      if (!confirm(T('让机器人按编码重放这次动作？\n机器人会先移到起始姿态，再按编码生成的轨迹运动（不是原始录制）。\n请确认手臂周围没有人和障碍物。',
        'Let the robot replay this movement from its encoding?\nIt first moves to the start pose, then follows the trajectory generated from the encoding (not the raw recording).\nMake sure nobody and nothing is near the arms.'))) return;
      send('replay', { episode: id, source: 'reconstruction' });
    });
    paintReplay();
  }
  function paintReplay() {
    const rb = card && !card.hidden && $('#dc-replay', card);
    if (!rb) return;
    const ready = robot?.mode === 'ready' && !robot?.motion;
    rb.disabled = !ready;
    rb.title = ready ? '' : T('先上扭矩并展开到就绪姿态', 'Torque on and unfold to the ready pose first');
  }

  // ---- card bodies (all values from encoding.json / cycles.json)
  function timeline(t0, t1, segs, marks, pauses, heads) {
    const W = 520, x = (t) => 10 + ((t - t0) / Math.max(0.1, t1 - t0)) * (W - 20);
    let svg = `<svg class="dc-tl" viewBox="0 0 ${W} 118" width="100%">`;
    for (const s of segs) {
      const a = x(s.a), b = x(s.b);
      svg += `<rect x="${a}" y="8" width="${Math.max(1, b - a - 1)}" height="22" rx="3" fill="${s.col}" opacity="${s.dim ? 0.25 : 0.85}"/>`;
      if (b - a > 46) svg += `<text x="${(a + b) / 2}" y="23" class="ph">${esc(s.name)}</text>`;
    }
    for (const m of marks) {  // gripper lane
      const cx = x(m.t);
      svg += m.kind === 'cycle' ? `<line x1="${cx}" x2="${cx}" y1="38" y2="50" class="mk-c"/>`
        : `<path d="M${cx - 5} ${m.kind === 'release' ? 38 : 50} L${cx + 5} ${m.kind === 'release' ? 38 : 50} L${cx} ${m.kind === 'release' ? 50 : 38} Z" class="mk-${m.kind}"/>`;
    }
    for (const p of pauses) svg += `<rect x="${x(p.t)}" y="60" width="${Math.max(2, x(p.t + p.d) - x(p.t))}" height="10" rx="2" class="mk-pause"/>`;
    for (const h of heads) svg += `<rect x="${x(h.t)}" y="80" width="${Math.max(2, x(h.t + h.d) - x(h.t))}" height="10" rx="2" class="mk-head"/>`;
    svg += `<text x="10" y="112" class="ax">0 s</text><text x="${W - 10}" y="112" class="ax" text-anchor="end">${fmtS(t1 - t0)}</text></svg>`;
    return `<div class="dc-lanes"><span>${T('阶段', 'Phases')}</span><span>${T('夹爪', 'Gripper')}</span><span>${T('停顿', 'Pauses')}</span><span>${T('头部', 'Head')}</span></div>${svg}`;
  }

  function bodyOk(e) {
    const t0 = e.events.motion_start, t1 = e.events.end;
    const segs = e.phases.map((p) => ({ a: p.t_start, b: p.t_start + p.duration, col: PH_COL[p.name], name: p.name }));
    const cyc = e.gripper?.cycles || [];
    const marks = [];
    for (const c of cyc) {
      if (c.class === 'grasp' || c.class === 'handover') {
        marks.push({ t: c.close.t, kind: 'grasp' });
        if (c.release && c.open) marks.push({ t: c.open.t, kind: 'release' });
      } else marks.push({ t: c.close.t, kind: 'cycle' });
    }
    const pauses = (e.pauses || []).map((p) => ({ t: p.t_start, d: p.duration, phase: p.phase }));
    const heads = (e.head_moves || []).map((h) => ({ t: h.t_start, d: h.duration, phase: h.phase, pan: h.pan_deg }));
    const longest = pauses.reduce((m, p) => Math.max(m, p.d), 0);
    const others = cyc.filter((c) => !['grasp', 'handover'].includes(c.class));
    const o = e.object || {};
    const lines = [];
    if (o.grasp) lines.push([o.grasp.t, `${T('抓起', 'Grasp')} · ${SIDE(o.grasp.arm)}`]);
    for (const h of o.handovers || []) lines.push([h.t, `${T('换手', 'Handover')} · ${SIDE(h.from_arm)}→${SIDE(h.to_arm)}`]);
    if (o.arrival) lines.push([o.arrival.t, T('到达放置区上方', 'Above the placing zone')]);
    if (o.release) lines.push([o.release.t, `${T('放下', 'Release')} · ${SIDE(o.release.arm)}`]);
    for (const c of others) lines.push([c.close.t, `${T('开合', 'Gripper cycle')} · ${c.phase || ''} · ${SIDE(c.side)}`]);
    for (const p of pauses.filter((p) => p.d >= 0.5)) lines.push([p.t, `${T('停顿', 'Pause')} ${fmtS(p.d)} · ${p.phase}`]);
    for (const h of heads.filter((h) => Math.abs(h.pan) >= 15)) lines.push([h.t, `${T('头部转向', 'Head turn')} ${h.pan > 0 ? T('右', 'right') : T('左', 'left')} ${Math.abs(h.pan).toFixed(0)}° · ${h.phase}`]);
    lines.sort((a, b) => a[0] - b[0]);
    const z = e.size || {};
    const params = (z.trajectory_params || 0) + (z.symbolic_params || 0) + (z.start_params || 0);
    const pct = z.raw_values ? (100 * params / z.raw_values) : null;
    const nf = (n) => Number(n).toLocaleString(en() ? 'en-US' : 'zh-CN');
    return `${timeline(t0, t1, segs, marks, pauses, heads)}
      <div class="dc-legend"><span><i class="lg-grasp"></i>${T('抓起', 'Grasp')}</span><span><i class="lg-release"></i>${T('放下', 'Release')}</span><span><i class="lg-cycle"></i>${T('开合', 'Gripper cycle')}</span></div>
      <div class="dc-nums">
        <div><b>${fmtS(t1 - t0)}</b><span>${T('总时长', 'Duration')}</span></div>
        <div><b>${pauses.length}</b><span>${T('停顿', 'Pauses')}${pauses.length ? ` · ${T('最长', 'longest')} ${fmtS(longest)}` : ''}</span></div>
        <div><b>${cyc.length}</b><span>${T('夹爪开合', 'Gripper cycles')}</span></div>
        <div><b>${heads.length}</b><span>${T('头部动作', 'Head movements')}</span></div>
      </div>
      ${pct != null ? `<div class="dc-size">${T(`你的动作：原始 <b>${nf(z.raw_values)}</b> 个数值 → 编码 <b>${nf(params)}</b> 个参数（${pct.toFixed(1)}%）`,
        `Your movement: <b>${nf(z.raw_values)}</b> raw values → <b>${nf(params)}</b> encoding parameters (${pct.toFixed(1)}%)`)}</div>` : ''}
      <ol class="dc-events">${lines.map(([t, s]) => `<li><span>${fmtS(t - t0)}</span>${esc(s)}</li>`).join('')}</ol>
      <div class="dc-foot"><button class="primary" id="dc-replay">${T('机器人按编码重放', 'Robot replays from the encoding')}</button></div>`;
  }

  function bodyFail(cyc, error) {
    const ev = cyc?.events || {};
    const noPlace = /Approach -> Place not found/.test(error || '');
    const t0 = ev.motion_start, t1 = ev.last;
    const reached = noPlace ? 'Approach' : 'Reach';
    const msg = noPlace ? T('这次没有完成放置，编码只覆盖到 Approach 阶段（抓起之后）。', 'No placement this time: the encoding covers up to the Approach phase (after the grasp).')
      : /no motion/.test(error || '') ? T('这次没有检测到动作，没有可编码的部分。', 'No movement was detected this time: there is nothing to encode.')
        : T('这次没有识别出抓起，编码只覆盖到 Reach 阶段。', 'No grasp was recognised this time: the encoding covers up to the Reach phase.');
    let tl = '';
    if (t0 != null && t1 != null) {
      const segs = noPlace
        ? [{ a: t0, b: ev.grasp, col: PH_COL.Reach, name: 'Reach' }, { a: ev.grasp, b: ev.release, col: PH_COL.Approach, name: 'Approach …' },
          { a: ev.release, b: t1, col: '#5c636d', name: '', dim: true }]
        : [{ a: t0, b: t1, col: PH_COL.Reach, name: 'Reach …' }];
      const marks = (cyc?.cycles || []).filter((c) => c.close >= t0).map((c) => ({ t: c.close, kind: 'cycle' }));
      tl = timeline(t0, t1, segs, marks, [], []);
    }
    const lines = (cyc?.cycles || []).map((c) => [c.close, `${T('夹爪闭合', 'Gripper closed')} · ${SIDE(c.side)}${c.open != null ? ` · ${fmtS(c.open - c.close)}` : ''}`]);
    if (noPlace) { lines.push([ev.grasp, `${T('抓起', 'Grasp')}`]); lines.push([ev.release, `${T('张开', 'Opened')}`]); }
    lines.sort((a, b) => a[0] - b[0]);
    return `<div class="dc-note">${msg}</div>${tl}
      <ol class="dc-events">${lines.filter(([t]) => t != null).map(([t, s]) => `<li><span>${fmtS(t - (t0 ?? 0))}</span>${esc(s)}</li>`).join('')}</ol>
      <div class="dc-reached">${T('已识别到', 'Recognised up to')}: <b>${reached}</b></div>`;
  }

  // ------------------------------------------------------------------ language switch: re-render own texts
  document.querySelectorAll('#ui-lang button').forEach((b) => b.addEventListener('click', () => setTimeout(() => {
    paint(); if (shown && card && !card.hidden && !busy) showCard(...shown);
  }, 0)));

  (async () => { st = (await getJSON('/api/demo')) || st; paint(); })();

  return {
    onState(s) {  // every state frame from app.js
      robot = s;
      paintGreet(); paintReplay();
      if (!st.on) return;
      const r = s.rec;
      if (r && !r.on && r.session && r.session.participant !== 'DEMO' && !s.mock && window.__demoFixed !== r.session.participant) {
        window.__demoFixed = r.session.participant;  // show mode keeps the recording form on DEMO / demoday
        send('rec_session', { participant: 'DEMO', scenario: 'demoday' });
      }
      const last = r && !r.on ? r.last : null;
      if (last?.t_end && last.participant === 'DEMO' && !last.replay_of && last.t_end !== lastHandled) {
        const first = lastHandled === null;
        lastHandled = last.t_end;
        if (first && Date.now() / 1000 - last.t_end > 30) return;  // an old recording at page load: no card
        const t = performance.now();
        (async () => {  // the recording's id: the DEMO episode with this start time
          for (let k = 0; k < 10; k++) {
            const e = ((await getJSON('/api/episodes'))?.episodes || []).find((x) => x.participant === 'DEMO' && Math.abs((x.t_start || 0) - last.t_start) < 0.01);
            if (e) return runCard(e.id, t);
            await new Promise((res) => setTimeout(res, 500));
          }
        })();
        busy = { id: '?', t0: t }; showBusy();
      }
    },
  };
}
