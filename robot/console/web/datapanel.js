// Right-rail data panel (redesigned 2026-11-10 after user feedback: list, trash and datasets were one long mixed
// list with inconsistent type and controls). Structure: three tabs (recordings / datasets / jobs); one page at a time - a
// list, or a detail page reached from it with "← back". Every list uses the same two-line row (title + right value,
// grey meta line), the same state tags, and three kinds of button (primary / secondary / text).
import { Playback, fmtDate, fmtClock } from './playback.js';

const $ = (s, r = document) => r.querySelector(s);
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  .then(async (r) => { const j = await r.json().catch(() => ({})); if (!r.ok || j.ok === false) throw new Error(j.error || r.statusText); return j; });
const get = (url) => fetch(url, { cache: 'no-store' }).then((r) => r.json());
const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const CAM = { head: '头部', left: '左腕', right: '右腕' };
const ARMS = { left: '左臂', right: '右臂', both: '双臂' };
const JOB = { running: ['进行中', 'accent'], done: ['完成', 'muted'], failed: ['失败', 'danger'], cancelled: ['已取消', 'muted'] };
const sessionLabel = (s) => { const m = /^(\d{4})(\d{2})(\d{2})_(.+)$/.exec(s); return m ? `${+m[2]}月${+m[3]}日 · ${m[4]}` : s; };
const epTitle = (e) => `#${String(e.episode).padStart(3, '0')} ${esc(e.scenario)}<span class="ver">v${e.version}</span>`;
const tags = (e) => [e.final && `<i class="tag ${e.final_conflict ? 'danger' : 'accent'}">${e.final_conflict ? '最终版本不唯一' : '最终'}</i>`,
  e.repeat_of_final && (e.repeat_of ? `<i class="tag">重复 v${e.repeat_of}</i>` : '<i class="tag danger">重复 · 未对应版本</i>'),
  e.substitutes_final && '<i class="tag accent">代替最终版本</i>',
  e.discarded && '<i class="tag danger">作废</i>',
  e.replay_source && `<i class="tag">${e.replay_source === 'reconstruction' ? '回放·重建' : '回放·原始'}</i>`,
  e.encoded && '<i class="tag accent">已编码</i>'].filter(Boolean).join('');

export function createDataPanel({ twin, send, host }) {
  const st = { tab: 'rec', page: null, episodes: [], free: null, trash: [], datasets: [], jobs: [], sel: new Set(), msg: '' };
  const playback = new Playback({ twin, onClose: () => { if (st.page?.type === 'episode') { st.page = null; render(); restoreScroll(); } } });
  let visible = false, timer = null;
  // list scroll position per tab, restored when coming back from a recording (user request 2026-12-04)
  const listScroll = {};
  const restoreScroll = () => { host.scrollTop = st.page ? 0 : (listScroll[st.tab] || 0); };

  // ---------------------------------------------------------------- data
  async function load(what = ['episodes', 'datasets', 'jobs']) {
    const jobs = [];
    if (what.includes('episodes')) jobs.push(get('/api/episodes').then((r) => { st.episodes = r.episodes; st.free = r.free_gb; }));
    if (what.includes('trash')) jobs.push(get('/api/trash').then((r) => { st.trash = r.episodes; }));
    if (what.includes('datasets')) jobs.push(get('/api/datasets').then((r) => { st.datasets = r.datasets; }));
    if (what.includes('jobs')) jobs.push(get('/api/jobs').then((r) => { st.jobs = r.jobs; }));
    await Promise.all(jobs);
  }
  function poll() {  // jobs while the panel is open: fast while something runs
    clearTimeout(timer);
    if (!visible) return;
    timer = setTimeout(async () => {
      const before = st.jobs.filter((j) => j.state === 'running').length;
      await load(['jobs']);
      const running = st.jobs.filter((j) => j.state === 'running').length;
      if (running !== before) await load(['datasets']);  // an export may have finished
      if (!isTyping()) render();
      poll();
    }, st.jobs.some((j) => j.state === 'running') ? 2000 : 8000);
  }
  const isTyping = () => host.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);

  // ---------------------------------------------------------------- navigation
  function go(page) {
    if (!st.page && page) listScroll[st.tab] = host.scrollTop;
    if (st.page?.type === 'episode' && page?.type !== 'episode') playback.close();
    st.page = page; st.msg = '';
    render();
    if (page?.type === 'episode') {
      const e = st.episodes.find((x) => x.id === page.id);
      if (e) playback.open(e).then((ok) => { const ph = $('#pb-videos', host); if (ok && ph) ph.replaceWith(playback.videoGrid()); if (ok) { renderMarks(); renderIntent(); } });
      if (e) renderEncoding(e);
      if (e && !e.replay_of) loadIntent(e.id);
    }
    restoreScroll();
  }
  function tab(t) { if (!st.page) listScroll[st.tab] = host.scrollTop; st.tab = t; go(null); }

  // ---------------------------------------------------------------- render
  function render() {
    const running = st.jobs.filter((j) => j.state === 'running').length;
    const tabs = `<nav class="dp-tabs">${[['rec', '录制'], ['ds', '数据集'], ['jobs', '任务']].map(([k, l]) =>
      `<button data-tab="${k}" class="${st.tab === k ? 'on' : ''}">${l}${k === 'jobs' && running ? `<i class="count">${running}</i>` : ''}</button>`).join('')}</nav>`;
    const p = st.page;
    let body;
    if (p?.type === 'episode') body = pageEpisode(st.episodes.find((x) => x.id === p.id));
    else if (p?.type === 'trash') body = pageTrash();
    else if (p?.type === 'export') body = pageExport();
    else if (p?.type === 'dataset') body = pageDataset(st.datasets.find((x) => x.name === p.name));
    else body = { rec: listEpisodes, ds: listDatasets, jobs: listJobs }[st.tab]();
    host.innerHTML = (p ? '' : tabs) + body;
    if (p?.type === 'episode' && playback.active) { $('#pb-videos', host).replaceWith(playback.videoGrid()); renderMarks(); }
    if (p?.type === 'episode') { const ce = st.episodes.find((x) => x.id === p.id); if (ce) renderEncoding(ce); renderIntent(); }
  }

  const back = (label) => `<button class="txt back" data-go="back">← ${label}</button>`;

  function listEpisodes() {
    const done = st.episodes.filter((e) => e.duration != null);
    const groups = {};
    for (const e of done) (groups[e.session] ||= []).push(e);
    const head = `<div class="dp-head"><span>${done.length} 条录制${st.free != null ? ` · 剩余 ${st.free} GB` : ''}</span>
      <button class="txt" data-go="trash">回收站</button></div>`;
    const sel = st.sel.size ? `<div class="selbar"><span>已选 ${st.sel.size} 条</span>
      <button class="btn main sm" data-go="export">导出为数据集</button><button class="txt" data-act="clearsel">取消</button></div>` : '';
    if (!done.length) return head + `<p class="empty">还没有录制。在左侧“录制”开始第一条。</p>`;
    return head + sel + Object.entries(groups).map(([s, eps]) => `<section class="dp-group">
      <div class="dp-label"><span>${esc(sessionLabel(s))}</span><button class="txt sm" data-all="${esc(s)}">全选</button></div>
      ${eps.map((e) => `<div class="row ${e.discarded ? 'dim' : ''}" data-ep="${esc(e.id)}">
        <button class="check ${st.sel.has(e.id) ? 'on' : ''}" data-check="${esc(e.id)}" aria-label="选择"></button>
        <div class="row-main"><div class="row-title">${epTitle(e)}${tags(e)}</div>
          <div class="row-meta">${fmtClock(e.t_start).slice(0, 5)}${e.style ? ` · 风格 ${esc(e.style)}` : ''} · ${e.cams.length} 路视频 · ${e.mb} MB</div>
          ${e.note ? `<div class="row-note">${esc(e.note)}</div>` : ''}</div>
        <div class="row-side">${mmss(e.duration)}</div>
      </div>`).join('')}</section>`).join('');
  }

  function pageEpisode(e) {
    if (!e) return back('录制') + `<p class="empty">这条录制已不存在。</p>`;
    return `${back('录制')}
      <div class="detail-head"><div class="detail-title">${epTitle(e)}${tags(e)}</div>
        <div class="row-meta">${fmtDate(e.t_start)} ${fmtClock(e.t_start)} – ${fmtClock(e.t_start + e.duration)} · ${e.duration.toFixed(1)} 秒</div>
        <div class="row-meta">${esc(sessionLabel(e.session))} · ${e.cams.length} 路视频 · ${e.mb} MB</div></div>
      <div id="pb-videos"></div>
      <div class="dp-label"><span>事后补标</span><span class="hint">←/→ 逐帧 · Shift 1 秒 · 点画面放大</span></div>
      <div class="pm-stack"><div id="post-marks"><p class="hint">加载中…</p></div>
        ${e.replay_of ? '' : `<div id="span-box" data-id="${esc(e.id)}"></div>`}</div>
      ${e.replay_of ? '' : `<div class="dp-label"><span>夹爪开合与本意</span><span class="hint">本意按参与者自述填写</span></div>
      <div id="intent-box" data-id="${esc(e.id)}"><p class="hint">加载中…</p></div>`}
      ${e.replay_of ? '' : `<div class="dp-label"><span>编码重建</span><span class="hint">Part B / C</span></div>
      <div id="enc-box" data-id="${esc(e.id)}"><p class="hint">加载中…</p></div>`}
      <div class="dp-label"><span>事件</span><span class="hint">点击跳转</span></div>
      <div id="ev-list"></div>
      <div class="dp-label"><span>标注</span>${e.edits ? `<span class="hint">已修改 ${e.edits} 次</span>` : ''}</div>
      <form class="form" data-form="episode">
        <label class="field"><span>参与者</span><input name="participant" value="${esc(e.participant)}"></label>
        <label class="field"><span>场景</span><input name="scenario" value="${esc(e.scenario)}"></label>
        <label class="field"><span>风格</span><input name="style" value="${esc(e.style)}" placeholder="可空"></label>
        <label class="field"><span>版本</span><input name="version" value="${esc(e.version)}" inputmode="numeric"></label>
        <div class="field"><span>标记</span><div class="toggles">
          <button type="button" class="toggle ${e.final ? 'on' : ''}" data-flag="final">最终版本</button>
          <button type="button" class="toggle ${e.repeat_of_final ? 'on' : ''}" data-flag="repeat_of_final">重复</button>
          <button type="button" class="toggle danger ${e.discarded ? 'on' : ''}" data-flag="discarded">作废</button></div></div>
        ${e.repeat_of_final ? `<label class="field"><span>重复的是</span><input name="repeat_of" value="${esc(e.repeat_of ?? '')}" inputmode="numeric" placeholder="被选中的版本号"></label>
        <div class="field"><span>例外</span><div class="toggles">
          <button type="button" class="toggle ${e.substitutes_final ? 'on' : ''}" data-flag="substitutes_final" title="仅当选中那一遍不能用（录制故障或未完成放置）时使用，理由里写明原因">代替最终版本</button></div></div>` : ''}
        <label class="field"><span>理由</span><input name="reason" value="${esc(e.reason)}" placeholder="修改 / 重录理由"></label>
        <label class="field tall"><span>备注</span><textarea name="note" rows="3">${esc(e.note)}</textarea></label>
        <div class="form-actions"><button type="submit" class="btn main">保存</button><span class="msg">${esc(st.msg)}</span>
          <button type="button" class="txt danger" data-act="trash" data-id="${esc(e.id)}">移到回收站</button></div>
      </form>`;
  }

  // ---------------------------------------------------------------- post-hoc marks (2026-11-11)
  // part-a-session-protocol: "receiver picks up the object" (接收方拿起物体) is marked afterwards on the third-person video. Marks live in the
  // episode's annotations.json (server keeps a log of every change); events.jsonl stays as recorded.
  const POST_KINDS = [{ kind: 'receiver_pickup', label: '接收方拿起物体', near: 'gripper_open', nearLabel: '跳到夹爪张开',
    hint: '在第三人称画面上停到接收方拿起物体的那一帧，再点“标记当前帧”' }];
  const SRC = { auto: '自动', researcher: '手动', post: '补标' };
  const fmt1 = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${(s % 60).toFixed(1).padStart(4, '0')}`;
  playback.onSeek = (t) => host.querySelectorAll('.mk-cur').forEach((x) => { x.textContent = fmt1(t); });
  // one card pattern for every post-hoc mark (2026-12-04, user: the three marks are parallel and should look it):
  // title + status tag / one muted line / optional body / one row of buttons (.btn sm; the main action on the right)
  const card = ({ title, tag = '', sub = '', body = '', actions = '', cls = '' }) => `<section class="pm-card ${cls}">
      <header class="pm-head"><span class="pm-title">${title}</span>${tag}</header>
      ${sub ? `<p class="pm-sub">${sub}</p>` : ''}${body}
      ${actions ? `<div class="pm-actions">${actions}</div>` : ''}</section>`;
  const cur = () => `<span class="mk-cur">${fmt1(playback.t)}</span>`;
  // ---------------------------------------------------------------- encoding (Part B / C, 2026-11-24)
  // encoding.py: phases + pauses (symbolic) and one DMP per phase (joint space); the robot can replay either the
  // original commands or the reconstruction built from the encoding alone, each recording itself for Part C.
  async function renderEncoding(e) {
    const box = $('#enc-box', host);
    if (!box || box.dataset.id !== e.id) return;
    if (e.encode_locked) {  // research line 11-25
      box.innerHTML = '<p class="hint">编码规则冻结之前，不对正式参与者的录制编码，也不显示重建结果（研究线 11-25）。现在只录制和补标。</p>';
      return;
    }
    let r = null;
    if (e.encoded) r = await fetch(`/data/${e.id}/encoding/report.json`, { cache: 'no-store' }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    if (!$('#enc-box', host) || $('#enc-box', host) !== box) return;
    const row = (k, a, b) => `<div class="evrow"><b>${k}</b><span>${a ?? '—'}</span><i class="tag">${b ?? '—'}</i></div>`;
    const o = r?.original, c = r?.reconstruction;
    box.innerHTML = `
      ${r ? `<p class="hint">基函数 ${r.basis} 个/段 · 手臂关节平均重建误差 ${r.rmse_arm_mean_deg}° · 左为原始，右为重建</p>
        ${row('总时长', `${o.total} s`, `${c.total} s`)}
        ${['Reach', 'Approach', 'Place', 'Retreat'].map((p) => row(p, `${o.phase_durations[p]} s`, `${c.phase_durations[p]} s`)).join('')}
        ${row('停顿', `${o.pauses} 次 ${o.pause_total} s`, `${c.pauses} 次 ${c.pause_total} s`)}
        ${row('路径', `${o.path_length_m} m`, `${c.path_length_m} m`)}
        ${row('最大高度', `${o.max_height_m} m`, `${c.max_height_m} m`)}
        ${r.edits?.length ? `<p class="hint">人工调整 ${r.edits.length} 次（见 encoding.json）</p>` : ''}`
        : `<p class="hint">${e.encoded ? '读取报告失败' : '还没有编码。生成后可在机器人上回放重建。'}</p>`}
      <div class="pm-actions">
        <button class="txt" data-enc="make">${e.encoded ? '重新生成编码' : '生成编码重建'}</button>
        <button class="txt" data-enc="original">回放原始指令并录制</button>
        <button class="btn sm main" data-enc="reconstruction" ${e.encoded ? '' : 'disabled'}>回放编码重建并录制</button>
      </div>
      <p class="hint">回放需要机器人处于“就绪”（已展开）状态；两种回放会各自生成一条带“回放”标签的录制。</p>`;
  }
  async function encAction(kind) {
    const e = st.episodes.find((x) => x.id === st.page?.id);
    if (!e) return;
    if (kind === 'make') {
      try { await post('/api/encode', { id: e.id }); await load(['jobs']); alert('已加入任务，完成后重新打开这条录制查看结果。'); }
      catch (err) { alert('失败：' + err.message); }
      return;
    }
    const what = kind === 'reconstruction' ? '编码重建' : '原始指令';
    if (e.repeat_of_final && !e.substitutes_final && !confirm('这是最终版本“重复的那一遍”。按研究线规定，它只做离线编码，不上真机、不进 Part C。\n仍要在机器人上回放吗？（例如只是测试）')) return;
    if (!confirm(`让机器人回放 #${e.episode} 的${what}并录制？\n机器人会先移到起始姿态，再按原速执行。请确认手臂周围没有人和障碍物。`)) return;
    send('replay', { episode: e.id, source: kind, record: true });
  }

  // ---------------------------------------------------------------- gripper cycles + intent (2026-11-24/25)
  // Research line: every close-open of the gripper is kept; the operational class comes from encoding.py
  // (encoding/cycles.json). Names (research line 2026-11-25): the pair that carries the object is "抓起 / 放下"
  // (grasp / release); every other close-open is "开合" (gripper cycle) with its phase, shown as "开合 · Place" -
  // no "有效抓取 / 尝试 / 重抓". The INTENT level is the participant's own account and starts EMPTY - never
  // pre-filled from the class. Spans live in annotations.json["segments"].
  const PH = { before: '开始前', after: '结束后' };
  const clsOf = (c) => ({ attempt: 'cycle', regrasp: 'cycle' }[c.class] || c.class);  // files written before 11-26
  // v3 (research line 2026-11-26): events by the object, each with its arm - "抓起 · 左", "换手 → 放下 · 右",
  // "开合 · Place · 左"
  const ARM_CN = { left: '左', right: '右' };
  const clsLabel = (c) => {
    const k = clsOf(c), a = ARM_CN[c.side] ? ` · ${ARM_CN[c.side]}` : '';
    if (k === 'grasp') return [`${c.release || c.side == null ? '抓起 / 放下' : '抓起'}${a}`, 'accent'];
    if (k === 'handover') return [`换手${c.release ? ' → 放下' : ''}${a}`, 'accent'];
    if (k === 'cycle') return [`开合 · ${PH[c.phase] || c.phase || '—'}${a}`, ''];
    if (k === 'pending') return [`待确认${a}`, 'danger'];
    return ['未分类', ''];
  };
  const LEVELS = [['', '本意未填'], ['intended', '有意'], ['probably', '可能有意'], ['unsure', '不确定'], ['unintended', '无意']];
  const intent = { id: null, cycles: null, error: null, segs: [], draft: {}, heads: null };
  // spans replaced when head annotations moved from raw movements to head events (2026-12-07) stay in the file only
  const live = (segs) => (segs || []).filter((s) => !s.superseded);
  // a span belongs to head movement h when stored with head = h.n, or (older spans) when it covers exactly that movement
  // matched by time only, so the link survives re-encoding (a trimmed start renumbers the movements); a span whose
  // movement no longer exists falls back to "其他时间段" and is not lost
  const headOf = (s, T0) => s.cycle == null && T0 != null ? (intent.heads || []).find((h) =>
    Math.abs(s.t0 - (T0 + h.t_start)) < 0.02 && Math.abs(s.t1 - (T0 + h.t_start + h.duration)) < 0.02)?.n : undefined;
  // levels pre-filled from the interview transcripts (2026-12-04, user decision) carry draft: true until the user
  // changes the level or writes the evidence - any save through the console drops the flag (server rebuilds the span)
  // the user does not want a confirmation step (an unchanged pre-filled level counts as accepted), so nothing is shown;
  // the flag stays in the data only, to report which levels were pre-filled and which were changed
  const draftTag = () => '';
  const whyCn = (w) => esc((w || '')
    .replace(/^held ([\d.]+) s but moved only (\d+) cm$/, '闭合 $1 s，但只移动 $2 cm，需人工确认')
    .replace(/^moved (\d+) cm in only ([\d.]+) s$/, '$2 s 内移动了 $1 cm，需人工确认')
    .replace(/^also meets both grasp thresholds$/, '也满足“抓起”的两个阈值，需人工确认')
    .replace(/^possible handover \(more than one candidate\)$/, '可能是换手（不止一个候选），需人工确认')
    .replace(/^closed and moving while the other arm carried the object$/, '另一只手运送物品时，这只手也闭合并移动，需人工确认')
    .replace(/^set by hand$/, '人工判定（理由见 encoding.json）').replace(/^chosen by hand$/, '人工选定（理由见 encoding.json）'));
  async function loadIntent(id) {
    const f = (n) => fetch(`/data/${id}/${n}`, { cache: 'no-store' }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    const [c, a, r] = await Promise.all([f('encoding/cycles.json'), f('annotations.json'), f('encoding/report.json')]);
    // head movements (2026-12-04, user: head details must not be missed) come from encoding.json, only when the
    // current encoding succeeded; numbered from 1 in time order
    const enc = c && c.ok ? await f('encoding/encoding.json') : null;
    // decisions kept while the encoding still fails (encoding.py, 2026-12-04): shown so they do not look ignored
    const pend = c && !c.ok ? await f('encoding/pending_edits.json') : null;
    // head EVENTS (head_events.py, 2026-12-07 rule): merged, thresholded, with the receiver zone; raw movements only
    // when no event file exists yet
    const hev = c && c.ok ? await f('encoding/head_events.json') : null;
    Object.assign(intent, { id, cycles: c ? c.cycles : null, error: c && !c.ok ? c.error : null, segs: live(a?.segments),
      edits: (c && c.ok && r?.edits) || [],
      heads: hev ? hev.events.map((e) => ({ ...e, duration: +(e.t_end - e.t_start).toFixed(3), pan_deg: e.excursion_pan_deg,
        tilt_deg: e.excursion_tilt_deg, events: true }))
        : enc?.head_moves ? enc.head_moves.map((h, i) => ({ ...h, n: i + 1 })) : null, pending: pend || [],
      // the demonstration as encoded (after any head / tail trim): spans wholly outside it are hidden (user, 12-07),
      // not deleted - they are not part of the demonstration
      bounds: enc?.events ? [enc.events.motion_start, enc.events.end] : null });
    renderIntent();
  }
  function renderIntent() {
    const box = $('#intent-box', host), sbox = $('#span-box', host);
    if (!box || intent.id !== box.dataset.id) return;
    const T0 = playback.active && playback.ep?.id === intent.id ? playback.t0 : null;
    const rel = (abs) => (T0 == null ? null : abs - T0);
    const lvlSel = (attrs, v) => `<select class="lvl ${v ? 'set' : ''}" ${attrs}>${LEVELS.map(([k, l]) => `<option value="${k}" ${k === (v || '') ? 'selected' : ''}>${l}</option>`).join('')}</select>`;
    const cyc = intent.cycles || [];
    const n = (k) => cyc.filter((c) => clsOf(c) === k).length;
    const byPhase = ['Reach', 'Approach', 'Place', 'Retreat'].map((p) => [p, cyc.filter((c) => clsOf(c) === 'cycle' && c.phase === p).length]).filter(([, k]) => k);
    const noGrasp = /^no single (effective grasp|grasp \/ release pair)/.test(intent.error || '');
    const locked = st.episodes.find((x) => x.id === intent.id)?.encode_locked;

    // ---- gripper cycles: one list, one row per close-open
    let html = '';
    if (!intent.cycles) html = `<p class="hint">${locked ? '编码规则冻结后，这里列出每次夹爪开合；现在可以先在“其他时间段”标注。' : '生成编码重建后，这里列出每次夹爪开合。'}</p>`;
    else {
      if (noGrasp) html += '<p class="pm-alert">找不到唯一的“抓起 / 放下”。请在下面选出运送物品的那一次（设为抓起，必要时再设放下），需写理由。</p>';
      else if (intent.error) html += `<p class="pm-alert">${/Approach -> Place/.test(intent.error)
        ? '编码未完成：物品没有进入放置区上方。请在“分界与首尾裁剪”中设置到达托盘上方的时刻。' : '编码未完成：' + esc(intent.error)}</p>`;
      if (intent.error && intent.pending?.length) {
        const nm = { grasp: '抓起', release: '放下', start: '开始', place: '到达托盘上方', end: '结束' };
        html += `<p class="pm-sub pend">已保存、等编码完成后生效的决定：${intent.pending.map((x) => Object.entries(x.what || {}).map(([k, v]) =>
          k[0] === 'c' && /^c\d+$/.test(k) ? `#${k.slice(1)} 判为开合` : `${nm[k] || k} ${['grasp', 'release'].includes(k) ? '#' + (+v) : v === 'auto' ? '恢复自动' : fmt1(+v)}`).join('、')).join('；')}</p>`;
      }
      const done = cyc.filter((c) => intent.segs.some((s) => s.cycle === c.n && s.level)).length;
      html += `<div class="cyc-sum">
        ${n('grasp') ? `<span>抓起 <b>${n('grasp')}</b></span>` : ''}${n('handover') ? `<span>换手 <b>${n('handover')}</b></span>` : ''}
        <span title="${byPhase.map(([p, k]) => `${p} ${k}`).join(' · ')}">开合 <b>${n('cycle')}</b></span>
        ${n('pending') ? `<span class="danger">待确认 <b>${n('pending')}</b></span>` : ''}
        <span class="cyc-prog">本意已填 ${done} / ${cyc.length}</span></div>`;
      html += `<section class="pm-card list">${cyc.map((c) => {
        const seg = intent.segs.find((s) => s.cycle === c.n);
        const [cl, tone] = clsLabel(c);
        const closed = c.open != null;
        const meta = closed ? `闭合 ${c.hold_s} s · 移动 ${Math.round(c.travel_m * 100)} cm` : '录制结束时仍闭合';
        const why = c.class === 'pending' || c.why === 'set by hand' || c.why === 'chosen by hand' ? whyCn(c.why) : '';
        const decide = (c.class === 'pending' || noGrasp) && closed;
        return `<div class="cyc-row ${c.class === 'pending' ? 'pending' : ''}">
          <div class="cyc-line"><button class="cyc-time" data-seek="${c.close}">${fmt1(c.close)}</button>
            <span class="cyc-n">#${c.n}</span><i class="tag ${tone}">${cl}</i>${draftTag(seg)}
            ${closed && c.class ? lvlSel(`data-cyc-level="${c.n}"`, seg?.level) : ''}</div>
          <div class="cyc-sub"><span class="cyc-meta">${meta}</span>
            ${closed && c.class ? `<input class="note" data-cyc-note="${c.n}" placeholder="依据：原话 / 段落号" value="${esc(seg?.note || '')}">` : ''}</div>
          ${why ? `<p class="cyc-why">${why}</p>` : ''}
          ${decide ? `<div class="pm-actions">${c.class === 'pending' ? `<button class="btn sm" data-cyc-set="${c.n}:cycle">判为开合</button>` : ''}
            <button class="btn sm" data-cyc-grasp="${c.n}">设为抓起</button><button class="btn sm" data-cyc-release="${c.n}">设为放下</button></div>` : ''}
        </div>`;
      }).join('')}</section>`;
    }
    // ---- head movements: one row each, like the cycles
    const heads = intent.heads || [];
    if (heads.length) {
      const hsegs = intent.segs.filter((s) => headOf(s, T0) != null);
      const hdone = heads.filter((h) => hsegs.some((s) => headOf(s, T0) === h.n && s.level)).length;
      const KIND = { receiver: ['转向接收方', 'accent'], still: ['手臂静止', 'accent'], back_to_work: ['回到操作', ''], other: ['其他', ''] };
      html += `<div class="cyc-sum"><span>头部事件 <b>${heads.length}</b></span>${heads[0]?.events ? `<span>转向接收方 <b>${heads.filter((h) => h.kind === 'receiver').length}</b></span>` : ''}<span>手臂静止时 <b>${heads.filter((h) => h.arms_still).length}</b></span>
        <span class="cyc-prog">本意已填 ${hdone} / ${heads.length}</span></div>
        <section class="pm-card list">${heads.map((h) => {
          const seg = hsegs.find((s) => headOf(s, T0) === h.n);
          return `<div class="cyc-row">
            <div class="cyc-line"><button class="cyc-time" data-seek="${h.t_start}">${fmt1(h.t_start)}</button>
              <span class="cyc-n">H${h.n}</span>${h.events
                ? `<i class="tag ${KIND[h.kind][1]}" title="${h.held_at_start ? '示范开始时头部已朝向接收方' : h.kind === 'back_to_work' ? '从平视低头回到操作区，不需标本意' : ''}">${PH[h.phase] || h.phase} · ${h.held_at_start ? '开头即朝向接收方' : KIND[h.kind][0]}${h.kind !== 'still' && h.arms_still ? ' · 手臂静止' : ''}</i>`
                : `<i class="tag ${h.arms_still ? 'accent' : ''}">头部 · ${PH[h.phase] || h.phase}${h.arms_still ? ' · 手臂静止' : ''}</i>`}
              ${draftTag(seg)}${T0 != null && (h.kind !== 'back_to_work' || seg) ? lvlSel(`data-head-level="${h.n}"`, seg?.level) : ''}</div>
            <div class="cyc-sub"><span class="cyc-meta">${h.duration} s · ${h.events ? `转动 水平 ${h.pan_deg}° · 俯仰 ${h.tilt_deg}°` : `水平 ${h.pan_deg > 0 ? '+' : ''}${h.pan_deg}° · 俯仰 ${h.tilt_deg > 0 ? '+' : ''}${h.tilt_deg}°`}</span>
              ${T0 != null ? `<input class="note" data-head-note="${h.n}" placeholder="依据：原话 / 段落号" value="${esc(seg?.note || '')}">` : ''}</div></div>`;
        }).join('')}</section>`;
    } else if (intent.cycles && intent.error) html += '<p class="hint">完成上面的判定、编码成功后，这里会列出头部动作。</p>';
    box.innerHTML = html;

    // ---- the two other post-hoc cards, parallel to "receiver picks up" (in #span-box under 事后补标)
    if (!sbox || sbox.dataset.id !== intent.id) return;
    const inside = (s) => !intent.bounds || T0 == null || (s.t1 > T0 + intent.bounds[0] && s.t0 < T0 + intent.bounds[1]);
    const free = intent.segs.filter((s) => s.cycle == null && headOf(s, T0) == null && inside(s));
    const d = intent.draft;
    const spanRows = free.map((s) => `<div class="cyc-row">
        <div class="cyc-line"><button class="cyc-time" data-seek="${rel(s.t0) ?? 0}">${rel(s.t0) != null ? `${fmt1(rel(s.t0))} – ${fmt1(rel(s.t1))}` : '时间段'}</button>
          ${lvlSel(`data-seg-level="${s.sid}"`, s.level)}</div>
        <div class="cyc-sub"><input class="note" data-seg-note="${s.sid}" placeholder="依据：原话 / 段落号" value="${esc(s.note || '')}">
          <button class="txt danger" data-seg-del="${s.sid}">删除</button></div></div>`).join('');
    let side = card({ title: '其他时间段', tag: free.length ? `<i class="tag accent">${free.length} 段</i>` : '<i class="tag">未标注</i>',
      sub: '不属于某次开合的片段，如抖动、蹭桌面。依次取起点、终点，再添加并选本意。',
      body: free.length ? `<div class="pm-list">${spanRows}</div>` : '',
      actions: `<button class="btn sm" data-seg-mark="a">起点 ${d.a != null ? fmt1(d.a) : '取当前帧'}</button>
        <button class="btn sm" data-seg-mark="b">终点 ${d.b != null ? fmt1(d.b) : '取当前帧'}</button>
        <button class="btn sm main push" data-seg-add ${d.a != null && d.b != null && T0 != null ? '' : 'disabled'}>添加</button>` });
    // phase boundary and head / tail trim (analysis-plan section 7: only the head and the tail, each with a reason)
    if (!locked && T0 != null) {
      const ed = intent.edits || [];
      // boundaries currently set by hand (later edits win; "auto" withdraws one) - each can be withdrawn
      const man = {};
      ed.forEach((x) => Object.entries(x.what || {}).forEach(([k, v]) => { if (['start', 'place', 'end'].includes(k)) { if (v === 'auto') delete man[k]; else man[k] = v; } }));
      const BN = { start: '开始', place: '到达托盘上方', end: '结束' };
      const autoBtns = Object.entries(man).map(([k, v]) => `<button class="txt sm" data-bound-auto="${k}">${BN[k]} ${fmt1(+v)} · 恢复自动</button>`).join('');
      side += card({ title: '分界与首尾裁剪',
        tag: ed.length ? `<i class="tag accent" title="${esc(ed.map((x) => `${Object.entries(x.what || {}).map(([k, v]) => `${k}=${v}`).join(', ')}：${x.why}`).join('\n'))}">人工调整 ${ed.length} 次</i>` : '<i class="tag">未调整</i>',
        sub: `取当前帧 ${cur()}，每次需写理由。只裁首尾，原始录制不变。`,
        actions: `<button class="btn sm" data-bound="start" title="当前帧之前不编码：标定、熟悉操作或参与者说不算的尝试">设为开始</button>
          <button class="btn sm" data-bound="place" title="物品到达托盘上方（Approach → Place）">到达托盘上方</button>
          <button class="btn sm" data-bound="end" title="当前帧之后不编码：动作完成后的多余部分">设为结束</button>
          ${autoBtns ? `<div class="pm-autos">${autoBtns}</div>` : ''}` });
    }
    sbox.innerHTML = side;
  }
  async function saveSeg(seg) {
    try {
      const r = await post('/api/episode/segment', { id: intent.id, action: 'set', seg });
      intent.segs = live(r.segments);
    } catch (err) { alert('保存失败：' + err.message); }
  }
  function cycSeg(nStr, patch) {
    const c = (intent.cycles || []).find((x) => x.n === +nStr);
    if (!c || !playback.active) return;
    const old = intent.segs.find((s) => s.cycle === c.n) || {};
    return saveSeg({ sid: old.sid, t0: playback.t0 + c.close, t1: playback.t0 + c.open, cycle: c.n,
      level: old.level || '', note: old.note || '', ...patch });
  }
  function headSeg(nStr, patch) {
    const h = (intent.heads || []).find((x) => x.n === +nStr);
    if (!h || !playback.active) return;
    const old = intent.segs.find((s) => headOf(s, playback.t0) === h.n) || {};
    return saveSeg({ sid: old.sid, t0: playback.t0 + h.t_start, t1: playback.t0 + h.t_start + h.duration, head: h.n,
      level: old.level || '', note: old.note || '', ...patch });
  }
  async function intentAction(t) {
    if (t.dataset.segMark) { intent.draft[t.dataset.segMark] = playback.t; return renderIntent(); }
    if (t.dataset.segAdd != null) {
      const { a, b } = intent.draft;
      await saveSeg({ t0: playback.t0 + Math.min(a, b), t1: playback.t0 + Math.max(a, b), level: '', note: '' });
      intent.draft = {}; return renderIntent();
    }
    if (t.dataset.segDel) {
      if (!confirm('删除这个时间段的标注？修改记录会保留。')) return;
      try { const r = await post('/api/episode/segment', { id: intent.id, action: 'delete', seg: { sid: t.dataset.segDel } }); intent.segs = live(r.segments); }
      catch (err) { alert('删除失败：' + err.message); }
      return renderIntent();
    }
    const decide = async (sets, what) => {
      const why = prompt(`${what}\n请写理由（会记入 encoding.json）：`);
      if (!why || !why.trim()) return;
      try { await post('/api/encode', { id: intent.id, sets, why }); await load(['jobs']); alert('已加入任务，完成后重新打开这条录制查看结果。'); }
      catch (err) { alert('失败：' + err.message); }
    };
    if (t.dataset.cycSet) { const [k, v] = t.dataset.cycSet.split(':'); return decide({ [`c${k}`]: v }, `把第 ${k} 次判为“开合”（不是运送物品的那一次）`); }
    if (t.dataset.cycGrasp) return decide({ grasp: t.dataset.cycGrasp }, `把第 ${t.dataset.cycGrasp} 次设为“抓起”（物品第一次被夹住并运送）`);
    if (t.dataset.cycRelease) return decide({ release: t.dataset.cycRelease }, `把第 ${t.dataset.cycRelease} 次的张开设为“放下”（物品最后一次在放置区内松开）`);
    if (t.dataset.boundAuto) {
      const k = t.dataset.boundAuto, nm = { start: '开始', place: '到达托盘上方', end: '结束' }[k];
      return decide({ [k]: 'auto' }, `撤销人工设定的“${nm}”，恢复程序自动识别（${k === 'place' ? '物品进入放置区上方' : k === 'start' ? '开始移动' : '回到休息姿态'}）`);
    }
    if (t.dataset.bound && playback.active) {
      const k = t.dataset.bound, v = Math.max(0, playback.t).toFixed(2);
      const what = { start: `把 ${fmt1(playback.t)} 设为动作开始，之前的部分不编码（只裁开头：标定、熟悉操作或参与者说不算的尝试）`,
        place: `把 ${fmt1(playback.t)} 设为“到达托盘上方”（Approach → Place 的分界）`,
        end: `把 ${fmt1(playback.t)} 设为动作结束，之后的部分不编码（只裁结尾：动作完成后的多余部分）` }[k];
      return decide({ [k]: v }, what);
    }
  }
  host.addEventListener('change', async (ev) => {
    const t = ev.target;
    if (t.dataset.cycLevel) { await cycSeg(t.dataset.cycLevel, { level: t.value }); renderIntent(); }
    else if (t.dataset.cycNote) await cycSeg(t.dataset.cycNote, { note: t.value });
    else if (t.dataset.headLevel) { await headSeg(t.dataset.headLevel, { level: t.value }); renderIntent(); }
    else if (t.dataset.headNote) await headSeg(t.dataset.headNote, { note: t.value });
    else if (t.dataset.segLevel || t.dataset.segNote) {
      const sid = t.dataset.segLevel || t.dataset.segNote, s = intent.segs.find((x) => x.sid === sid);
      if (s) { await saveSeg({ ...s, ...(t.dataset.segLevel ? { level: t.value } : { note: t.value }) }); if (t.dataset.segLevel) renderIntent(); }
    }
  });

  function renderMarks() {
    const pm = $('#post-marks', host), el = $('#ev-list', host);
    if (!pm || !playback.active || playback.ep?.id !== st.page?.id) return;
    const t0 = playback.t0, marks = playback.marks();
    pm.innerHTML = POST_KINDS.map((k) => {
      const m = (playback.annots || []).find((a) => a.kind === k.kind);
      const near = playback.events.find((e) => e.kind === k.near);
      return card({ title: k.label, tag: m ? '<i class="tag accent">已标注</i>' : '<i class="tag">未标注</i>',
        sub: m ? `已标在 <button class="cyc-time" data-seek="${m.t - t0}">${fmt1(m.t - t0)}</button> · ${fmtClock(m.t, true)}` : k.hint,
        actions: `${near ? `<button class="btn sm" data-seek="${near.t - t0}">${k.nearLabel}</button>` : ''}
          ${m ? `<button class="txt danger" data-mk-del="${k.kind}">删除</button>` : ''}
          <button class="btn sm main push" data-mk-set="${k.kind}">${m ? '改为当前帧' : '标记当前帧'} ${cur()}</button>` });
    }).join('');
    el.innerHTML = marks.length ? marks.map((e) => `<button class="evrow" data-seek="${e.t - t0}"><b>${fmt1(e.t - t0)}</b>
        <span>${esc(e.label || e.kind)}</span><i class="tag ${e.source === 'post' ? 'accent' : ''}">${SRC[e.source] || e.source}</i></button>`).join('')
      : '<p class="empty">这条录制没有事件。</p>';
  }
  async function annotate(action, kind) {
    const k = POST_KINDS.find((x) => x.kind === kind);
    if (action === 'delete' && !confirm(`删除“${k.label}”的补标？修改记录会保留。`)) return;
    try {
      const r = await post('/api/episode/annotate', { id: st.page.id, action, kind, label: k.label, t: playback.t0 + playback.t });
      playback.setAnnotations(r.events); renderMarks();
    } catch (err) { alert('保存失败：' + err.message); }
  }

  function pageTrash() {
    return `${back('录制')}<div class="detail-head"><div class="detail-title">回收站</div>
      <div class="row-meta">移到这里的录制可以恢复，不会自动清除。</div></div>` +
      (st.trash.length ? st.trash.map((e) => `<div class="row static">
        <div class="row-main"><div class="row-title">${epTitle(e)}</div>
          <div class="row-meta">${fmtDate(e.t_start).slice(5)} ${fmtClock(e.t_start).slice(0, 5)} · ${e.mb} MB</div></div>
        <div class="row-side"><button class="btn sm" data-act="restore" data-id="${esc(e.id)}">恢复</button></div></div>`).join('')
        : `<p class="empty">回收站是空的。</p>`);
  }

  function pageExport() {
    const eps = st.episodes.filter((e) => st.sel.has(e.id));
    const scen = [...new Set(eps.map((x) => x.scenario))].join('-').replace(/[^A-Za-z0-9_-]/g, '') || 'data';
    const today = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    return `${back('录制')}<div class="detail-head"><div class="detail-title">导出为训练数据集</div>
      <div class="row-meta">${eps.length} 条录制 · 存到机载端 ~/fmp_datasets/</div></div>
      <form class="form" data-form="export">
        <label class="field"><span>名称</span><input name="name" value="${esc(scen + '_' + today)}"></label>
        <div class="field"><span>手臂</span><div class="seg" data-seg="arms">${Object.entries(ARMS).map(([k, l], i) => `<button type="button" data-v="${k}" class="${i ? '' : 'on'}">${l}</button>`).join('')}</div></div>
        <div class="field"><span>相机</span><div class="toggles" data-multi="cams">${Object.entries(CAM).map(([k, l]) => `<button type="button" class="toggle on" data-v="${k}">${l}</button>`).join('')}</div></div>
        <div class="form-actions"><button type="submit" class="btn main">开始导出</button><span class="msg">${esc(st.msg)}</span></div>
      </form>
      <div class="dp-label"><span>包含</span></div>
      ${eps.map((e) => `<div class="row static"><div class="row-main"><div class="row-title">${epTitle(e)}${tags(e)}</div>
        <div class="row-meta">${esc(sessionLabel(e.session))} · ${fmtClock(e.t_start).slice(0, 5)}</div></div><div class="row-side">${mmss(e.duration)}</div></div>`).join('')}`;
  }

  function listDatasets() {
    if (!st.datasets.length) return `<p class="empty">还没有数据集。在“录制”里勾选几条，点“导出为数据集”。</p>`;
    return `<div class="dp-head"><span>${st.datasets.length} 个数据集 · ~/fmp_datasets</span></div>` + st.datasets.map((d) => `
      <div class="row" data-ds="${esc(d.name)}"><div class="row-main"><div class="row-title">${esc(d.name)}</div>
        <div class="row-meta">${d.episodes} 条 · ${ARMS[d.arms] || '—'} · ${(d.cams || []).map((c) => CAM[c] || c).join('、')}</div></div>
        <div class="row-side">${d.frames} 帧</div></div>`).join('');
  }

  function pageDataset(d) {
    if (!d) return back('数据集') + `<p class="empty">这个数据集已不存在。</p>`;
    const runs = st.jobs.filter((j) => j.kind === 'train' && j.dataset === d.name);
    const stamp = new Date().toISOString().slice(5, 16).replace(/[-T:]/g, '');
    const nCam = d.cams.length;
    return `${back('数据集')}<div class="detail-head"><div class="detail-title">${esc(d.name)}</div>
        <div class="row-meta">${d.episodes} 条 · ${d.frames} 帧 · ${d.fps} fps · ${ARMS[d.arms] || '—'}</div>
        <div class="row-meta">${d.created ? '导出于 ' + esc(d.created) : ''}</div></div>
      <div class="dp-label"><span>训练</span></div>
      <form class="form" data-form="train" data-ds="${esc(d.name)}">
        <label class="field"><span>名称</span><input name="name" value="${esc(d.name)}_act_${stamp}"></label>
        <div class="field"><span>步数</span><div class="seg" data-seg="steps"><button type="button" data-v="2000">试跑 2千</button><button type="button" data-v="20000" class="on">2万</button><button type="button" data-v="100000">10万</button></div></div>
        <div class="field"><span>相机</span><div class="toggles" data-multi="cams">${d.cams.map((c) => `<button type="button" class="toggle on" data-v="${c}">${CAM[c] || c}</button>`).join('')}</div></div>
        <div class="field"><span>批大小</span><div class="seg" data-seg="batch">${[4, 8, 16].map((b) => `<button type="button" data-v="${b}" class="${b === (nCam >= 3 ? 4 : 8) ? 'on' : ''}">${b}</button>`).join('')}</div></div>
        <p class="hint">显存 6 GB：三路相机用 4，一到两路可用 8。2万步约 2 小时，10万步约一晚；结束后自动离线检验。</p>
        <div class="form-actions"><button type="submit" class="btn main">开始训练</button><span class="msg">${esc(st.msg)}</span></div>
      </form>
      ${runs.length ? `<div class="dp-label"><span>这个数据集的训练</span></div>${runs.map(jobRow).join('')}` : ''}
      <div class="dp-label"><span>来源（${d.sources.length}）</span></div>
      ${d.sources.map((s) => `<div class="row static"><div class="row-main"><div class="row-meta mono">${esc(s)}</div></div></div>`).join('')}`;
  }

  function jobRow(j) {
    const p = j.progress;
    const pct = p && p.total ? Math.min(100, Math.round((p.done / p.total) * 100)) : 0;
    const [label, kind] = JOB[j.state] || [j.state, 'muted'];
    return `<div class="row static job"><div class="row-main">
        <div class="row-title">${esc(j.title)}<i class="tag ${kind}">${label}</i></div>
        ${j.state === 'running' ? `<div class="progress"><i style="width:${pct}%"></i></div>` : ''}
        <div class="row-meta">${new Date(j.start * 1000).toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })}${p && ['running', 'done'].includes(j.state) ? ` · ${p.done}/${p.total}` : ''}</div>
        ${j.state === 'failed' && j.tail?.length ? `<div class="row-note danger">${esc(j.tail[0]).slice(0, 140)}</div>` : ''}
        <div class="row-links">${j.kind === 'train' ? `<a class="txt sm" href="http://${location.hostname}:8090/?run=${encodeURIComponent(j.run || '')}">训练曲线</a>` : ''}
          ${j.state === 'running' ? `<button class="txt sm danger" data-act="cancel" data-id="${esc(j.id)}">取消</button>` : ''}</div>
      </div></div>`;
  }
  function listJobs() {
    return st.jobs.length ? `<div class="dp-head"><span>导出与训练</span></div>` + st.jobs.map(jobRow).join('')
      : `<p class="empty">还没有任务。</p>`;
  }

  // ---------------------------------------------------------------- interaction
  host.addEventListener('click', async (ev) => {
    const t = ev.target.closest('button, [data-ep], [data-ds], a');
    if (!t || !host.contains(t)) return;
    if (t.tagName === 'A') return;
    if (t.dataset.tab) return tab(t.dataset.tab);
    if (t.dataset.go === 'back') return go(null);
    if (t.dataset.go === 'trash') { await load(['trash']); return go({ type: 'trash' }); }
    if (t.dataset.go === 'export') return go({ type: 'export' });
    if (t.dataset.check) { ev.stopPropagation(); st.sel.has(t.dataset.check) ? st.sel.delete(t.dataset.check) : st.sel.add(t.dataset.check); return render(); }
    if (t.dataset.all) {
      const ids = st.episodes.filter((e) => e.session === t.dataset.all && !e.discarded && e.duration != null).map((e) => e.id);
      const every = ids.every((id) => st.sel.has(id));
      ids.forEach((id) => (every ? st.sel.delete(id) : st.sel.add(id)));
      return render();
    }
    if (t.dataset.act === 'clearsel') { st.sel.clear(); return render(); }
    if (t.dataset.seek != null) { playback.pause(); return playback.seek(+t.dataset.seek); }
    if (t.dataset.mkSet) return annotate('set', t.dataset.mkSet);
    if (t.dataset.mkDel) return annotate('delete', t.dataset.mkDel);
    if (t.dataset.enc) return encAction(t.dataset.enc);
    if (t.dataset.segMark || t.dataset.segAdd != null || t.dataset.segDel || t.dataset.cycSet || t.dataset.cycGrasp || t.dataset.cycRelease || t.dataset.bound || t.dataset.boundAuto) return intentAction(t);
    if (t.dataset.flag) return t.classList.toggle('on');
    if (t.dataset.v && t.parentElement.dataset.seg) { t.parentElement.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b === t)); return; }
    if (t.dataset.v && t.parentElement.dataset.multi) {
      t.classList.toggle('on');
      const f = t.closest('form');
      if (f?.dataset.form === 'train') {  // 2026-11-10: 3 cameras x batch 8 ran out of the 6 GB GPU memory
        const n = f.querySelectorAll('[data-multi="cams"] .on').length;
        f.querySelectorAll('[data-seg="batch"] button').forEach((b) => b.classList.toggle('on', b.dataset.v === (n >= 3 ? '4' : '8')));
      }
      return;
    }
    if (t.dataset.act === 'trash') {
      const e = st.episodes.find((x) => x.id === t.dataset.id);
      if (!confirm(`把 #${e.episode} ${e.scenario} v${e.version} 移到回收站？之后可以在回收站恢复。`)) return;
      try { await post('/api/episode/trash', { id: e.id }); st.sel.delete(e.id); await load(['episodes']); go(null); }
      catch (err) { st.msg = '失败：' + err.message; render(); }
      return;
    }
    if (t.dataset.act === 'restore') {
      try { await post('/api/trash/restore', { id: t.dataset.id }); await load(['episodes', 'trash']); render(); }
      catch (err) { alert('恢复失败：' + err.message); }
      return;
    }
    if (t.dataset.act === 'cancel') {
      if (!confirm('取消这个任务？导出到一半的数据集会被删除；训练停在当前进度。')) return;
      await post('/api/jobs/cancel', { id: t.dataset.id }).catch(() => {});
      await load(['jobs']); return render();
    }
    if (ev.target.closest('[data-ep]') && !t.dataset.check) return go({ type: 'episode', id: t.closest('[data-ep]').dataset.ep });
    if (ev.target.closest('[data-ds]') && t.dataset.ds && !t.closest('form')) return go({ type: 'dataset', name: t.dataset.ds });
  });

  host.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const f = ev.target, kind = f.dataset.form;
    const val = (n) => f.elements[n]?.value.trim();
    const seg = (n) => f.querySelector(`[data-seg="${n}"] .on`)?.dataset.v;
    const multi = (n) => [...f.querySelectorAll(`[data-multi="${n}"] .on`)].map((b) => b.dataset.v);
    try {
      if (kind === 'episode') {
        const changes = { participant: val('participant'), scenario: val('scenario'), style: val('style'),
          version: parseInt(val('version'), 10) || undefined, reason: f.elements.reason.value, note: f.elements.note.value,
          repeat_of: f.elements.repeat_of ? (parseInt(val('repeat_of'), 10) || undefined) : undefined };
        f.querySelectorAll('[data-flag]').forEach((b) => { changes[b.dataset.flag] = b.classList.contains('on'); });
        const r = await post('/api/episode/update', { id: st.page.id, changes });
        await load(['episodes']);
        st.msg = r.changed.length ? `已保存 ${r.changed.length} 项` : '没有改动';
        $('.msg', f).textContent = st.msg;
        const frag = document.createRange().createContextualFragment(pageEpisode(st.episodes.find((x) => x.id === st.page.id)));
        $('.detail-head', host).replaceWith($('.detail-head', frag));
      } else if (kind === 'export') {
        await post('/api/export', { name: val('name'), episodes: [...st.sel], arms: seg('arms'), cams: multi('cams') });
        st.sel.clear(); await load(['jobs']); st.tab = 'jobs'; go(null);
      } else if (kind === 'train') {
        await post('/api/train', { dataset: f.dataset.ds, name: val('name'), steps: +seg('steps'), batch: +seg('batch'), cams: multi('cams') });
        await load(['jobs']); st.tab = 'jobs'; go(null);
      }
      poll();
    } catch (err) {
      st.msg = err.message; const m = $('.msg', f); if (m) m.textContent = err.message;
    }
  });

  return {
    playback,
    async show(on) {
      visible = on;
      if (!on) { clearTimeout(timer); if (st.page?.type === 'episode') go(null); return; }
      await load(); render(); poll();
    },
    async episodesChanged() { if (visible) { await load(['episodes']); if (!isTyping() && st.page?.type !== 'episode') render(); } },
  };
}
