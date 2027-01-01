const view = document.getElementById('view');
const state = { rule: 'all' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => '$' + Number(n || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const api = async (p, o) => { const r = await fetch(p, o); if (!r.ok) throw new Error(await r.text()); return r.json(); };

async function route() {
  const h = location.hash.replace(/^#\/?/, '') || 'overview';
  const [page, id] = h.split('/');
  document.querySelectorAll('#nav a').forEach(a => a.classList.toggle('active', a.dataset.route === page));
  view.innerHTML = '<div class="loading">Loading…</div>';
  try {
    if (page === 'overview') return overview();
    if (page === 'findings') return findings();
    if (page === 'claims') return claims();
    if (page === 'claim') return claim(id);
    if (page === 'rules') return rules();
  } catch (e) { view.innerHTML = `<div class="panel"><h3>Error</h3><p>${esc(e.message)}</p></div>`; }
}

async function overview() {
  const d = await api('/api/overview');
  const t = d.totals;
  const total = d.by_rule.reduce((a, x) => a + x.amount, 0) || 1;
  view.innerHTML = `
    <div class="eyebrow">Parcel invoice audit</div>
    <h1>What the carriers billed, recomputed.</h1>
    <p class="sub">Every invoice line is checked against the shipment's own numbers: the carton's dimensional weight, the address type, whether a correction actually happened, the delivery timestamp against the service commitment, and charge codes that are not in the contract. Firm findings are ones provable from the record; estimates depend on the rate card.</p>
    <div class="kpis">
      <div class="kpi"><div class="n">${money(t.exposure)}</div><div class="l">Recoverable, identified</div><div class="h">${money(t.firm)} provable from the record</div></div>
      <div class="kpi"><div class="n">${t.findings}</div><div class="l">Findings</div><div class="h">across ${t.shipments} shipment lines</div></div>
      <div class="kpi"><div class="n">${money(t.invoiced)}</div><div class="l">Invoiced</div><div class="h">${(t.exposure / (t.invoiced || 1) * 100).toFixed(1)}% of spend</div></div>
      <div class="kpi"><div class="n">${money(t.recovered)}</div><div class="l">Recovered</div><div class="h">${t.filed} filed · ${t.claims} claims</div></div>
    </div>
    <div class="grid2">
      <div class="panel"><h3>Where the money is</h3>
        <div class="bar">${d.by_rule.map(x => `<span style="width:${(x.amount / total * 100).toFixed(1)}%;background:${x.rule === 'late_delivery' ? 'var(--crit)' : x.rule === 'dim_weight' ? 'var(--high)' : 'var(--blue)'}"></span>`).join('')}</div>
        <table style="margin-top:10px"><thead><tr><th>Rule</th><th class="num">Findings</th><th class="num">Recoverable</th><th class="num">Provable</th></tr></thead>
        <tbody>${d.by_rule.map(x => `<tr><td><span class="tag">${esc(x.rule)}</span><div class="meta">${esc(d.rules[x.rule] || '')}</div></td>
          <td class="num">${x.count}</td><td class="num">${money(x.amount)}</td><td class="num">${money(x.firm)}</td></tr>`).join('')}</tbody></table>
      </div>
      <div class="panel"><h3>By carrier</h3>
        ${d.by_carrier.map(c => `<div class="row" style="justify-content:space-between;padding:7px 0;border-bottom:1px solid var(--rule)">
          <span class="t">${esc(c.carrier)}</span><span class="mono">${c.count} · ${money(c.amount)}</span></div>`).join('')}
        <p class="meta" style="margin-top:12px">Carriers are paid on the invoice as issued; the money only comes back if a claim is filed inside their dispute window.</p>
      </div>
    </div>`;
}

async function findings() {
  const d = await api(`/api/findings?rule=${state.rule}`);
  const rules = ['all', ...Object.keys(d.rules)];
  view.innerHTML = `
    <div class="eyebrow">Findings</div>
    <h1>Line by line</h1>
    <p class="sub">Each finding is attached to one invoice line, with the record that contradicts the charge. "Firm" means the evidence is on the invoice itself; "estimate" means it depends on the negotiated rate card.</p>
    <div class="chips">${rules.map(r => `<button class="chip ${state.rule === r ? 'on' : ''}" data-r="${r}">${r.replace(/_/g,' ')}</button>`).join('')}</div>
    <div class="panel" style="padding:0"><table>
      <thead><tr><th>Rule</th><th>Carrier</th><th>Tracking</th><th>Service</th><th class="num">Amount</th><th>Basis</th><th></th></tr></thead>
      <tbody>${d.findings.map(f => `<tr>
        <td><span class="tag">${esc(f.rule)}</span><div class="meta" style="max-width:420px">${esc(f.detail)}</div></td>
        <td>${esc(f.carrier)}</td><td class="mono">${esc(f.tracking)}</td><td>${esc(f.service_billed || '—')}</td>
        <td class="num">${money(f.amount)}</td><td><span class="sev ${f.confidence === 'firm' ? 'high' : 'medium'}">${esc(f.confidence)}</span></td>
        <td>${f.claim_id ? `<a href="#/claim/${f.claim_id}">claim</a>` : `<button class="btn" onclick="makeClaim(${f.id})">file claim</button>`}</td>
      </tr>`).join('')}</tbody></table></div>`;
  document.querySelectorAll('[data-r]').forEach(b => b.onclick = () => { state.rule = b.dataset.r; findings(); });
}
async function makeClaim(id) { const r = await api(`/api/findings/${id}/claim`, { method: 'POST' }); location.hash = `#/claim/${r.id}`; }
window.makeClaim = makeClaim;

async function claims() {
  const d = await api('/api/claims');
  view.innerHTML = `
    <div class="eyebrow">Claims</div>
    <h1>Filed with the carrier</h1>
    <p class="sub">A claim is the dispute text plus the evidence list, tied to one invoice line. Track what was filed, what came back, and what was denied.</p>
    <div class="panel" style="padding:0"><table>
      <thead><tr><th>Carrier</th><th>Tracking</th><th>Rule</th><th class="num">Claimed</th><th>Status</th><th class="num">Recovered</th></tr></thead>
      <tbody>${d.claims.map(c => `<tr onclick="location.hash='#/claim/${c.id}'" style="cursor:pointer">
        <td class="t">${esc(c.carrier)}</td><td class="mono">${esc(c.tracking)}</td><td><span class="tag">${esc(c.rule)}</span></td>
        <td class="num">${money(c.amount)}</td><td>${esc(c.status)}</td><td class="num">${money(c.recovered)}</td></tr>`).join('') || '<tr><td colspan="6" class="empty">No claims yet — file one from a finding.</td></tr>'}</tbody></table></div>`;
}

async function claim(id) {
  const c = await api(`/api/claims/${id}`);
  view.innerHTML = `
    <div class="crumbs"><a href="#/claims">Claims</a> / ${esc(c.tracking)}</div>
    <h1>${esc(c.carrier)} · ${esc(c.tracking)}</h1>
    <div class="row" style="margin:8px 0 16px"><span class="tag">${esc(c.rule)}</span><span class="mono">${money(c.amount)}</span><span class="mono">${esc(c.status)}</span></div>
    <div class="panel">
      <div class="row" style="margin-bottom:12px">
        <button class="btn primary" onclick="markClaim(${c.id},'filed')">Mark filed</button>
        <button class="btn" onclick="markClaim(${c.id},'recovered')">Recovered</button>
        <button class="btn" onclick="markClaim(${c.id},'denied')">Denied</button>
      </div>
      <div class="letter">${esc(c.body)}</div>
    </div>`;
}
async function markClaim(id, action) {
  await api(`/api/claims/${id}/mark`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, recovered: action === 'recovered' ? 0 : 0 }) });
  claim(id);
}
window.markClaim = markClaim;

async function rules() {
  const d = await api('/api/overview');
  view.innerHTML = `
    <div class="eyebrow">Rules</div>
    <h1>Seven checks, and what each one can prove</h1>
    <p class="sub">The audit only claims what the record supports. Weight and service findings are estimates until a rate card is loaded; the address, duplicate, accessorial and guarantee findings are provable from the invoice and the shipment record.</p>
    <div class="panel"><table><thead><tr><th>Rule</th><th>What it checks</th><th>Basis</th></tr></thead><tbody>
      ${Object.entries(d.rules).map(([k, v]) => `<tr><td><span class="tag">${esc(k)}</span></td><td>${esc(v)}</td>
        <td>${['dim_weight','service_upgrade'].includes(k) ? '<span class="sev medium">estimate</span>' : '<span class="sev high">firm</span>'}</td></tr>`).join('')}
    </tbody></table></div>
    <div class="panel"><h3>Parameters</h3>
      <div class="meta">Dimensional divisor: 139 (US domestic) · measurement tolerance: 0.5 lb · late delivery judged on the delivery date against the service commitment.</div>
    </div>`;
}

window.addEventListener('hashchange', route);
route();
