import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import './Tsd.css';
import './Dashboard.css';
import './maintenance/Maintenance.css';
import './MaterialShortage.css';

const endpoints = { risk: '/api/ml/risk', alerts: '/api/ml/alerts', requests: '/api/ml/recommendations', audit: '/api/ml/audit?limit=100' };
const date = v => v ? new Date(v).toLocaleString('sk-SK') : '—';
const display = v => v == null ? '—' : v;
const percent = v => v == null ? '—' : `${Number(v).toFixed(1)}%`;
function Risk({ value, level, critical }) {
    const color = critical || level === 'HIGH' || level === 'CRITICAL' ? 'critical' : level === 'MEDIUM' ? 'medium' : level === 'LOW' ? 'low' : 'unknown';
    return <div className="maintenance-risk-cell"><strong>{percent(value)}</strong><div className="maintenance-risk-track"><div className={`maintenance-risk-fill maintenance-risk-${color}`} style={{width: `${Math.min(100, Math.max(0, Number(value) || 0))}%`}} /></div></div>;
}
function Table({ headers, children }) {
    return <div className="maintenance-table-wrapper"><table><thead><tr>{headers.map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}
export default function MaterialShortage() {
    const [data, setData] = useState({});
    const [errors, setErrors] = useState({});
    const [loading, setLoading] = useState(true);
    const [busy, setBusy] = useState(false);
    const [auto, setAuto] = useState(true);
    const [updated, setUpdated] = useState(null);
    const [message, setMessage] = useState('');
    const [actionError, setActionError] = useState('');
    const [decision, setDecision] = useState(null);
    const [reason, setReason] = useState('');
    const [requestFilter, setRequestFilter] = useState('OPEN');
    const [auditPage, setAuditPage] = useState(1);
    const lock = useRef(false);
    const load = useCallback(async () => {
        if (lock.current) return;
        lock.current = true;
        setLoading(true);
        try {
            const results = await Promise.allSettled(Object.entries(endpoints).map(async ([key, url]) => {
                const res = await api(url);
                if (!res.ok || !Array.isArray(res.data)) throw new Error(res.data?.message || `HTTP ${res.status}`);
                return [key, res.data];
            }));
            const next = {}, failed = {};
            results.forEach((result, i) => {
                if (result.status === 'fulfilled') next[result.value[0]] = result.value[1];
                else failed[Object.keys(endpoints)[i]] = result.reason?.message || 'Unavailable';
            });
            setData(old => ({ ...old, ...next }));
            setErrors(failed);
            if (Object.keys(failed).length === 0) setUpdated(new Date());
        } finally { lock.current = false; setLoading(false); }
    }, []);
    useEffect(() => { load(); }, [load]);
    useEffect(() => {
        if (!auto || busy || decision) return;
        const timer = setInterval(load, 30000);
        return () => clearInterval(timer);
    }, [auto, busy, decision, load]);
    async function perform(url, body, success) {
        if (busy || loading) return;
        setBusy(true); setMessage(''); setActionError('');
        try {
            const res = await api(url, 'POST', body);
            if (!res.ok) throw new Error(res.data?.message || `HTTP ${res.status}`);
            setMessage(success + (res.data?.mlSynced === false ? ' Warning: Python acknowledgement was not synchronized.' : ''));
        } catch (e) { setActionError(`${e.message || 'Request failed'}. Check current records before retrying.`); }
        finally { setDecision(null); await load(); setBusy(false); }
    }
    const risk = data.risk ?? [], alerts = data.alerts ?? [], requests = data.requests ?? [], audit = data.audit ?? [];
    const open = requests.filter(r => !['DONE','REJECTED','CANCELLED'].includes(r.status));
    const shown = requestFilter === 'OPEN' ? open : requests;
    const pageCount = Math.max(1, Math.ceil(audit.length / 10));
    const page = Math.min(auditPage, pageCount);
    const stats = [['Monitored pairs', risk.length, 'risk'], ['Critical predictions', risk.filter(p => p.isCritical).length, 'risk'], ['Active alerts', alerts.length, 'alerts'], ['Open AI requests', open.length, 'requests']];
    function sectionError(key) { return errors[key] ? <p className="error" role="alert">{errors[key]}. {data[key] ? 'Showing previously loaded records.' : 'No data loaded.'}</p> : null; }
    return <div className="tsd dash maintenance-page shortage-page">
        <h1>AI Material Shortage</h1>
        <p className="maintenance-subtitle">Material shortage monitoring and automatic replenishment requests for production lines.</p>
        <div className="maintenance-service-status"><span className={`maintenance-dot ${data.risk && !errors.risk ? 'online' : 'offline'}`} />{loading ? 'Refreshing data…' : errors.risk ? 'Prediction API unavailable' : data.risk ? 'Prediction API connected' : 'Not connected'}<small>Last successful full refresh: {updated ? date(updated) : '—'}</small></div>
        {actionError && <p className="error" role="alert">{actionError}</p>}
        {message && <div className="maintenance-success" role="status">{message}</div>}
        <div className="tiles">{stats.map(([label, value, key]) => <div className="tile" key={label}><span>{label}</span><strong>{data[key] && !errors[key] ? value : '—'}</strong></div>)}</div>
        <div className="maintenance-toolbar"><button className="maintenance-primary" disabled={loading || busy} onClick={() => perform('/api/ml/forecast/run', null, 'Forecast request completed.')}>{busy ? 'Processing…' : 'Run Forecast'}</button><button disabled={loading || busy} onClick={load}>Refresh</button><label className="shortage-auto"><input type="checkbox" checked={auto} onChange={e => setAuto(e.target.checked)} /> Auto-refresh (30s)</label></div>
        <section className="card"><h3>Material Shortage Predictions</h3>{sectionError('risk')}
            {risk.length ? <Table headers={['Line','Material','Risk','Level','Time to stockout','Recommended quantity','Predicted at']}>{risk.map(p => <tr key={p.id ?? `${p.lineName}-${p.productCode}`}><td>{p.lineName}</td><td>{p.productCode}</td><td><Risk value={p.riskPercent} level={p.riskLevel} critical={p.isCritical} /></td><td>{p.riskLevel}{p.isCritical ? ' · Alert threshold reached' : ''}</td><td>{p.minutesToStockout == null ? '—' : `${p.minutesToStockout} min`}</td><td>{display(p.recommendedQty)}</td><td>{date(p.ts)}</td></tr>)}</Table> : <p>{loading ? 'Loading…' : 'No predictions available.'}</p>}
            <p className="maintenance-secondary">Model: {risk[0]?.modelVersion ?? '—'} · Critical threshold: {risk[0]?.threshold == null ? '—' : percent(risk[0].threshold * 100)}. Values reflect the latest stored predictions, not a live inventory measurement.</p>
        </section>
        <section className="card"><h3>Active AI Alerts</h3><p className="maintenance-secondary">Supply requests are generated automatically. Acknowledgement records review; rejection may reject an associated NEW automatic request.</p>{sectionError('alerts')}
            {alerts.length ? <Table headers={['Alert','Line / material','Risk','Message','Created','Actions']}>{alerts.map(a => <tr key={a.id}><td>#{a.id}</td><td>{a.lineName} / {a.productCode}</td><td>{percent(a.riskPercent)}</td><td>{a.message}</td><td>{date(a.createdAt)}</td><td><div className="shortage-actions"><button disabled={busy || loading || !!errors.alerts} onClick={() => {setDecision({a, type:'ack'});setReason('');}}>Acknowledge</button><button className="recommendation-reject" disabled={busy || loading || !!errors.alerts} onClick={() => {setDecision({a,type:'reject'});setReason('');}}>Reject</button></div></td></tr>)}</Table> : <p>{loading ? 'Loading…' : 'No active alerts returned.'}</p>}
        </section>
        <section className="card"><h3>Automatic Replenishment Requests</h3>{sectionError('requests')}<div className="maintenance-toolbar"><select aria-label="Request filter" value={requestFilter} onChange={e=>setRequestFilter(e.target.value)}><option value="OPEN">Open requests</option><option value="ALL">All requests</option></select><Link className="maintenance-equipment-link" to="/dashboard/requests">Open Requests →</Link></div>
            {shown.length ? <Table headers={['Request','Line','Material','Quantity','Priority','Status']}>{shown.map(r => <tr key={r.id}><td>#{r.id}</td><td>{r.lineName}</td><td>{r.productCode}<div className="maintenance-secondary">{r.productName}</div></td><td>{r.quantity}</td><td>{r.priority}</td><td>{r.status}</td></tr>)}</Table> : <p>No matching automatic requests.</p>}
            <p className="maintenance-secondary">Priority 1 is highest. Request status is separate from alert status.</p>
        </section>
        <section className="card"><h3>Shortage AI Audit History</h3>{sectionError('audit')}
            {audit.length ? <><Table headers={['Time','Actor','Action','Line / material','Status transition','Reason']}>{audit.slice((page-1)*10,page*10).map(a => <tr key={a.id}><td>{date(a.timestamp)}</td><td>{a.actorUsername ?? '—'}<div className="maintenance-secondary">{a.actorRole}</div></td><td>{a.action}</td><td>{a.lineName ?? '—'} / {a.productCode ?? '—'}</td><td>{a.previousStatus ?? '—'} → {a.newStatus ?? '—'}</td><td>{a.reason ?? '—'}</td></tr>)}</Table><div className="ethics-pagination"><button disabled={page<=1} onClick={()=>setAuditPage(page-1)}>Previous</button><span>Page {page} of {pageCount} · {audit.length} loaded records</span><button disabled={page>=pageCount} onClick={()=>setAuditPage(page+1)}>Next</button></div></> : <p>No audit records returned.</p>}
        </section>
        <section className="card maintenance-notice"><h3>Responsible Use</h3><p>Verify physical stock before acting. Automatic requests and alert decisions belong to the material shortage module, not equipment maintenance. A rejected alert is not a permanent suppression of future predictions.</p></section>
        {decision && <div className="recommendation-modal-overlay"><section className="recommendation-modal" role="dialog" aria-modal="true" aria-labelledby="shortage-decision-title"><h2 id="shortage-decision-title">{decision.type === 'ack' ? 'Acknowledge alert' : 'Reject alert'}</h2><p>{decision.a.lineName} / {decision.a.productCode} · Alert #{decision.a.id}</p><p>{decision.type === 'ack' ? 'Confirm that you reviewed this alert. The supply request may already exist.' : 'Rejecting this alert may also reject an associated NEW automatic supply request.'}</p><form onSubmit={e=>{e.preventDefault(); if(decision.type==='reject' && !reason.trim()) return; perform(`/api/ml/alerts/${decision.a.id}/${decision.type}`, decision.type==='reject'?{reason:reason.trim()}:null, 'Alert decision recorded.');}}>{decision.type==='reject' && <><label htmlFor="shortage-reason">Rejection reason (required)</label><textarea id="shortage-reason" value={reason} onChange={e=>setReason(e.target.value)} required maxLength={500} disabled={busy} /><small>Do not include unnecessary personal information.</small></>}<div className="recommendation-modal-actions"><button type="button" disabled={busy} onClick={()=>setDecision(null)}>Cancel</button><button type="submit" disabled={busy || loading || (decision.type==='reject'&&!reason.trim())}>{busy?'Saving…':'Confirm'}</button></div></form></section></div>}
    </div>;
}
