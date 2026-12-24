DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ST Rotator · 多 Key 轮换控制台</title>
<style>
  :root {
    --bg: #f2f6fa;
    --panel: #ffffff;
    --panel-2: #f7f9fc;
    --sidebar: #0b1729;
    --border: #e3eaf3;
    --border-strong: #d2ddea;
    --text: #102033;
    --text-soft: #33465e;
    --muted: #6f8198;
    --accent: #0e8f80;
    --accent-strong: #0a7065;
    --accent-soft: #e2f5f1;
    --green: #0e8a5e;
    --green-bg: #e4f6ed;
    --blue: #2563eb;
    --blue-bg: #e8f0ff;
    --amber: #a85a06;
    --amber-bg: #fff3dc;
    --red: #c13a32;
    --red-bg: #fdecea;
    --shadow: 0 1px 2px rgba(15, 23, 42, .04), 0 14px 34px -24px rgba(15, 23, 42, .28);
    --mono: ui-monospace, "SFMono-Regular", "Cascadia Mono", Consolas, "Liberation Mono", monospace;
    --sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #0a1220;
      --panel: #111b2d;
      --panel-2: #0d1727;
      --border: #21314a;
      --border-strong: #334864;
      --text: #eef4fb;
      --text-soft: #c7d4e4;
      --muted: #8fa2bb;
      --accent: #2dd4bf;
      --accent-strong: #5eead4;
      --accent-soft: #103431;
      --green: #34d399;
      --green-bg: #103127;
      --blue: #60a5fa;
      --blue-bg: #162b4c;
      --amber: #fbbf24;
      --amber-bg: #38290f;
      --red: #fb7185;
      --red-bg: #3b1a20;
      --shadow: 0 1px 2px rgba(0, 0, 0, .25), 0 18px 44px -28px rgba(0, 0, 0, .8);
    }
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin: 0; min-height: 100vh; color: var(--text);
    font-family: var(--sans); font-size: 13.5px; line-height: 1.55;
    -webkit-font-smoothing: antialiased;
    background-color: var(--bg);
    background-image:
      radial-gradient(900px 420px at 88% -120px, rgba(20, 184, 166, .10), transparent 65%),
      radial-gradient(760px 380px at -5% 105%, rgba(59, 130, 246, .07), transparent 70%);
    background-attachment: fixed;
  }
  [hidden] { display: none !important; }
  button, input, select { font-family: inherit; }
  button {
    display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    font-size: 12.5px; font-weight: 600; line-height: 1.3; white-space: nowrap;
    border: 1px solid var(--border-strong); background: var(--panel); color: var(--text-soft);
    padding: 8px 14px; border-radius: 10px; cursor: pointer;
    transition: border-color .15s, color .15s, background .15s, transform .15s, box-shadow .15s;
  }
  button:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
  button:active:not(:disabled) { transform: translateY(1px); }
  button:disabled { opacity: .45; cursor: not-allowed; }
  button:focus-visible, input:focus-visible, select:focus-visible {
    outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft);
  }
  button.primary {
    color: #fff; border-color: transparent;
    background: linear-gradient(135deg, var(--accent) 0%, var(--accent-strong) 100%);
    box-shadow: 0 10px 22px -14px rgba(14, 143, 128, .9);
  }
  @media (prefers-color-scheme: dark) {
    button.primary { color: #062c2a; }
  }
  button.primary:hover:not(:disabled) { color: #fff; filter: brightness(1.06); }
  @media (prefers-color-scheme: dark) {
    button.primary:hover:not(:disabled) { color: #062c2a; }
  }
  button.danger:hover:not(:disabled) { border-color: var(--red); color: var(--red); }
  button.tiny { padding: 5px 10px; font-size: 11.5px; border-radius: 8px; }
  .spacer { flex: 1; }
  .muted { color: var(--muted); }
  code {
    font-family: var(--mono); font-size: .92em; color: var(--accent-strong);
    background: var(--accent-soft); padding: 1px 5px; border-radius: 5px;
  }
  .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }

  /* ── 外壳：侧栏导航 + 主内容 ───────────────────────────── */
  .app { display: grid; grid-template-columns: 232px minmax(0, 1fr); min-height: 100vh; }
  .sidebar {
    position: sticky; top: 0; height: 100vh; z-index: 40;
    display: flex; flex-direction: column; overflow: hidden;
    padding: 24px 16px 18px; color: #dbe7f5;
    background:
      radial-gradient(260px 220px at 20% 0%, rgba(45, 212, 191, .16), transparent 72%),
      linear-gradient(180deg, #0b1729 0%, #0c1d33 55%, #0a1628 100%);
    border-right: 1px solid rgba(148, 163, 184, .10);
  }
  .brand { display: flex; align-items: center; gap: 11px; padding: 2px 6px; }
  .brand-mark {
    width: 38px; height: 38px; flex-shrink: 0; border-radius: 12px;
    display: grid; place-items: center; color: #062c2a;
    background: linear-gradient(140deg, #5eead4 0%, #2dd4bf 55%, #38bdf8 100%);
    box-shadow: 0 10px 26px -12px rgba(45, 212, 191, .75), inset 0 1px 0 rgba(255, 255, 255, .5);
  }
  .brand-mark svg { width: 21px; height: 21px; }
  .brand-name { font-size: 15px; font-weight: 750; letter-spacing: .25px; color: #f1f8ff; line-height: 1.25; }
  .brand-sub { margin-top: 2px; font-size: 11px; color: #7f95b0; letter-spacing: .2px; }

  .nav { display: flex; flex-direction: column; gap: 4px; margin-top: 30px; flex: 1; min-height: 0; }
  .nav-label { padding: 0 12px 8px; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; color: #5e7693; text-transform: uppercase; }
  .nav-item {
    position: relative; width: 100%; justify-content: flex-start; gap: 11px;
    padding: 10px 12px; border: 0; border-radius: 11px; background: transparent;
    color: #9eb0c7; font-size: 13px; font-weight: 550; text-align: left;
    transition: background .15s, color .15s;
  }
  .nav-item:hover:not(:disabled) { color: #f1f8ff; background: rgba(255, 255, 255, .055); transform: none; }
  .nav-item.active {
    color: #effffc;
    background: linear-gradient(90deg, rgba(45, 212, 191, .20) 0%, rgba(45, 212, 191, .045) 100%);
    box-shadow: inset 0 0 0 1px rgba(45, 212, 191, .22);
  }
  .nav-item.active::before {
    content: ""; position: absolute; left: -16px; top: 9px; bottom: 9px; width: 3px;
    border-radius: 0 3px 3px 0; background: #2dd4bf; box-shadow: 0 0 12px rgba(45, 212, 191, .7);
  }
  .nav-icon { width: 18px; height: 18px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; opacity: .9; }
  .nav-icon svg { width: 17px; height: 17px; }
  .nav-badge {
    margin-left: auto; padding: 1px 7px; border-radius: 20px; font-size: 10.5px; font-weight: 650;
    color: #a8bcd3; background: rgba(255, 255, 255, .075); font-variant-numeric: tabular-nums;
  }
  .nav-item.active .nav-badge { color: #8ff5e8; background: rgba(45, 212, 191, .17); }

  .sidebar-foot { margin-top: auto; padding-top: 14px; border-top: 1px solid rgba(255, 255, 255, .075); }
  .side-status {
    display: flex; align-items: flex-start; gap: 10px; padding: 11px 11px 10px;
    border-radius: 12px; background: rgba(255, 255, 255, .045); border: 1px solid rgba(255, 255, 255, .06);
  }
  .side-status .dot { margin-top: 5px; }
  .side-status strong { display: block; color: #e9f5ff; font-size: 12px; font-weight: 600; }
  .side-small { margin-top: 2px; color: #8196b0; font-size: 10.5px; line-height: 1.5; word-break: break-all; }
  .side-version { padding: 10px 4px 0; color: #5e7693; font-size: 10.5px; letter-spacing: .25px; }
  .dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; background: #64748b; }
  .dot.on { background: #34d399; box-shadow: 0 0 0 3px rgba(52, 211, 153, .16); }
  .dot.paused { background: #fbbf24; box-shadow: 0 0 0 3px rgba(251, 191, 36, .16); }
  .dot.error { background: #fb7185; box-shadow: 0 0 0 3px rgba(251, 113, 133, .18); }

  .main { min-width: 0; width: 100%; max-width: 1540px; margin: 0 auto; padding: 28px 30px 52px; }
  .topbar { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; margin-bottom: 22px; }
  .topbar h1 { margin: 0; font-size: 24px; line-height: 1.2; font-weight: 750; letter-spacing: -.35px; }
  .topbar p { margin: 6px 0 0; color: var(--muted); font-size: 12.5px; }
  .topbar-actions { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }

  /* ── 视图与卡片 ──────────────────────────────────────── */
  .view { animation: rise .2s ease-out; }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }
  .grid { display: grid; gap: 16px; align-items: start; }
  .overview-grid { grid-template-columns: minmax(0, 1.65fr) minmax(280px, .75fr); }
  .access-grid { grid-template-columns: minmax(0, 1.25fr) minmax(330px, .95fr); }
  .runtime-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stack { display: flex; flex-direction: column; gap: 16px; min-width: 0; }

  .card {
    min-width: 0; padding: 20px 22px; border-radius: 18px;
    background: var(--panel); border: 1px solid var(--border); box-shadow: var(--shadow);
  }
  .card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; margin-bottom: 16px; }
  .card-head > div:first-child { min-width: 0; }
  .card h2 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 14.5px; font-weight: 700; letter-spacing: -.1px; color: var(--text); }
  .card-sub { margin: 4px 0 0; color: var(--muted); font-size: 11.5px; line-height: 1.6; }
  .card-actions { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; justify-content: flex-end; flex-shrink: 0; }
  .card-foot { margin-top: 10px; color: var(--muted); font-size: 11px; word-break: break-all; }
  .section-title { margin: 0 0 12px; font-size: 12px; font-weight: 700; color: var(--text-soft); letter-spacing: .1px; }
  .divider { height: 1px; background: var(--border); border: 0; margin: 18px 0; }

  /* ── KPI ────────────────────────────────────────────── */
  .kpis { grid-template-columns: repeat(auto-fit, minmax(142px, 1fr)); margin-bottom: 16px; gap: 13px; }
  .card.kpi { padding: 15px 15px 13px; min-height: 118px; border-radius: 16px; display: flex; flex-direction: column; overflow: hidden; }
  .kpi-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
  .kpi .label { color: var(--muted); font-size: 11.5px; font-weight: 600; letter-spacing: .15px; white-space: nowrap; }
  .kpi-icon {
    width: 28px; height: 28px; border-radius: 9px; display: inline-flex; align-items: center; justify-content: center;
    color: var(--muted); background: var(--panel-2); flex-shrink: 0;
  }
  .kpi-icon svg { width: 15px; height: 15px; }
  .kpi .value { color: var(--text); font-size: 25px; font-weight: 750; line-height: 1.15; letter-spacing: -.55px; font-variant-numeric: tabular-nums; }
  .kpi .value small { font-size: 12px; color: var(--muted); font-weight: 400; margin-left: 3px; }
  .kpi .value.green { color: var(--green); }
  .kpi .value.blue { color: var(--blue); }
  .kpi .value.amber { color: var(--amber); }
  .kpi .value.red { color: var(--red); }
  .kpi .kpi-sub { margin-top: 5px; color: var(--muted); font-size: 11px; line-height: 1.45; }
  .kpi.tone-green .kpi-icon { color: var(--green); background: var(--green-bg); }
  .kpi.tone-blue .kpi-icon { color: var(--blue); background: var(--blue-bg); }
  .kpi.tone-amber .kpi-icon { color: var(--amber); background: var(--amber-bg); }
  .kpi.tone-red .kpi-icon { color: var(--red); background: var(--red-bg); }
  .kpi.tone-accent .kpi-icon { color: var(--accent); background: var(--accent-soft); }
  .kpi-spark { margin-top: auto; padding-top: 6px; height: 29px; }
  svg.spark { display: block; width: 100%; height: 28px; }

  /* ── 快捷入口 / 引导 ────────────────────────────────── */
  .quick-list { display: flex; flex-direction: column; gap: 8px; }
  .quick-item {
    width: 100%; justify-content: flex-start; gap: 12px; padding: 11px 12px; text-align: left;
    border: 1px solid var(--border); border-radius: 12px; background: var(--panel-2); color: var(--text);
  }
  .quick-item:hover:not(:disabled) { border-color: var(--accent); background: var(--accent-soft); color: var(--text); transform: translateY(-1px); }
  .quick-icon {
    width: 34px; height: 34px; flex-shrink: 0; border-radius: 10px; display: grid; place-items: center;
    color: var(--accent); background: var(--accent-soft);
  }
  .quick-icon svg { width: 17px; height: 17px; }
  .quick-copy b { display: block; font-size: 12.5px; font-weight: 650; color: var(--text); }
  .quick-copy span { display: block; margin-top: 1px; font-size: 11px; font-weight: 400; color: var(--muted); }
  .tip-box {
    margin-top: 16px; padding: 12px 13px; border-radius: 12px; border: 1px dashed var(--border-strong);
    background: transparent; color: var(--muted); font-size: 11.5px; line-height: 1.7;
  }
  .tip-box b { color: var(--text-soft); }

  /* ── 表格 ───────────────────────────────────────────── */
  .table-scroll { overflow-x: auto; margin: 0 -3px; padding: 0 3px; }
  #pool { overflow-x: auto; }
  #pool table { min-width: 900px; }
  #sk-table-sec { overflow-x: auto; }
  #sk-table-sec table { min-width: 1120px; }
  #sk-history { overflow-x: auto; }
  #sk-history table { min-width: 880px; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th {
    text-align: left; padding: 9px 10px; color: var(--muted); font-size: 10.5px; font-weight: 700;
    text-transform: uppercase; letter-spacing: .55px; border-bottom: 1px solid var(--border); white-space: nowrap;
  }
  td { padding: 11px 10px; border-bottom: 1px solid var(--border); vertical-align: middle; color: var(--text-soft); }
  tr:last-child td { border-bottom: none; }
  tr:hover td { background: color-mix(in srgb, var(--panel-2) 80%, transparent); }
  td.mono, .mono { font-family: var(--mono); font-size: 11.5px; }
  td.num { text-align: right; font-variant-numeric: tabular-nums; }
  th.num { text-align: right; }
  .key-chip {
    display: inline-block; padding: 2px 7px; border-radius: 6px; background: var(--panel-2);
    border: 1px solid var(--border); color: var(--muted); font-family: var(--mono); font-size: 11px; white-space: nowrap;
  }
  .account-name { font-weight: 600; color: var(--text); }
  .metric-chip { font-family: var(--mono); font-size: 11px; color: var(--text-soft); }
  .row-actions { display: inline-flex; gap: 6px; justify-content: flex-end; }
  .empty { padding: 28px 16px; text-align: center; color: var(--muted); font-size: 12.5px; }

  .pill { display: inline-flex; align-items: center; gap: 6px; padding: 3px 9px; border-radius: 999px; font-size: 10.5px; font-weight: 700; white-space: nowrap; line-height: 1.5; }
  .pill::before { content: ""; width: 5px; height: 5px; border-radius: 50%; background: currentColor; opacity: .9; }
  .pill.healthy { background: var(--green-bg); color: var(--green); }
  .pill.inflight { background: var(--blue-bg); color: var(--blue); }
  .pill.cooldown { background: var(--amber-bg); color: var(--amber); }
  .pill.invalid { background: var(--red-bg); color: var(--red); }
  .pill.neutral { background: var(--accent-soft); color: var(--accent); }

  /* ── 表单 ───────────────────────────────────────────── */
  input, select {
    width: 100%; color: var(--text); background: var(--panel);
    border: 1px solid var(--border-strong); border-radius: 10px; padding: 9px 11px;
    font-size: 12.5px; transition: border-color .15s, box-shadow .15s;
  }
  input::placeholder { color: var(--muted); opacity: .72; }
  input:hover, select:hover { border-color: var(--muted); }
  input:focus, select:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
  input.mono { font-family: var(--mono); font-size: 11.5px; }
  input:disabled { opacity: .45; cursor: not-allowed; background: var(--panel-2); }
  label.field { display: flex; flex-direction: column; gap: 6px; min-width: 0; margin: 0; }
  label.field > span { color: var(--text-soft); font-size: 11.5px; font-weight: 600; line-height: 1.45; }
  .form-grid { display: grid; gap: 14px; align-items: end; }
  .form-grid.two-col { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .form-grid .wide { grid-column: 1 / -1; }
  .form-grid .grow { min-width: 0; }
  .form-hint { margin: 12px 0 0; color: var(--muted); font-size: 11.5px; line-height: 1.7; }
  .add-grid { grid-template-columns: minmax(240px, 1fr) 170px 118px auto; }
  .subkey-create-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; margin-bottom: 14px; }
  .row { display: flex; align-items: flex-end; gap: 10px; }
  .row > * { min-width: 0; }
  .row .grow { flex: 1; }
  .button-row { display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }

  /* ── 接入信息 / 模型 ────────────────────────────────── */
  #gateway { display: grid; grid-template-columns: 1fr; }
  .kv { display: grid; grid-template-columns: 128px minmax(0, 1fr); align-items: baseline; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--border); }
  .kv > .k { color: var(--muted); font-size: 11.5px; font-weight: 550; }
  .kv > .v { color: var(--text-soft); font-family: var(--mono); font-size: 11px; white-space: nowrap; overflow-x: auto; overflow-y: hidden; scrollbar-width: thin; }
  pre {
    margin: 0; padding: 16px 18px; overflow: auto; max-height: 390px;
    color: #dbe7f5; background: #0a1526; border: 1px solid rgba(148, 163, 184, .18); border-radius: 12px;
    font-family: var(--mono); font-size: 11.5px; line-height: 1.7;
  }
  .tabs {
    display: flex; gap: 3px; width: max-content; max-width: 100%; overflow-x: auto;
    margin: 14px 0 10px; padding: 4px; border-radius: 11px; background: var(--panel-2); border: 1px solid var(--border);
  }
  .tabs button { border: 0; background: transparent; color: var(--muted); padding: 6px 11px; border-radius: 8px; font-size: 11.5px; font-weight: 600; white-space: nowrap; }
  .tabs button:hover:not(:disabled) { color: var(--text); background: var(--panel); transform: none; box-shadow: none; }
  .tabs button.active { color: var(--accent); background: var(--panel); box-shadow: 0 1px 4px rgba(15, 23, 42, .10); }
  .model-meta { min-height: 18px; color: var(--muted); font-size: 11.5px; line-height: 1.65; margin: 8px 0 4px; }
  .model-count { min-height: 18px; color: var(--muted); font-size: 11px; line-height: 1.65; margin-bottom: 12px; }
  .badge { display: inline-block; padding: 1px 6px; border-radius: 5px; font-size: 10px; background: var(--accent-soft); color: var(--accent); margin-right: 4px; }
  .full-btn { width: 100%; padding: 9px 14px; }
  .field-label { display: block; margin: 0 0 7px; color: var(--text-soft); font-size: 11.5px; font-weight: 600; line-height: 1.5; }

  /* 可用模型下拉多选 */
  .avail-pick { position: relative; }
  .avail-trigger {
    display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%;
    padding: 8px 10px; text-align: left; cursor: pointer; font-size: 12px; font-weight: 500;
    color: var(--text); background: var(--panel); border: 1px solid var(--border-strong); border-radius: 10px;
  }
  .avail-trigger:hover { border-color: var(--accent); color: var(--text); }
  .avail-trigger .caret { color: var(--muted); font-size: 10px; transition: transform .15s; }
  .avail-pick.open .avail-trigger .caret { transform: rotate(180deg); }
  .avail-trigger-label { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; min-width: 0; overflow: hidden; white-space: nowrap; }
  .avail-chip {
    display: inline-block; max-width: 220px; overflow: hidden; text-overflow: ellipsis;
    padding: 2px 8px; border-radius: 999px; font-family: var(--mono); font-size: 10.5px;
    background: var(--accent-soft); color: var(--accent); white-space: nowrap;
  }
  .avail-drop {
    position: absolute; z-index: 60; top: calc(100% + 6px); left: 0; right: 0;
    padding: 9px; background: var(--panel); border: 1px solid var(--border-strong); border-radius: 12px;
    box-shadow: 0 18px 40px -12px rgba(2, 12, 27, .35);
  }
  .avail-list { max-height: 210px; overflow-y: auto; margin-top: 7px; }
  .avail-item { display: flex; align-items: center; gap: 8px; padding: 6px 7px; border-radius: 7px; cursor: pointer; font-family: var(--mono); font-size: 11.5px; color: var(--text-soft); }
  .avail-item:hover { background: var(--accent-soft); }
  .avail-item input { width: auto; margin: 0; flex-shrink: 0; accent-color: var(--accent); }
  .avail-item.sel { color: var(--accent); }
  .avail-foot { display: flex; align-items: center; gap: 7px; margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--border); }

  /* ── 日志终端 ───────────────────────────────────────── */
  .log-card #logbox {
    height: 388px; overflow-y: auto; padding: 12px 14px; border-radius: 12px;
    color: #cbd5e1; background: #081120; border: 1px solid rgba(148, 163, 184, .15);
    font-family: var(--mono); font-size: 11.5px; line-height: 1.75;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, .035);
  }
  #logbox div { white-space: pre-wrap; word-break: break-word; }
  #logbox .warn { color: #fbbf24; }
  #logbox .err { color: #fb7185; }
  #logbox .ok { color: #5eead4; }
  #logbox .dim { color: #7c8ca3; }
  #logbox .lg-time { color: #64748b; margin-right: 9px; cursor: default; font-variant-numeric: tabular-nums; }
  #logbox:empty::before { content: "等待日志…"; color: #64748b; }

  /* ── 提示 / 空态 / 浮层 ─────────────────────────────── */
  .banner {
    display: none; align-items: center; gap: 10px; margin-bottom: 16px; padding: 10px 14px;
    color: var(--amber); background: var(--amber-bg); border: 1px solid color-mix(in srgb, var(--amber) 45%, transparent);
    border-radius: 12px; font-size: 12px; line-height: 1.6;
  }
  .banner.show { display: flex; }
  .banner input { max-width: 260px; background: var(--panel); color: var(--text); }
  .notice {
    margin-bottom: 12px; padding: 10px 14px; color: var(--amber); background: var(--amber-bg);
    border: 1px solid color-mix(in srgb, var(--amber) 42%, transparent); border-radius: 12px; font-size: 12px; line-height: 1.7;
  }
  .subkey-intro { margin: 0 0 14px; color: var(--muted); font-size: 11.5px; line-height: 1.75; }
  .subkey-intro b { color: var(--text-soft); font-weight: 650; }
  #sk-create { display: none; padding: 14px; margin-bottom: 14px; border: 1px solid var(--border); border-radius: 13px; background: var(--panel-2); }
  #sk-hist-bar .row { margin-top: 12px !important; align-items: center !important; }
  #sk-hist-bar .muted { margin: 0 8px !important; font-size: 11.5px; }
  .runtime-save {
    display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-top: 16px; padding: 15px 20px;
    border-radius: 16px; background: var(--panel); border: 1px solid var(--border); box-shadow: var(--shadow);
  }
  .runtime-save strong { display: block; font-size: 12.5px; color: var(--text); }
  .runtime-save span { display: block; margin-top: 2px; color: var(--muted); font-size: 11.5px; }
  .toast { position: fixed; right: 22px; bottom: 22px; z-index: 80; display: flex; flex-direction: column; gap: 8px; align-items: flex-end; }
  .toast div {
    max-width: 390px; padding: 10px 14px; border-radius: 11px; font-size: 12px; color: #eef6ff;
    background: #0d1b2f; border: 1px solid rgba(148, 163, 184, .22); border-left: 3px solid #2dd4bf;
    box-shadow: 0 16px 36px -12px rgba(2, 12, 27, .55); animation: pop .18s ease-out;
  }
  .toast div.err { border-left-color: #fb7185; }
  .toast div.ok { border-left-color: #34d399; }
  @keyframes pop { from { opacity: 0; transform: translateY(6px); } }
  .spin { display: inline-block; animation: rot .9s linear infinite; }
  @keyframes rot { to { transform: rotate(360deg); } }

  /* ── 响应式 ─────────────────────────────────────────── */
  @media (max-width: 1180px) {
    .overview-grid, .access-grid { grid-template-columns: 1fr; }
    .runtime-grid { grid-template-columns: 1fr; }
  }
  @media (max-width: 900px) {
    .app { display: block; }
    .sidebar {
      position: sticky; top: 0; height: auto; width: 100%; flex-direction: row; align-items: center; gap: 12px;
      padding: 11px 14px; overflow-x: auto; border-right: 0; border-bottom: 1px solid rgba(148, 163, 184, .14);
    }
    .brand { padding: 0; gap: 8px; flex-shrink: 0; }
    .brand-mark { width: 32px; height: 32px; border-radius: 10px; }
    .brand-mark svg { width: 18px; height: 18px; }
    .brand-name { font-size: 13px; }
    .brand-sub, .nav-label, .sidebar-foot { display: none; }
    .nav { flex-direction: row; margin: 0; flex: 1; gap: 3px; overflow-x: auto; min-width: 0; }
    .nav-item { width: auto; padding: 8px 10px; font-size: 12px; white-space: nowrap; }
    .nav-item.active::before { display: none; }
    .nav-badge { margin-left: 0; }
    .main { padding: 20px 16px 42px; }
    .topbar { flex-direction: column; gap: 12px; }
    .topbar h1 { font-size: 22px; }
    .topbar-actions { align-self: flex-start; }
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .form-grid.two-col, .add-grid, .subkey-create-grid { grid-template-columns: 1fr; }
    .form-grid .wide { grid-column: auto; }
    .add-grid button, .subkey-create-grid button { width: 100%; }
    .runtime-save { flex-direction: column; align-items: stretch; }
  }
  @media (max-width: 580px) {
    .kpis { gap: 10px; }
    .card { padding: 16px; border-radius: 16px; }
    .kpi { min-height: 108px; padding: 13px; }
    .kpi .value { font-size: 22px; }
    .card-head { flex-direction: column; gap: 10px; }
    .card-actions { justify-content: flex-start; }
    #gateway { grid-template-columns: 1fr; }
    .kv { grid-template-columns: 104px minmax(0, 1fr); }
    .kv > .v { white-space: normal; word-break: break-all; overflow: visible; }
    .log-card #logbox { height: 300px; }
    .banner { flex-wrap: wrap; }
  }
</style>
</head>
<body>
<div class="app">
  <aside class="sidebar">
    <div class="brand">
      <div class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
          <path d="M4 7h11a3 3 0 0 1 3 3v1"/><path d="m15 8 3 3 3-3"/><path d="M20 17H9a3 3 0 0 1-3-3v-1"/><path d="m9 16-3-3-3 3"/>
        </svg>
      </div>
      <div>
        <div class="brand-name">ST Rotator</div>
        <div class="brand-sub">多 Key 轮换网关</div>
      </div>
    </div>

    <nav class="nav" id="nav" aria-label="控制台导航">
      <div class="nav-label">Workspace</div>
      <button type="button" class="nav-item active" data-view="overview" aria-current="page">
        <span class="nav-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/></svg></span>
        <span>概览</span>
      </button>
      <button type="button" class="nav-item" data-view="access">
        <span class="nav-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.1 1.1"/><path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1.1-1.1"/></svg></span>
        <span>接入与模型</span>
      </button>
      <button type="button" class="nav-item" data-view="keys">
        <span class="nav-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/><path d="m11 12 8-8"/><path d="m16 7 2.5 2.5"/><path d="m14 9 2 2"/></svg></span>
        <span>Key 池</span>
        <span class="nav-badge" id="nav-pool-count">0</span>
      </button>
      <button type="button" class="nav-item" data-view="users">
        <span class="nav-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg></span>
        <span>用户与用量</span>
      </button>
      <button type="button" class="nav-item" data-view="runtime">
        <span class="nav-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/><path d="M20 21v-5"/><path d="M20 12V3"/><path d="M2 14h4"/><path d="M10 8h4"/><path d="M18 16h4"/></svg></span>
        <span>运行参数</span>
      </button>
    </nav>

    <div class="sidebar-foot">
      <div class="side-status">
        <span class="dot on" id="side-dot"></span>
        <div>
          <strong id="side-status-text">正在连接…</strong>
          <div class="side-small" id="side-listen">—</div>
        </div>
      </div>
      <div class="side-version" id="side-version">ST Rotator</div>
    </div>
  </aside>

  <main class="main">
    <header class="topbar">
      <div>
        <h1 id="page-title">概览</h1>
        <p id="page-desc">实时查看 Key 池健康度、限速状态与网关日志。</p>
      </div>
      <div class="topbar-actions">
        <button type="button" id="btn-pause">暂停接入</button>
        <button type="button" id="btn-refresh">刷新</button>
      </div>
    </header>
    <span id="subline" class="sr-only"></span>

    <div class="banner" id="authbar">
      <span>该网关启用了本地鉴权，请输入访问 Token：</span>
      <input id="token-input" class="mono" type="password" placeholder="Bearer Token">
      <button class="primary tiny" id="btn-token">确认</button>
    </div>

    <!-- 概览 -->
    <section class="view" id="view-overview" data-view="overview">
      <div class="grid kpis" id="kpis"></div>
      <div class="grid overview-grid">
        <div class="card log-card">
          <div class="card-head">
            <div>
              <h2>实时日志</h2>
              <p class="card-sub">轮换、限流、冷却与错误动态，实时滚动。</p>
            </div>
            <div class="card-actions">
              <button class="tiny" id="btn-autoscroll">自动滚动：开</button>
              <button class="tiny" id="btn-clearlog">清屏</button>
            </div>
          </div>
          <div id="logbox"></div>
          <div class="card-foot" id="logfile"></div>
        </div>

        <div class="stack">
          <div class="card">
            <div class="card-head">
              <div>
                <h2>快捷操作</h2>
                <p class="card-sub">常用配置入口，一步直达。</p>
              </div>
            </div>
            <div class="quick-list">
              <button type="button" class="quick-item" data-goto="access">
                <span class="quick-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.1 1.1"/><path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1.1-1.1"/></svg></span>
                <span class="quick-copy"><b>接入上层应用</b><span>复制 OpenAI / Anthropic 配置片段</span></span>
              </button>
              <button type="button" class="quick-item" data-goto="keys">
                <span class="quick-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/><path d="m11 12 8-8"/><path d="m16 7 2.5 2.5"/></svg></span>
                <span class="quick-copy"><b>管理 Key 池</b><span>添加凭据、查看冷却与 429 统计</span></span>
              </button>
              <button type="button" class="quick-item" data-goto="users">
                <span class="quick-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/></svg></span>
                <span class="quick-copy"><b>签发用户 Key</b><span>按用户隔离凭据并审计 token 用量</span></span>
              </button>
              <button type="button" class="quick-item" data-goto="runtime">
                <span class="quick-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/><path d="M20 21v-5"/><path d="M20 12V3"/><path d="M2 14h4"/><path d="M10 8h4"/><path d="M18 16h4"/></svg></span>
                <span class="quick-copy"><b>调整运行参数</b><span>调度策略、限速与重试退避</span></span>
              </button>
            </div>
            <div class="tip-box"><b>提示：</b>429 已按 RPS / TPM 分型处理。Key 池中的模型级冷却只影响当前模型，其它模型仍可继续路由。</div>
          </div>
        </div>
      </div>
    </section>

    <!-- 接入与模型 -->
    <section class="view" id="view-access" data-view="access" hidden>
      <div class="grid access-grid">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>网关接入信息</h2>
              <p class="card-sub">OpenAI 兼容与 Anthropic Messages 两条链路共用同一个 Key 池。</p>
            </div>
            <div class="card-actions"><button class="tiny" id="btn-copy-base">复制地址</button></div>
          </div>
          <div id="gateway"></div>
          <div class="tabs" id="snippet-tabs"></div>
          <pre id="snippet"></pre>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <h2>默认模型</h2>
              <p class="card-sub">请求未携带 model 时使用这里的默认值。</p>
            </div>
            <div class="card-actions"><button class="tiny" id="btn-models">刷新清单</button></div>
          </div>
          <label class="field">
            <span>当前生效模型</span>
            <select id="model-select"></select>
          </label>
          <div id="model-meta" class="model-meta"></div>
          <div id="model-count" class="model-count"></div>
          <button class="primary full-btn" id="btn-apply-model">应用为默认模型</button>

          <hr class="divider">
          <label class="field">
            <span>可用模型白名单</span>
          </label>
          <div class="avail-pick" id="avail-pick">
            <button type="button" class="avail-trigger" id="avail-trigger">
              <span class="avail-trigger-label" id="avail-trigger-label">全部（不限）</span>
              <span class="caret">▾</span>
            </button>
            <div class="avail-drop" id="avail-drop" hidden>
              <input id="avail-search" type="text" placeholder="筛选模型…" autocomplete="off">
              <div class="avail-list" id="avail-list"></div>
              <div class="avail-foot">
                <span class="muted" id="avail-count" style="flex:1;font-size:11px"></span>
                <button class="tiny" id="btn-avail-all" type="button">全选</button>
                <button class="tiny" id="btn-avail-none" type="button">清空</button>
              </div>
            </div>
          </div>
          <p class="form-hint" style="margin-top:8px">留空 = 全部可用；选择后只有勾选的模型能被调用，清单外的请求会被网关直接拦截。</p>
          <button class="primary full-btn" id="btn-apply-available" style="margin-top:10px">应用可用模型</button>
          <p class="form-hint">模型名以「刷新清单」拉到的最新上游清单为准；未选中的模型不会出现在清单中，点名调用返回 400。</p>
        </div>
      </div>
    </section>

    <!-- Key 池 -->
    <section class="view" id="view-keys" data-view="keys" hidden>
      <div class="card">
        <div class="card-head">
          <div>
            <h2>Key 池</h2>
            <p class="card-sub">实时状态、模型级冷却与调用统计。同账号 Key 共享配额。</p>
          </div>
          <div class="card-actions"><span class="muted" id="pool-note" style="font-size:11.5px"></span></div>
        </div>
        <div id="pool"></div>
      </div>

      <div class="card" style="margin-top:16px">
        <div class="card-head">
          <div>
            <h2>添加 Key</h2>
            <p class="card-sub">支持一次粘贴多把，逗号、分号、换行或空格分隔。</p>
          </div>
        </div>
        <div class="form-grid add-grid">
          <label class="field grow">
            <span>API Key</span>
            <input id="new-key" class="mono" placeholder="sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" autocomplete="off">
          </label>
          <label class="field">
            <span>归属账号</span>
            <input id="new-account" placeholder="留空自动命名">
          </label>
          <label class="field">
            <span>并发上限</span>
            <input id="new-concurrency" type="number" min="1" max="256" value="16">
          </label>
          <button class="primary" id="btn-add">添加</button>
        </div>
        <p class="form-hint">添加前会逐把校验凭据，失败的直接拒收，不污染池子；成功后立即写入配置并参与轮换。</p>
      </div>
    </section>

    <!-- 用户与用量 -->
    <section class="view" id="view-users" data-view="users" hidden>
      <div class="card">
        <div class="card-head">
          <div>
            <h2>用户</h2>
            <p class="card-sub">签发只能调用 API 的对外凭据，按用户独立统计与审计。</p>
          </div>
          <div class="card-actions"><span class="muted" id="sk-note" style="font-size:11.5px"></span></div>
        </div>
        <div id="sk-state"></div>
        <div id="sk-create">
          <div class="form-grid subkey-create-grid">
            <label class="field grow">
              <span>名称（必填，1-64 字符）</span>
              <input id="sk-name" class="mono" placeholder="例如：WorkBuddy-前端" autocomplete="off">
            </label>
            <label class="field grow">
              <span>备注（可选）</span>
              <input id="sk-note-input" placeholder="给谁用、什么时候发的">
            </label>
            <button class="primary" id="btn-sk-create">签发用户 Key</button>
          </div>
        </div>
        <p class="subkey-intro">用户 Key <b>只能调用 API（/v1/*）与健康检查，永远无法访问本管理页面</b>，也无法查看或改动 Key 池与配置。每次调用按用户 Key 独立累计输入 / 输出 token、缓存命中与成功失败；已停用的用户 Key 立即失效，完整密钥只在签发时显示一次。</p>
        <div id="sk-table-sec"></div>
      </div>

      <div class="card" style="margin-top:16px">
        <div class="card-head">
          <div>
            <h2>用户用量明细</h2>
            <p class="card-sub">分页显示，每页 10 条，最新在前。</p>
          </div>
        </div>
        <div id="sk-history"></div>
        <div id="sk-hist-bar"></div>
      </div>
    </section>

    <!-- 运行参数 -->
    <section class="view" id="view-runtime" data-view="runtime" hidden>
      <div class="grid runtime-grid">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>调度与限速</h2>
              <p class="card-sub">决定请求如何分配到账号，以及全局主动限速方式。</p>
            </div>
          </div>
          <div class="form-grid two-col">
            <label class="field grow wide">
              <span>调度策略</span>
              <select id="opt-strategy">
                <option value="adaptive">adaptive · 自适应（避开限流路径，按在途分散）</option>
                <option value="round_robin">round_robin · 轮转</option>
                <option value="least_inflight">least_inflight · 最少在途</option>
                <option value="least_recent">least_recent · 最久未用</option>
                <option value="weighted">weighted · 加权随机</option>
              </select>
            </label>
            <label class="field">
              <span>全局限速模式</span>
              <select id="opt-rate-mode">
                <option value="adaptive">adaptive · AIMD</option>
                <option value="fixed">fixed · 固定</option>
                <option value="off">off · 不限速</option>
              </select>
            </label>
            <label class="field">
              <span>目标 QPS</span>
              <input id="opt-qps" type="number" step="0.05" min="0.01">
            </label>
            <label class="field">
              <span>单请求等待预算（秒，0 = 不限）</span>
              <input id="opt-wait" type="number" step="5" min="0">
            </label>
            <label class="field">
              <span>最大重试次数</span>
              <input id="opt-attempts" type="number" min="1" max="50">
            </label>
          </div>
          <p class="form-hint">AIMD 模式下「目标 QPS」是起始速率，会随成功与未知 429 在上下界之间收敛。RPS 与模型级 TPM 429 由 Key 池局部处理，不会拖慢全局速率。</p>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <h2>重试与退避</h2>
              <p class="card-sub">控制单请求内多次上游尝试之间的等待节奏。</p>
            </div>
          </div>
          <div class="form-grid two-col">
            <label class="field grow wide">
              <span>重试退避模式</span>
              <select id="opt-backoff-mode">
                <option value="exponential">exponential · 指数（0.5s 起翻倍，8s 封顶）</option>
                <option value="fixed">fixed · 固定（每次都等同样久）</option>
              </select>
            </label>
            <label class="field">
              <span>固定退避秒数</span>
              <input id="opt-fixed-backoff" type="number" step="0.5" min="0" max="600">
            </label>
          </div>
          <p class="form-hint">固定模式只在 backoff_mode=fixed 时生效；指数模式按 retry_backoff 起翻倍并以 max_retry_backoff 封顶。两种模式都会叠加随机抖动，避免并发同时苏醒。</p>
        </div>
      </div>

      <div class="runtime-save">
        <div>
          <strong>修改即时生效并写入配置文件</strong>
          <span>无需重启网关；重新调整限速参数会从新的起始速率开始探测。</span>
        </div>
        <button class="primary" id="btn-apply-options">保存并应用</button>
      </div>
    </section>
  </main>
</div>
<div class="toast" id="toast"></div>

<script>
"use strict";

var S = {
  token: localStorage.getItem("st_rotator_token") || localStorage.getItem("sn_rotator_token") || "",
  cursor: 0,
  autoscroll: true,
  tab: "python",
  view: localStorage.getItem("st_rotator_view") || "overview",
  models: [],
  timerState: null,
  timerLog: null
};

/* 窗口是带 #token=xxx 打开的（fragment 不会发给服务端，也不进 Referer）。
   读出来存进 localStorage，然后立刻从地址栏抹掉，避免残留在可见 URL 里。 */
(function readTokenFromHash() {
  var match = /(?:^|[#&])token=([^&]+)/.exec(location.hash || "");
  if (!match) return;
  try {
    S.token = decodeURIComponent(match[1]);
    localStorage.setItem("st_rotator_token", S.token);
  } catch (err) { /* 非法编码，忽略 */ }
  history.replaceState(null, "", location.pathname + location.search);
})();

/* ------------------------------------------------------------------ 工具 */

function $(id) { return document.getElementById(id); }

function esc(text) {
  return String(text == null ? "" : text)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(message, kind) {
  var box = $("toast");
  var item = document.createElement("div");
  item.className = kind || "";
  item.textContent = message;
  box.appendChild(item);
  setTimeout(function () { item.remove(); }, kind === "err" ? 6000 : 3200);
}

function fmtInt(n) { return Number(n || 0).toLocaleString("en-US"); }

function fmtDuration(seconds) {
  seconds = Math.max(0, Math.floor(seconds || 0));
  var d = Math.floor(seconds / 86400), h = Math.floor(seconds % 86400 / 3600);
  var m = Math.floor(seconds % 3600 / 60), s = seconds % 60;
  if (d) return d + "天" + h + "小时";
  if (h) return h + "小时" + m + "分";
  if (m) return m + "分" + s + "秒";
  return s + "秒";
}

function fmtCtx(n) {
  if (!n) return "";
  if (n >= 1048576) return Math.round(n / 1048576 * 10) / 10 + "M";
  if (n >= 1024) return Math.round(n / 1024) + "K";
  return String(n);
}

/* ------------------------------------------------------------------ 请求 */

async function api(path, options) {
  options = options || {};
  var headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
  if (S.token) headers["Authorization"] = "Bearer " + S.token;
  var response;
  try {
    response = await fetch(path, Object.assign({}, options, { headers: headers }));
  } catch (err) {
    throw new Error("网关无响应：" + err.message);
  }
  if (response.status === 401) {
    $("authbar").classList.add("show");
    throw new Error("需要 Token 才能访问控制台接口");
  }
  var data = {};
  try { data = await response.json(); } catch (err) { /* 空响应体 */ }
  if (!response.ok) {
    var detail = (data && data.error && (data.error.message || data.error)) || ("HTTP " + response.status);
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

/* ------------------------------------------------------------------ 渲染 */

var KPI_ICONS = {
  key: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/><path d="m11 12 8-8"/><path d="m16 7 2.5 2.5"/></svg>',
  activity: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l2.5-7 4.5 14 2.5-7H21"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 6v6c0 4.5 3.4 7.7 8 9 4.6-1.3 8-4.5 8-9V6l-8-3Z"/><path d="m9 9 6 6"/><path d="m15 9-6 6"/></svg>',
  zap: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/></svg>',
  bars: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 20v-6"/><path d="M12 20V5"/><path d="M19 20v-9"/></svg>',
  timer: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 1.5"/><path d="M9 2h6"/></svg>'
};

function renderKpis(state) {
  var s = state.summary || {};
  var rate = state.rate_control || {};
  var m = state.metrics || {};
  var rateText, rateClass = "", rateSub = "";
  if (rate.mode === "adaptive") {
    rateText = (rate.rate || 0).toFixed(2);
    rateSub = "区间 " + rate.min_rate + "~" + rate.max_rate;
    if (rate.penalties > rate.raises * 1.6 && rate.penalties > 3) rateClass = "amber";
    else if (rate.penalties === 0) rateClass = "green";
  } else if (rate.mode === "fixed") {
    rateText = (rate.rate || 0).toFixed(2); rateSub = "固定速率";
  } else {
    rateText = "关"; rateSub = "不限速";
  }
  var attempts = m.upstream_attempts || 0;
  var amp = m.client_requests ? (attempts / m.client_requests) : 0;
  var ampText = "上游尝试 " + fmtInt(attempts) + " 次";
  if (amp > 1.05) ampText += "（放大 " + amp.toFixed(2) + "×）";
  var inflight = s.status_inflight != null ? s.status_inflight : s.inflight;
  var cards = [
    {metric: "healthy", label: "可用 Key", value: fmtInt(s.healthy), valueClass: "green", tone: "green", icon: "key", sub: "共 " + fmtInt(s.total) + " 把"},
    {metric: "inflight", label: "在途中", value: fmtInt(inflight), valueClass: inflight ? "blue" : "", tone: inflight ? "blue" : "", icon: "activity", sub: "已占用、请求未返回"},
    {metric: "cooldown", label: "冷却中", value: fmtInt(s.cooldown), valueClass: s.cooldown ? "amber" : "", tone: s.cooldown ? "amber" : "", icon: "clock", sub: "等待恢复"},
    {metric: "invalid", label: "已失效", value: fmtInt(s.invalid), valueClass: s.invalid ? "red" : "", tone: s.invalid ? "red" : "", icon: "shield", sub: "401/403 已隔离"},
    {metric: "rate", label: "当前限速", value: rateText, valueClass: rateClass, tone: rateClass === "amber" ? "amber" : "accent", icon: "zap", sub: rateSub + " req/s"},
    {metric: "served", label: "已服务请求", value: fmtInt(m.client_requests), valueClass: "", tone: "accent", icon: "bars", sub: ampText},
    {metric: "uptime", label: "运行时长", value: fmtDuration(m.uptime_seconds), valueClass: "", tone: "accent", icon: "timer", sub: m.stream_requests ? "其中流式 " + fmtInt(m.stream_requests) : "进程已启动"}
  ];
  $("kpis").innerHTML = cards.map(function (c) {
    return '<div class="card kpi ' + (c.tone ? "tone-" + c.tone : "") + '" data-metric="' + c.metric + '">' +
      '<div class="kpi-top"><span class="label">' + esc(c.label) + '</span>' +
      '<span class="kpi-icon" aria-hidden="true">' + (KPI_ICONS[c.icon] || "") + '</span></div>' +
      '<div class="value ' + c.valueClass + '">' + esc(c.value) + '</div>' +
      '<div class="kpi-sub">' + esc(c.sub) + '</div></div>';
  }).join("");
  if (rate.mode === "adaptive") renderSpark(rate);
}

function renderSpark(rate) {
  var history = (rate.history || []).filter(function (p) { return p && p.length === 2; });
  // 曲线挂在"当前限速"卡片底部（用 data-metric 定位，避免卡片顺序调整后错位）
  var host = $("kpis").querySelector('[data-metric="rate"]');
  if (!host || history.length < 2) return;
  var rates = history.map(function (p) { return p[1]; });
  var lo = Math.min.apply(null, rates), hi = Math.max.apply(null, rates);
  if (hi - lo < 1e-6) { hi = lo + 0.01; }
  var w = 100, h = 30;
  var points = history.map(function (p, i) {
    var x = i / (history.length - 1) * w;
    var y = h - (p[1] - lo) / (hi - lo) * (h - 4) - 2;
    return x.toFixed(2) + "," + y.toFixed(2);
  }).join(" ");
  var svg = '<svg class="spark" viewBox="0 0 100 30" preserveAspectRatio="none" ' +
    'title="AIMD 速率轨迹（' + history.length + ' 次调整）">' +
    '<polyline fill="none" stroke="var(--accent)" stroke-width="1.2" ' +
    'vector-effect="non-scaling-stroke" points="' + points + '"></polyline></svg>';
  var node = host.querySelector(".kpi-spark");
  if (!node) {
    node = document.createElement("div");
    node.className = "kpi-spark";
    host.appendChild(node);
  }
  node.innerHTML = svg;
}

function renderGateway(state) {
  var g = state.gateway || {};
  var tokenText = g.token ? g.token : "未设置（本机任意进程都可调用）";
  var rows = [
    ["Base URL", g.base_url],
    ["对话端点", g.chat_endpoint],
    ["Anthropic Base URL", g.anthropic_base_url],
    ["Anthropic 端点", g.anthropic_messages_endpoint],
    ["API Key", tokenText],
    ["上游", g.upstream],
    ["健康检查", g.health_endpoint],
    ["运行统计", g.stats_endpoint]
  ];
  $("gateway").innerHTML = rows.map(function (r) {
    return '<div class="kv"><span class="k">' + esc(r[0]) + '</span>' +
      '<span class="v grow">' + esc(r[1] || "") + '</span></div>';
  }).join("");
  renderSnippet(g);
}

function renderSnippetTabs() {
  var tabs = [["python", "Python (OpenAI SDK)"], ["curl", "cURL"], ["node", "Node.js"],
              ["anthropic", "Anthropic / Claude"], ["generic", "通用 Agent 配置"]];
  $("snippet-tabs").innerHTML = tabs.map(function (t) {
    return '<button data-tab="' + t[0] + '" class="' + (S.tab === t[0] ? "active" : "") + '">' + esc(t[1]) + '</button>';
  }).join("");
  Array.prototype.forEach.call($("snippet-tabs").children, function (button) {
    button.onclick = function () { S.tab = button.dataset.tab; renderSnippetTabs(); renderSnippet(lastGateway); };
  });
}

var lastGateway = {};

function renderSnippet(g) {
  if (g) lastGateway = g;
  g = lastGateway || {};
  var base = g.base_url || "http://127.0.0.1:8080/v1";
  var anthropicBase = g.anthropic_base_url || (base.replace(/\/v1$/, "") + "/anthropic");
  var token = g.token || "sk-local-any";
  var model = g.model || "deepseek-flash";
  var text;
  if (S.tab === "anthropic") {
    text = '# Claude Code / Anthropic SDK 等客户端\n' +
      'ANTHROPIC_BASE_URL : ' + anthropicBase + '\n' +
      'ANTHROPIC_API_KEY  : ' + token + '   # 网关本地 Token，不是商汤 Key\n' +
      'model              : ' + model + '\n' +
      'stream             : 支持（thinking / tool_use 事件原样透传）\n\n' +
      'from anthropic import Anthropic\n\n' +
      'client = Anthropic(\n' +
      '    base_url="' + anthropicBase + '",\n' +
      '    api_key="' + token + '",   # 网关本地鉴权，非商汤 Key\n' +
      ')\n\n' +
      'msg = client.messages.create(\n' +
      '    model="' + model + '",\n' +
      '    max_tokens=1024,          # 推理模型的 thinking 也吃这个预算，别给小\n' +
      '    messages=[{"role": "user", "content": "你好"}],\n' +
      ')\n' +
      'print(msg.content)\n\n' +
      '# 说明\n' +
      '#   - 这是独立前缀，和上面的 OpenAI 兼容 /v1 互不影响\n' +
      '#   - x-api-key 与 Authorization: Bearer 两种认证头都接受\n' +
      '#   - Key 轮换 / 429 消化 / 冷却都在网关内完成，上层无感知';
  } else if (S.tab === "curl") {
    text = 'curl ' + base + '/chat/completions \\\n' +
      '  -H "Content-Type: application/json" \\\n' +
      '  -H "Authorization: Bearer ' + token + '" \\\n' +
      '  -d \'{\n' +
      '    "model": "' + model + '",\n' +
      '    "messages": [{"role": "user", "content": "你好"}],\n' +
      '    "stream": false\n' +
      '  }\'';
  } else if (S.tab === "node") {
    text = 'import OpenAI from "openai";\n\n' +
      'const client = new OpenAI({\n' +
      '  baseURL: "' + base + '",\n' +
      '  apiKey: "' + token + '",   // 网关本地鉴权，非商汤 Key\n' +
      '});\n\n' +
      'const stream = await client.chat.completions.create({\n' +
      '  model: "' + model + '",\n' +
      '  messages: [{ role: "user", content: "你好" }],\n' +
      '  stream: true,\n' +
      '});\n' +
      'for await (const chunk of stream) {\n' +
      '  process.stdout.write(chunk.choices[0]?.delta?.content ?? "");\n' +
      '}';
  } else if (S.tab === "generic") {
    text = '# 通用配置（WorkBuddy / Dify / Cherry Studio / LobeChat / Claude Code …）\n\n' +
      '# —— OpenAI 兼容（多数上层应用）——\n' +
      'base_url : ' + base + '\n' +
      'api_key  : ' + token + '\n' +
      'model    : ' + model + '\n' +
      'stream   : 支持（含 tool_calls 透传）\n\n' +
      '# —— Anthropic Messages（Claude Code 等 Anthropic 生态）——\n' +
      'ANTHROPIC_BASE_URL : ' + anthropicBase + '\n' +
      'ANTHROPIC_API_KEY  : ' + token + '\n' +
      'model              : ' + model + '\n' +
      'stream             : 支持（thinking / tool_use 事件透传）\n\n' +
      '# 说明\n' +
      '#   - api_key 一律填上面这个本地 Token，不是商汤的 sk- Key\n' +
      '#   - 两条链路共用一个 Key 池：商汤的多把 Key 由网关内部轮换，上层无感知\n' +
      '#   - 429 / 冷却 / 坏 Key 隔离都在网关内消化';
  } else {
    text = 'from openai import OpenAI\n\n' +
      'client = OpenAI(\n' +
      '    base_url="' + base + '",\n' +
      '    api_key="' + token + '",   # 网关本地鉴权，非商汤 Key\n' +
      ')\n\n' +
      'stream = client.chat.completions.create(\n' +
      '    model="' + model + '",\n' +
      '    messages=[{"role": "user", "content": "你好"}],\n' +
      '    stream=True,\n' +
      ')\n' +
      'for chunk in stream:\n' +
      '    delta = chunk.choices[0].delta.content\n' +
      '    if delta:\n' +
      '        print(delta, end="", flush=True)';
  }
  $("snippet").textContent = text;
}

function renderModels(state) {
  var catalog = state.models || {};
  S.models = catalog.models || [];
  var select = $("model-select");
  var current = state.default_model;
  var options = S.models.map(function (m) { return m.id; });
  if (current && options.indexOf(current) === -1) options.unshift(current);
  if (!options.length) options = [current].filter(Boolean);
  select.innerHTML = options.map(function (id) {
    return '<option value="' + esc(id) + '"' + (id === current ? " selected" : "") + '>' + esc(id) + '</option>';
  }).join("") || '<option value="">（无可用模型）</option>';
  select.dataset.current = current || "";

  // 可用模型：下拉多选。勾选状态保存在 availSelected（周期刷新不打断用户操作）；
  // 下拉可选项必须是「完整上游清单」，不能只用 S.models——后端返回的 models 已按
  // 白名单过滤过，只用它会导致保存白名单后，未选中的模型从下拉里消失、想再勾选
  // 也无从下手。catalog.blocked 就是本次被白名单拦下的模型名，并回来即完整清单。
  // 已保存白名单里不在最新清单的模型保留为历史项，方便取消勾选。
  availIds = S.models.map(function (m) { return m.id; });
  (catalog.blocked || []).forEach(function (id) {
    if (availIds.indexOf(id) === -1) availIds.push(id);
  });
  (state.available_models || []).forEach(function (id) {
    if (availIds.indexOf(id) === -1) availIds.push(id);
  });
  if (availSelected === null || !availDirty) {
    availSelected = (state.available_models || []).slice();
  }
  renderAvail();

  // 注意：详情写在 #model-meta，条数写在 #model-count。两者必须分开——
  // 早先共用一个元素时，"共 N 个模型"会把模型详情覆盖掉，详情永远看不见。
  var count = $("model-count");
  if (catalog.error) {
    count.innerHTML = '<span style="color:var(--red)">拉取模型清单失败：' + esc(catalog.error) + '</span>';
  } else if (!S.models.length) {
    count.textContent = "暂无清单，点「刷新清单」从上游拉取。";
  } else {
    var blocked = catalog.blocked || [];
    // 条数用「白名单内 + 被拦截」= 完整上游清单，否则白名单生效时这里只报放行数，
    // 与下方下拉的「共 N 个模型」对不上。
    var parts = ["共 " + (S.models.length + blocked.length) + " 个模型" + (catalog.cached ? "（缓存）" : "（刚拉取）")];
    if (catalog.restricted) {
      parts.push("已启用可用模型白名单，拦截 " + blocked.length + " 个不可用模型"
        + (blocked.length ? "：" + blocked.join("、") : ""));
    }
    count.textContent = parts.join("，");
  }
  updateModelMeta();
}

function updateModelMeta() {
  var id = $("model-select").value;
  var found = S.models.filter(function (m) { return m.id === id; })[0];
  var node = $("model-meta");
  if (!found) { node.innerHTML = ""; return; }
  var bits = [];
  if (found.context_length) bits.push("上下文 " + fmtCtx(found.context_length));
  if (found.max_output_length) bits.push("最大输出 " + fmtCtx(found.max_output_length));
  if ((found.input_modalities || []).length) {
    bits.push("输入 " + found.input_modalities.join("+") + " → 输出 " + (found.output_modalities || []).join("+"));
  }
  var badges = (found.features || []).map(function (f) { return '<span class="badge">' + esc(f) + '</span>'; }).join("");
  node.innerHTML = '<span class="muted">' + esc(bits.join(" · ")) + "</span>" +
    (badges ? "<div style='margin-top:5px'>" + badges + "</div>" : "");
}

function renderPool(state) {
  var keys = state.keys || [];
  if (!keys.length) {
    $("pool").innerHTML = '<div class="empty">池里还没有 Key。在下面添加至少一把才能对外提供服务。</div>';
  } else {
    var head = "<tr><th>账号</th><th>Key</th><th>状态</th><th>冷却</th><th>RPS / RPM</th>" +
      "<th class='num'>成功/失败</th><th class='num'>429</th><th class='num'>延迟</th><th></th></tr>";
    var body = keys.map(function (k) {
      var st = k.stats || {};
      var statusText = { healthy: "可用", inflight: "在途中", cooldown: "冷却中", invalid: "已失效" }[k.status] || k.status;
      // 状态后面跟"(用户名)"：在途中显示正在占用这把 Key 的调用方（并发时可能不止一个），
      // 冷却中显示把它打进冷却的那一位。没有归属信息（后台任务、管理端旧请求）就不显示。
      var users = (k.inflight_users || []).filter(Boolean);
      var who = "";
      if (users.length) {
        var uniq = [];
        users.forEach(function (u) { if (uniq.indexOf(u) < 0) uniq.push(u); });
        who = uniq.join("、") + (users.length > uniq.length ? " ×" + users.length : "");
      } else if (k.status === "cooldown" && k.last_user) {
        who = k.last_user;
      }
      var cooldown = k.cooldown_remaining > 0 ? k.cooldown_remaining + "s" : "—";
      var modelCds = k.model_cooldowns || {};
      var cdTitle = Object.keys(modelCds).map(function (m) { return m + " " + modelCds[m] + "s"; }).join("、");
      return "<tr>" +
        '<td><span class="account-name">' + esc(k.account) + "</span></td>" +
        '<td><span class="key-chip">' + esc(k.key) + "</span></td>" +
        '<td style="white-space:nowrap"><span class="pill ' + esc(k.status) + '">' + esc(statusText) + "</span>" +
          (who ? '<span class="muted" style="font-size:11px;margin-left:5px">' + esc(who) + "</span>" : "") + "</td>" +
        '<td class="num"><span class="metric-chip"' + (cdTitle ? ' title="模型冷却：' + esc(cdTitle) + '"' : "") + ">" + esc(cooldown) + "</span></td>" +
        '<td class="mono">' + esc(k.rps_window || "—") + ' <span class="muted">/</span> ' + esc(k.rpm_window || "—") + "</td>" +
        '<td class="num">' + fmtInt(st.successes) + " / " + fmtInt(st.failures) + "</td>" +
        '<td class="num">' + fmtInt(st.rate_limited) + "</td>" +
        '<td class="num">' + (st.avg_latency_ms ? Math.round(st.avg_latency_ms) + "ms" : "—") + "</td>" +
        '<td><div class="row-actions">' +
          '<button class="tiny" data-act="verify" data-id="' + esc(k.id) + '" data-label="' + esc(k.account + " / " + k.key) + '">测试</button> ' +
          '<button class="tiny danger" data-act="remove" data-id="' + esc(k.id) + '" data-label="' + esc(k.account + " / " + k.key) + '">删除</button>' +
        "</div></td></tr>";
    }).join("");
    $("pool").innerHTML = "<table>" + head + body + "</table>";
    Array.prototype.forEach.call($("pool").querySelectorAll("button[data-act]"), function (button) {
      button.onclick = function () {
        onPoolAction(button.dataset.act, button.dataset.id, button.dataset.label, button);
      };
    });
  }
  var s = state.summary || {};
  // 右上角「正在尝试用户」：以 state.trying_users 为准 —— 它是"请求还在跑"的语义，
  // 包含轮换退避、等待可用 Key 这些**池里没有 inflight** 的空窗期，所以轮换时也能看到。
  // 回退到 keys[].inflight_users 汇总，兼容旧后端（只报"此刻正握着 Key"）。
  var activeNames = [];
  var trying = state.trying_users;
  if (trying && trying.length) {
    trying.forEach(function (u) { if (u && activeNames.indexOf(u) < 0) activeNames.push(u); });
  } else {
    keys.forEach(function (k) {
      (k.inflight_users || []).forEach(function (u) {
        if (u && activeNames.indexOf(u) < 0) activeNames.push(u);
      });
    });
  }
  var noteText = s.total ? ("在途 " + s.inflight + " / 共 " + s.total + " 把") : "";
  if (activeNames.length) {
    // 文案对齐用户预期：「用户1，用户2正在尝试」
    noteText += (noteText ? " · " : "") + activeNames.join("，") + "正在尝试";
  }
  $("pool-note").textContent = noteText;
}

function renderOptions(state) {
  var opt = state.options || {};
  var strategy = $("opt-strategy");
  if (document.activeElement !== strategy) strategy.value = opt.strategy || "adaptive";
  var mode = $("opt-rate-mode");
  if (document.activeElement !== mode) mode.value = opt.rate_mode || "off";
  var qps = $("opt-qps");
  if (document.activeElement !== qps) qps.value = opt.qps;
  var wait = $("opt-wait");
  if (document.activeElement !== wait) wait.value = opt.max_total_wait;
  var attempts = $("opt-attempts");
  if (document.activeElement !== attempts) attempts.value = opt.max_attempts;
  var bmode = $("opt-backoff-mode");
  if (document.activeElement !== bmode) bmode.value = opt.backoff_mode || "exponential";
  var fback = $("opt-fixed-backoff");
  if (document.activeElement !== fback) fback.value = (opt.fixed_backoff == null ? "" : opt.fixed_backoff);
  // 固定秒数只在 fixed 模式下有意义，指数模式灰掉避免误以为能调
  fback.disabled = bmode.value !== "fixed";
  fback.style.opacity = fback.disabled ? "0.45" : "1";
}

/* ------------------------------------------------------------------ 日志 */

function classifyLog(text) {
  if (/\[警告\]|WARNING|429/.test(text)) return "warn";
  if (/\[错误\]|ERROR|失败|Traceback/.test(text)) return "err";
  if (/成功|已启动|ok/i.test(text)) return "ok";
  return "";
}

function appendLogs(items) {
  var box = $("logbox");
  items.forEach(function (item) {
    var line = document.createElement("div");
    line.className = classifyLog(item.text);
    var time = document.createElement("span");
    time.className = "lg-time";
    time.textContent = item.t ? fmtTime(Number(item.t)) : "";
    time.title = item.t ? fmtTime(Number(item.t)) : "";
    line.appendChild(time);
    var text = document.createTextNode(item.text);
    line.appendChild(text);
    box.appendChild(line);
  });
  while (box.childElementCount > 800) box.removeChild(box.firstChild);
  if (S.autoscroll) box.scrollTop = box.scrollHeight;
}

async function pollLogs() {
  try {
    var data = await api("/api/logs?cursor=" + S.cursor);
    S.cursor = data.cursor;
    if (data.items && data.items.length) appendLogs(data.items);
  } catch (err) { /* 静默：日志轮询失败不该刷屏 */ }
}

/* ------------------------------------------------------------------ 交互 */

async function onPoolAction(action, keyId, label, button) {
  if (action === "remove") {
    if (!confirm("确定要从池中删除并写回配置文件吗？\n\n" + label)) return;
  }
  button.disabled = true;
  var original = button.textContent;
  button.innerHTML = '<span class="spin">◌</span>';
  try {
    var result = await api("/api/keys/" + action, {
      method: "POST",
      body: JSON.stringify({ id: keyId })
    });
    toast(result.message || "操作完成", result.ok === false ? "err" : "ok");
    await refreshState();
  } catch (err) {
    toast(err.message, "err");
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

async function onAddKeys() {
  var raw = $("new-key").value.trim();
  if (!raw) { toast("请先填入 API Key", "err"); return; }
  var button = $("btn-add");
  button.disabled = true;
  button.innerHTML = '<span class="spin">◌</span> 校验中…';
  try {
    var result = await api("/api/keys/add", {
      method: "POST",
      body: JSON.stringify({
        keys: raw,
        account: $("new-account").value.trim(),
        max_concurrency: parseInt($("new-concurrency").value, 10) || 16
      })
    });
    var msg = "已添加 " + result.added.length + " 把 Key";
    if (result.rejected && result.rejected.length) msg += "；" + result.rejected.length + " 把被拒收";
    toast(msg, result.added.length ? "ok" : "err");
    if (result.rejected && result.rejected.length) {
      result.rejected.forEach(function (r) { toast("拒收 " + r.key + "：" + r.reason, "err"); });
    }
    if (result.added.length) { $("new-key").value = ""; }
    await refreshState();
  } catch (err) {
    toast(err.message, "err");
  } finally {
    button.disabled = false;
    button.textContent = "添加";
  }
}

async function onApplyModel() {
  var model = $("model-select").value;
  if (!model) return;
  try {
    var result = await api("/api/model", { method: "POST", body: JSON.stringify({ model: model }) });
    toast(result.message, "ok");
    await refreshState();
  } catch (err) { toast(err.message, "err"); }
}

var availSelected = null; // 可用模型下拉多选：当前勾选（null = 还没同步过服务器白名单）
var availDirty = false;   // 用户改过勾选但还没点「应用」
var availIds = [];        // 下拉可选项：最新模型清单 + 已保存白名单里的历史项

async function onApplyAvailable() {
  var models = (availSelected || []).slice();
  try {
    var result = await api("/api/model/available", {
      method: "POST",
      body: JSON.stringify({ models: models })
    });
    toast(result.message, "ok");
    availDirty = false;
    await refreshState();
  } catch (err) { toast(err.message, "err"); }
}

/* ---------------------------------------------- 可用模型：下拉多选渲染 */
function renderAvail() { renderAvailTrigger(); renderAvailList(); }

function renderAvailTrigger() {
  var label = $("avail-trigger-label");
  var sel = availSelected || [];
  if (!sel.length) { label.textContent = "全部（不限）"; return; }
  var shown = sel.length;
  var rest = "";
  if (sel.length > 3) { shown = 3; rest = " +" + (sel.length - 3); }
  var chips = [];
  for (var i = 0; i < shown; i++) {
    chips.push('<span class="avail-chip" title="' + esc(sel[i]) + '">' + esc(sel[i]) + "</span>");
  }
  label.innerHTML = chips.join("") + (rest ? '<span class="muted" style="font-size:11px">' + rest + "</span>" : "");
}

function renderAvailList() {
  var list = $("avail-list");
  var q = ($("avail-search").value || "").trim().toLowerCase();
  var sel = availSelected || [];
  var frag = [];
  availIds.forEach(function (id) {
    if (q && id.toLowerCase().indexOf(q) === -1) return;
    var on = sel.indexOf(id) !== -1;
    frag.push('<label class="avail-item' + (on ? " sel" : "") + '" data-id="' + esc(id) + '">'
      + '<input type="checkbox"' + (on ? " checked" : "") + '>'
      + '<span style="overflow:hidden;text-overflow:ellipsis">' + esc(id) + "</span></label>");
  });
  list.innerHTML = frag.join("") || '<div class="muted" style="font-size:12px;padding:6px">没有匹配的模型</div>';
  $("avail-count").textContent = "已选 " + sel.length + " 项 / 共 " + availIds.length + " 个模型" + (q ? "（筛选）" : "");
  Array.prototype.forEach.call(list.querySelectorAll(".avail-item"), function (item) {
    item.addEventListener("change", syncAvailFromDom);
  });
}

function syncAvailFromDom() {
  availSelected = [];
  Array.prototype.forEach.call($("avail-list").querySelectorAll(".avail-item"), function (item) {
    var cb = item.querySelector("input");
    item.classList.toggle("sel", cb.checked);
    if (cb.checked) availSelected.push(item.getAttribute("data-id"));
  });
  availDirty = true;
  renderAvailTrigger();
  $("avail-count").textContent = "已选 " + availSelected.length + " 项 / 共 " + availIds.length + " 个模型";
}

async function onApplyOptions() {
  var body = {
    strategy: $("opt-strategy").value,
    rate_mode: $("opt-rate-mode").value,
    qps: parseFloat($("opt-qps").value),
    max_total_wait: parseFloat($("opt-wait").value),
    max_attempts: parseInt($("opt-attempts").value, 10),
    backoff_mode: $("opt-backoff-mode").value,
    fixed_backoff: parseFloat($("opt-fixed-backoff").value)
  };
  try {
    var result = await api("/api/options", { method: "POST", body: JSON.stringify(body) });
    toast(result.message, "ok");
    await refreshState();
  } catch (err) { toast(err.message, "err"); }
}

async function onTogglePause() {
  var next = !(lastState.metrics && lastState.metrics.paused);
  try {
    var result = await api("/api/pause", { method: "POST", body: JSON.stringify({ paused: next }) });
    toast(result.message, "ok");
    await refreshState();
  } catch (err) { toast(err.message, "err"); }
}

function copyText(text, label) {
  if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(function () { toast("已复制" + label, "ok"); },
      function () { toast("复制失败", "err"); });
    return;
  }
  var area = document.createElement("textarea");
  area.value = text;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  try { document.execCommand("copy"); toast("已复制" + label, "ok"); }
  catch (err) { toast("复制失败", "err"); }
  area.remove();
}

/* ------------------------------------------------------------------ 用户 */

var skRevealed = {};

function fmtTime(value) {
  if (!value) return "—";
  var d = new Date(Number(value) * 1000);
  if (isNaN(d.getTime())) return "—";
  function p(n) { return (n < 10 ? "0" : "") + n; }
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) +
    " " + p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
}

function renderSubkeys(state) {
  var sk = state.subkeys;
  var note = $("sk-note");
  var createBox = $("sk-create");
  var stateBox = $("sk-state");
  var tableBox = $("sk-table-sec");
  var histBar = $("sk-hist-bar");
  var historyBox = $("sk-history");
  if (!sk) {
    note.textContent = "";
    createBox.style.display = "none";
    stateBox.innerHTML = "";
    tableBox.innerHTML = '<div class="empty">用户功能未启用（当前进程未挂载 subkeys 管理器，可能是旧版本或直接调用代理）。</div>';
    histBar.innerHTML = "";
    historyBox.innerHTML = "";
    return;
  }
  createBox.style.display = "block";
  var warns = [];
  if (!sk.admin_token_set) {
    warns.push("未设置管理 Token（--token）：本管理页面与 /api/* 接口当前无需凭据即可访问。" +
      "启用用户功能后请务必设置管理 Token，否则任何知道地址的人都能绕过用户 Key 直接调 API 或改配置。");
  }
  stateBox.innerHTML = warns.map(function (w) {
    return '<div class="notice">' + esc(w) + "</div>";
  }).join("");
  var keys = sk.keys || [];
  note.textContent = keys.length + " 个 · " + keys.filter(function (k) { return k.enabled; }).length + " 启用";
  if (!keys.length) {
    tableBox.innerHTML = '<div class="empty">还没有用户。填好名称点「签发用户 Key」即可生成一把对外凭据。</div>';
  } else {
    var head = "<tr><th>名称</th><th>Key</th><th>状态</th><th>创建时间</th>" +
      "<th class='num'>请求</th><th class='num'>成功</th><th class='num'>失败</th>" +
      "<th class='num'>输入</th><th class='num'>输出</th><th class='num'>缓存命中率</th>" +
      "<th>最近使用</th><th></th></tr>";
    var body = keys.map(function (k) {
      var u = k.usage || {};
      var last = u.last_used_at ? fmtTime(u.last_used_at) : "—";
      var rate = u.prompt_tokens > 0 ? Math.round((u.cached_tokens || 0) / u.prompt_tokens * 100) + "%" : "—";
      var shown = skRevealed[k.id] ? k.key : k.masked;
      var keyCell = '<div class="row-actions" style="justify-content:flex-start">' +
        '<span class="key-chip">' + esc(shown) + "</span>" +
        '<button class="tiny" data-sk="reveal" data-id="' + esc(k.id) + '">' + (skRevealed[k.id] ? "隐藏" : "显示") + "</button> " +
        '<button class="tiny" data-sk="copy" data-id="' + esc(k.id) + '">复制</button></div>';
      return "<tr>" +
        '<td><b>' + esc(k.name) + "</b>" + (k.note ? '<div class="muted" style="font-size:11px">' + esc(k.note) + "</div>" : "") + "</td>" +
        "<td>" + keyCell + "</td>" +
        '<td style="white-space:nowrap"><span class="pill ' + (k.enabled ? "healthy" : "neutral") + '">' + (k.enabled ? "启用" : "停用") + "</span> " +
          '<button class="tiny" data-sk="toggle" data-id="' + esc(k.id) + '" data-enabled="' + (k.enabled ? 1 : 0) + '">' + (k.enabled ? "停用" : "启用") + "</button></td>" +
        "<td>" + esc(k.created_at || "—") + "</td>" +
        '<td class="num">' + fmtInt(u.requests) + "</td>" +
        '<td class="num">' + fmtInt(u.successes) + "</td>" +
        '<td class="num">' + fmtInt(u.errors) + "</td>" +
        '<td class="num">' + fmtCtx(u.prompt_tokens) + "</td>" +
        '<td class="num">' + fmtCtx(u.completion_tokens) + "</td>" +
        '<td class="num"' + (rate !== "—" ? ' title="缓存 ' + fmtInt(u.cached_tokens || 0) + " / 输入 " + fmtInt(u.prompt_tokens || 0) + '"' : "") + ">" + rate + "</td>" +
        "<td>" + esc(last) + "</td>" +
        '<td><div class="row-actions">' +
          '<button class="tiny" data-sk="rename" data-id="' + esc(k.id) + '" data-name="' + esc(k.name) + '">改名</button> ' +
          '<button class="tiny" data-sk="reset" data-id="' + esc(k.id) + '" data-name="' + esc(k.name) + '">清零</button> ' +
          '<button class="tiny danger" data-sk="revoke" data-id="' + esc(k.id) + '" data-name="' + esc(k.name) + '">删除</button>' +
        "</div></td></tr>";
    }).join("");
    tableBox.innerHTML = "<table>" + head + body + "</table>";
    Array.prototype.forEach.call(tableBox.querySelectorAll("button[data-sk]"), function (button) {
      button.onclick = function () { onSubkeyAction(button.dataset.sk, button); };
    });
  }
}

/* ------------------------------------------------- 用量明细（分页，默认每页 10 条） */

var skHist = { page: 1, pageSize: 10, total: 0, loading: false, pending: 0 };

async function loadSubkeyHistory(page) {
  if (skHist.loading) {
    if (page) skHist.pending = page;
    return;
  }
  skHist.loading = true;
  var bar = $("sk-hist-bar");
  var box = $("sk-history");
  try {
    var data = await api(
      "/api/subkeys/history?page=" + (page || skHist.page) + "&page_size=" + skHist.pageSize
    );
    skHist.page = data.page;
    skHist.total = data.total;
    renderSubkeyHistory(data, bar, box);
  } catch (err) {
    bar.innerHTML = "";
    box.innerHTML = '<div class="empty">' + esc(err.message) + "</div>";
  } finally {
    skHist.loading = false;
    if (skHist.pending) {
      var target = skHist.pending;
      skHist.pending = 0;
      loadSubkeyHistory(target);
    }
  }
}

function renderSubkeyHistory(data, bar, box) {
  var history = data.history || [];
  var pages = Math.max(1, Math.ceil(data.total / data.page_size));
  bar.innerHTML =
    '<div class="row" style="margin-top:8px;align-items:center">' +
      '<button class="tiny" id="sk-page-prev"' + (data.page <= 1 ? " disabled" : "") + ">上一页</button>" +
      '<span class="muted" style="margin:0 10px">第 ' + data.page + " / " + pages + " 页 · 共 " + fmtInt(data.total) + " 条</span>" +
      '<button class="tiny" id="sk-page-next"' + (data.page >= pages ? " disabled" : "") + ">下一页</button>" +
    "</div>";
  var prev = $("sk-page-prev");
  var next = $("sk-page-next");
  if (prev) prev.onclick = function () { loadSubkeyHistory(skHist.page - 1); };
  if (next) next.onclick = function () { loadSubkeyHistory(skHist.page + 1); };
  if (!history.length) {
    box.innerHTML = '<div class="empty">' +
      (data.total ? "本页暂无记录。" : "暂无调用记录（用户 Key 尚未被使用）。") + "</div>";
    return;
  }
  var hhead = "<tr><th>时间</th><th>用户</th><th>模型</th><th>模式</th><th>结果</th>" +
    "<th class='num'>输入</th><th class='num'>输出</th><th class='num'>缓存命中率</th><th class='num'>延迟</th></tr>";
  var hbody = history.map(function (h) {
    var mode = h.stream ? "流式" : "普通";
    var okBadge = h.ok
      ? '<span class="pill healthy">成功</span>'
      : '<span class="pill invalid">失败</span>';
    var estimate = h.estimated ? ' <span class="muted" style="font-size:10.5px">估</span>' : "";
    var rate = h.estimated || h.prompt <= 0 ? "—" : Math.round((h.cached || 0) / h.prompt * 100) + "%";
    var rateCell = '<td class="num"' + (rate !== "—" ? ' title="缓存 ' + fmtInt(h.cached || 0) + " / 输入 " + fmtInt(h.prompt) + '"' : "") + ">" + rate + "</td>";
    return "<tr>" +
      "<td>" + esc(fmtTime(h.t)) + "</td>" +
      "<td>" + esc(h.name || "—") + "</td>" +
      "<td>" + esc(h.model || "—") + "</td>" +
      "<td>" + mode + "</td>" +
      "<td>" + okBadge + "</td>" +
      '<td class="num">' + fmtCtx(h.prompt) + estimate + "</td>" +
      '<td class="num">' + fmtCtx(h.completion) + "</td>" +
      rateCell +
      '<td class="num">' + (h.latency_ms != null ? Math.round(h.latency_ms) + "ms" : "—") + "</td></tr>";
  }).join("");
  box.innerHTML = "<table>" + hhead + hbody + "</table>";
}

async function postSubkey(path, body, button) {
  button.disabled = true;
  var original = button.innerHTML || button.textContent;
  button.innerHTML = '<span class="spin">◌</span>';
  try {
    var result = await api(path, { method: "POST", body: JSON.stringify(body) });
    toast(result.message || "操作完成", result.ok === false ? "err" : "ok");
    await refreshState();
  } catch (err) { toast(err.message, "err"); }
  finally { button.disabled = false; button.innerHTML = original; }
}

async function onSubkeyCreate() {
  var name = $("sk-name").value.trim();
  if (!name) { toast("请先填用户名称", "err"); return; }
  var button = $("btn-sk-create");
  button.disabled = true;
  var original = button.textContent;
  button.innerHTML = '<span class="spin">◌</span> 签发中…';
  try {
    var result = await api("/api/subkeys/create", {
      method: "POST",
      body: JSON.stringify({ name: name, note: $("sk-note-input").value.trim() })
    });
    toast(result.message || "已创建", "ok");
    $("sk-name").value = "";
    $("sk-note-input").value = "";
    if (result.key) copyText(result.key, "用户 Key（完整密钥只显示这一次）");
    await refreshState();
  } catch (err) { toast(err.message, "err"); }
  finally { button.disabled = false; button.textContent = original; }
}

async function onSubkeyAction(action, button) {
  var id = button.dataset.id, name = button.dataset.name || "";
  if (action === "toggle") {
    var enable = !(button.dataset.enabled === "1");
    await postSubkey("/api/subkeys/toggle", { id: id, enabled: enable }, button);
    return;
  }
  if (action === "rename") {
    var next = prompt("新的名称（1-64 字符）：", name);
    if (next === null) return;
    next = next.trim();
    if (!next) { toast("名称不能为空", "err"); return; }
    await postSubkey("/api/subkeys/update", { id: id, name: next }, button);
    return;
  }
  if (action === "reset") {
    if (!confirm("确定清零用户「" + name + "」的用量统计吗？")) return;
    await postSubkey("/api/subkeys/reset", { id: id }, button);
    return;
  }
  if (action === "revoke") {
    if (!confirm("确定删除用户「" + name + "」吗？该 Key 立即失效，历史用量明细仍然保留。")) return;
    await postSubkey("/api/subkeys/revoke", { id: id }, button);
    return;
  }
  if (action === "reveal") {
    skRevealed[id] = !skRevealed[id];
    refreshState();
    return;
  }
  if (action === "copy") {
    var sk = lastState.subkeys || {};
    var found = (sk.keys || []).filter(function (k) { return k.id === id; })[0];
    copyText(found ? found.key : "", "用户 Key");
    return;
  }
}

/* ------------------------------------------------------------------ 视图切换 */

var VIEW_META = {
  overview: { title: "概览", desc: "实时查看 Key 池健康度、限速状态与网关日志。" },
  access: { title: "接入与模型", desc: "复制接入片段，管理默认模型与可用模型白名单。" },
  keys: { title: "Key 池", desc: "查看每把 Key 的状态与冷却，添加或校验上游凭据。" },
  users: { title: "用户与用量", desc: "签发对外用户 Key，按用户审计 token 用量与调用明细。" },
  runtime: { title: "运行参数", desc: "调整调度、限速与重试策略，修改即时生效并写入配置。" }
};

function switchView(name) {
  if (!VIEW_META[name]) name = "overview";
  S.view = name;
  try { localStorage.setItem("st_rotator_view", name); } catch (err) { /* 隐私模式忽略 */ }
  Array.prototype.forEach.call(document.querySelectorAll(".nav-item[data-view]"), function (button) {
    var active = button.dataset.view === name;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  Array.prototype.forEach.call(document.querySelectorAll(".view[data-view]"), function (view) {
    view.hidden = view.dataset.view !== name;
  });
  var meta = VIEW_META[name];
  $("page-title").textContent = meta.title;
  $("page-desc").textContent = meta.desc;
  window.scrollTo(0, 0);
}

/* ------------------------------------------------------------------ 主循环 */

var lastState = {};

async function refreshState() {
  try {
    var state = await api("/api/state");
    lastState = state;
    $("authbar").classList.remove("show");
    renderKpis(state);
    renderGateway(state);
    renderModels(state);
    renderPool(state);
    renderOptions(state);
    renderSubkeys(state);
    if (state.subkeys) loadSubkeyHistory(skHist.page);
    var g = state.gateway || {};
    var paused = !!(state.metrics && state.metrics.paused);
    var statusText = paused ? "已暂停接入（上层会收到 503）" : "运行中";
    $("subline").textContent = statusText + " · 监听 " + (g.listen || "—") +
      " · " + fmtInt(state.summary.total) + " 把 Key · v" + state.version;
    $("side-dot").className = "dot " + (paused ? "paused" : "on");
    $("side-status-text").textContent = paused ? "已暂停接入" : "运行中";
    $("side-listen").textContent = "监听 " + (g.listen || "—") + " · " + fmtInt(state.summary.total) + " 把 Key";
    $("side-version").textContent = "ST Rotator · v" + state.version;
    $("nav-pool-count").textContent = fmtInt(state.summary.total);
    $("btn-pause").textContent = paused ? "恢复接入" : "暂停接入";
    $("btn-pause").classList.toggle("primary", paused);
    if (state.log_file) $("logfile").textContent = "日志文件：" + state.log_file;
    else $("logfile").textContent = "未启用文件日志（仅内存缓冲）";
  } catch (err) {
    $("subline").textContent = "连接失败：" + err.message;
    $("side-dot").className = "dot error";
    $("side-status-text").textContent = "连接失败";
    $("side-listen").textContent = err.message;
  }
}

function bind() {
  Array.prototype.forEach.call(document.querySelectorAll(".nav-item[data-view]"), function (button) {
    button.onclick = function () { switchView(button.dataset.view); };
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-goto]"), function (button) {
    button.onclick = function () { switchView(button.dataset.goto); };
  });
  $("btn-refresh").onclick = function () { refreshState(); toast("已刷新"); };
  $("btn-pause").onclick = onTogglePause;
  $("btn-add").onclick = onAddKeys;
  $("btn-sk-create").onclick = onSubkeyCreate;
  $("sk-name").addEventListener("keydown", function (event) { if (event.key === "Enter") onSubkeyCreate(); });
  $("btn-apply-model").onclick = onApplyModel;
  $("btn-apply-available").onclick = onApplyAvailable;
  $("avail-trigger").onclick = function (ev) {
    ev.stopPropagation();
    var open = $("avail-pick").classList.toggle("open");
    $("avail-drop").hidden = !open;
    if (open) $("avail-search").focus();
  };
  $("avail-search").addEventListener("input", function () { renderAvailList(); });
  $("avail-search").addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") { $("avail-pick").classList.remove("open"); $("avail-drop").hidden = true; }
  });
  $("btn-avail-all").onclick = function (ev) {
    ev.stopPropagation();
    availSelected = availIds.slice();
    availDirty = true;
    renderAvail();
  };
  $("btn-avail-none").onclick = function (ev) {
    ev.stopPropagation();
    availSelected = [];
    availDirty = true;
    renderAvail();
  };
  document.addEventListener("click", function (ev) {
    var pick = $("avail-pick");
    if (!pick.classList.contains("open")) return;
    if (!pick.contains(ev.target)) {
      pick.classList.remove("open");
      $("avail-drop").hidden = true;
    }
  });
  $("btn-apply-options").onclick = onApplyOptions;
  $("opt-backoff-mode").onchange = function () {
    var fixed = $("opt-fixed-backoff");
    fixed.disabled = this.value !== "fixed";
    fixed.style.opacity = fixed.disabled ? "0.45" : "1";
  };
  $("btn-models").onclick = async function () {
    try { await api("/api/models/refresh", { method: "POST" }); await refreshState(); toast("模型清单已刷新", "ok"); }
    catch (err) { toast(err.message, "err"); }
  };
  $("btn-copy-base").onclick = function () { copyText((lastGateway.base_url || ""), "网关地址"); };
  $("model-select").onchange = updateModelMeta;
  $("new-key").addEventListener("keydown", function (event) { if (event.key === "Enter") onAddKeys(); });
  $("btn-clearlog").onclick = function () { $("logbox").innerHTML = ""; };
  $("btn-autoscroll").onclick = function () {
    S.autoscroll = !S.autoscroll;
    this.textContent = "自动滚动：" + (S.autoscroll ? "开" : "关");
  };
  $("btn-token").onclick = async function () {
    S.token = $("token-input").value.trim();
    localStorage.setItem("st_rotator_token", S.token);
    await refreshState();
  };
  $("token-input").addEventListener("keydown", function (event) {
    if (event.key === "Enter") $("btn-token").click();
  });
  renderSnippetTabs();
  switchView(S.view);
}

bind();
refreshState();
pollLogs();
S.timerState = setInterval(refreshState, 2000);
S.timerLog = setInterval(pollLogs, 1200);
</script>
</body>
</html>
"""
