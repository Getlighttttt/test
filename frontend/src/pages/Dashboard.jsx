import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import './Tsd.css';
import './Dashboard.css';

const endpoints = {
    stock: '/api/dispecer/stock',
    deviations: '/api/dispecer/deviations',
    risk: '/api/ml/risk',
    alerts: '/api/ml/alerts',
    requests: '/api/ml/recommendations',
    maintenance: '/api/ai/dashboard',
    health: '/api/ai/health',
};
const fmt = value => value == null ? '—' : Number(value).toLocaleString('sk-SK');
function Metric({ label, value, warning }) {
    return <div className={`overview-metric ${warning && value > 0 ? 'overview-warning' : ''}`}><span>{label}</span><strong>{fmt(value)}</strong></div>;
}
export default function Dashboard() {
    const [data, setData] = useState({});
    const [errors, setErrors] = useState({});
    const [loading, setLoading] = useState(true);
    const [updated, setUpdated] = useState(null);
    const lock = useRef(false);
    const load = useCallback(async () => {
        if (lock.current) return;
        lock.current = true;
        setLoading(true);
        try {
            const results = await Promise.allSettled(Object.entries(endpoints).map(async ([key, url]) => {
                const result = await api(url);
                const objectExpected = key === 'maintenance' || key === 'health';
                if (!result.ok || (objectExpected ? !result.data || typeof result.data !== 'object' || Array.isArray(result.data) : !Array.isArray(result.data))) {
                    throw new Error(result.ok ? 'Invalid response' : `HTTP ${result.status}`);
                }
                return [key, result.data];
            }));
            const next = {}, failed = {};
            results.forEach((result, index) => {
                if (result.status === 'fulfilled') next[result.value[0]] = result.value[1];
                else failed[Object.keys(endpoints)[index]] = result.reason?.message || 'Unavailable';
            });
            // Do not display failed endpoints as zero or silently reuse stale data.
            setData(next);
            setErrors(failed);
            if (!Object.keys(failed).length) setUpdated(new Date());
        } finally { lock.current = false; setLoading(false); }
    }, []);
    useEffect(() => {
        load();
        const timer = setInterval(load, 30000);
        return () => clearInterval(timer);
    }, [load]);
    const stock = data.stock ?? [];
    const sum = key => data.stock ? stock.reduce((total, item) => total + Number(item[key] ?? 0), 0) : null;
    const critical = data.risk?.filter(p => p.isCritical).length;
    const openRequests = data.requests?.filter(r => ['NEW', 'IN_PROGRESS'].includes(r.status)).length;
    const maintenance = data.maintenance;
    const modelReady = data.health?.available === true && data.health?.service?.modelReady === true;
    const stockMetrics = [['At Storage', sum('inStorage')], ['On Lines', sum('onLine')], ['Receiving', sum('receiving')], ['Quarantine', sum('quarantine')], ['Deviations', data.deviations?.length]];
    return <div className="tsd dash operations-dashboard">
        <div className="overview-heading"><div><h1>Operations Dashboard</h1><p>Warehouse operations, material availability and equipment condition.</p></div><div className="overview-refresh"><button disabled={loading} onClick={load}>{loading ? 'Refreshing…' : 'Refresh'}</button><small>Auto-refresh: 30s<br />Last full refresh: {updated ? updated.toLocaleTimeString('sk-SK') : '—'}</small></div></div>
        {Object.keys(errors).length > 0 && <p className="error" role="alert">Some data is unavailable: {Object.entries(errors).map(([key, value]) => `${key} (${value})`).join(', ')}. Unavailable statistics are shown as —.</p>}
        <div className="tiles">{stockMetrics.map(([label, value]) => <div key={label} className={`tile ${label === 'Quarantine' && value > 0 ? 'tile-danger' : label === 'Deviations' && value > 0 ? 'tile-warn' : ''}`}><span>{label}</span><strong>{fmt(value)}</strong></div>)}</div>
        <h2 className="overview-section-title">AI Decision Support</h2>
        <div className="overview-ai-grid">
            <section className="card overview-ai-card">
                <div className="overview-card-heading"><h3>AI Material Shortage</h3><span className={`overview-status ${data.risk ? 'ready' : ''}`}>{data.risk ? 'Prediction API connected' : 'Prediction API unavailable'}</span></div>
                <p>Monitor shortage risk and automatically generated supply requests.</p>
                <div className="overview-metrics"><Metric label="Monitored pairs" value={data.risk?.length}/><Metric label="Critical predictions" value={critical} warning/><Metric label="Active alerts" value={data.alerts?.length} warning/><Metric label="Open AI requests" value={openRequests}/></div>
                <p className="overview-note">Latest stored predictions; verify actual material availability before acting.</p>
                <Link className="btn-link" to="/dashboard/material-shortage">Open Material Shortage →</Link>
            </section>
            <section className="card overview-ai-card">
                <div className="overview-card-heading"><h3>Predictive Maintenance</h3><span className={`overview-status ${modelReady ? 'ready' : ''}`}>{modelReady ? 'Model ready' : 'Model not confirmed ready'}</span></div>
                <p>Review equipment failure scores and preventive maintenance recommendations.</p>
                <div className="overview-metrics"><Metric label="Equipment monitored" value={maintenance?.equipmentMonitored}/><Metric label="High-risk equipment" value={maintenance?.highRiskEquipment} warning/><Metric label="Pending actions" value={maintenance?.pendingActions} warning/><Metric label="Completed maintenance" value={maintenance?.completedMaintenance}/></div>
                <p className="overview-note">Advisory AI; operational changes require human review.</p>
                <div className="row"><Link className="btn-link" to="/dashboard/maintenance">Open Maintenance →</Link><Link className="overview-text-link" to="/dashboard/maintenance/recommendations">Review actions</Link><Link className="overview-text-link" to="/dashboard/maintenance/ethics">Ethics &amp; Audit</Link></div>
            </section>
        </div>
        <section className="card"><h3>Stock Levels by Material</h3>
            {!data.stock ? <p>{loading ? 'Loading stock levels…' : 'Stock levels unavailable.'}</p> : stock.length === 0 ? <p>No stock available.</p> : <div className="overview-table-wrapper"><table><thead><tr>{['Code','Name','Storage','Lines','Receiving','Quarantine','Rework','Claim','Total','Unit'].map(label => <th key={label}>{label}</th>)}</tr></thead><tbody>{stock.map(s => <tr key={s.code}><td>{s.code}</td><td>{s.name}</td><td>{s.inStorage}</td><td>{s.onLine}</td><td>{s.receiving}</td><td className={s.quarantine > 0 ? 'error' : ''}>{s.quarantine}</td><td>{s.rework}</td><td>{s.claim}</td><td><strong>{s.total}</strong></td><td>{s.unit}</td></tr>)}</tbody></table></div>}
        </section>
        <section className="card"><h3>Quick Actions</h3><div className="row"><Link className="btn-link" to="/dashboard/deviations">Approve Deviations</Link><Link className="btn-link" to="/dashboard/quarantine">Resolve Quarantine</Link><Link className="btn-link" to="/dashboard/requests">Requests and Priorities</Link></div></section>
    </div>;
}
