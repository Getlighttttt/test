import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { maintenanceApi } from '../../services/maintenanceApi';
import FairnessChart from '../../components/maintenance/FairnessChart';
import '../Tsd.css';
import '../Dashboard.css';
import './Maintenance.css';

const principles = [
    { title: 'Transparency', description: 'SHAP explanations, model versions and documented limitations make predictions understandable.', link: '/dashboard/maintenance/equipment', linkText: 'View equipment explanations' },
    { title: 'Fairness', description: 'Group-specific evaluation and alert thresholds reduce differences in failure detection.' },
    { title: 'Accountability', description: 'Human approval, rejection and maintenance completion are recorded in an audit journal.', link: '/dashboard/maintenance/recommendations', linkText: 'Review recommendations' },
    { title: 'Privacy', description: 'The AI model processes technical measurements rather than personal employee information.' }
];
const PAGE_SIZE = 10;
const formatPercent = value => value == null ? '—' : `${(Number(value) * 100).toFixed(2)}%`;
const formatDate = value => value ? new Date(value).toLocaleString('sk-SK') : '—';
const readableAction = value => String(value ?? 'Unknown').replaceAll('_', ' ');
const sumMetric = (groups, key) => groups.reduce((sum, group) => sum + Number(group[key] ?? 0), 0);
function recallGap(groups) {
    const values = groups.map(g => g.Recall).filter(Number.isFinite);
    return values.length >= 2 ? (Math.max(...values) - Math.min(...values)) * 100 : null;
}
function Stat({ label, value }) {
    return <div><span>{label}</span><strong>{value ?? '—'}</strong></div>;
}

function AiEthics() {
    const [ethics, setEthics] = useState(null);
    const [audit, setAudit] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [actorFilter, setActorFilter] = useState('ALL');
    const [search, setSearch] = useState('');
    const [auditPage, setAuditPage] = useState(1);

    const loadData = useCallback(async () => {
        setLoading(true);
        setError('');
        const errors = [];
        const [ethicsResult, auditResult] = await Promise.allSettled([
            maintenanceApi.getEthics(), maintenanceApi.getAudit()
        ]);
        if (ethicsResult.status === 'fulfilled' && ethicsResult.value.ok && ethicsResult.value.data) {
            setEthics(ethicsResult.value.data);
        } else {
            setEthics(null);
            errors.push('Unable to load AI ethics information.');
        }
        if (auditResult.status === 'fulfilled' && auditResult.value.ok && Array.isArray(auditResult.value.data)) {
            setAudit(auditResult.value.data);
        } else {
            setAudit([]);
            errors.push('Unable to load the audit journal.');
        }
        setError(errors.join(' '));
        setLoading(false);
    }, []);
    useEffect(() => { loadData(); }, [loadData]);

    const model = ethics?.model;
    const fairness = model?.fairness;
    const oversight = ethics?.humanOversight;
    const policy = ethics?.dataPolicy;
    const before = fairness?.before ?? [];
    const after = fairness?.after ?? [];
    const gapBefore = recallGap(before);
    const gapAfter = recallGap(after);
    const gapReduction = gapBefore != null && gapAfter != null ? gapBefore - gapAfter : null;
    const relativeReduction = gapReduction != null && gapBefore > 0 ? gapReduction / gapBefore * 100 : null;
    const totalFailures = sumMetric(before, 'Failures');
    const missedBefore = sumMetric(before, 'Missed failures');
    const missedAfter = sumMetric(after, 'Missed failures');
    const falseAlarmsBefore = sumMetric(before, 'False alarms');
    const falseAlarmsAfter = sumMetric(after, 'False alarms');
    const recallBefore = totalFailures > 0 ? (totalFailures - missedBefore) / totalFailures : null;
    const recallAfter = totalFailures > 0 ? (totalFailures - missedAfter) / totalFailures : null;
    const pp = value => value == null ? '—' : `${value.toFixed(2)} pp`;

    const filteredAudit = audit.filter(entry => {
        const matchesActor = actorFilter === 'ALL' || entry.actorType === actorFilter;
        const query = search.trim().toLowerCase();
        return matchesActor && [entry.actor, entry.action, entry.equipmentCode, entry.details, entry.previousStatus, entry.newStatus, entry.predictionId, entry.recommendationId].some(value => String(value ?? '').toLowerCase().includes(query));
    });
    const pageCount = Math.max(1, Math.ceil(filteredAudit.length / PAGE_SIZE));
    const currentPage = Math.min(auditPage, pageCount);
    const displayedAudit = filteredAudit.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

    return (
        <div className="tsd dash maintenance-page">
            <h1>AI Ethics &amp; Audit</h1>
            <p className="maintenance-subtitle">Transparency, fairness, accountability and privacy in AI-assisted maintenance.</p>
            <div className="maintenance-toolbar"><button onClick={loadData} disabled={loading}>{loading ? 'Loading...' : 'Refresh'}</button></div>
            {error && <p className="error" role="alert">{error}</p>}

            <section className="card">
                <h3>Ethical-by-Design Principles</h3>
                <div className="ethics-principles-grid">
                    {principles.map(p => <article key={p.title} className="ethics-principle"><h4>{p.title}</h4><p>{p.description}</p>{p.link && <Link className="maintenance-equipment-link" to={p.link}>{p.linkText} →</Link>}</article>)}
                </div>
            </section>

            <section className="card">
                <h3>Model Transparency</h3>
                {!model ? <p>{loading ? 'Loading model information...' : ethics?.serviceError ?? 'Model information unavailable.'}</p> : <>
                    {ethics?.serviceAvailable === false && <p className="error">AI service unavailable.</p>}
                    <div className="maintenance-detail-grid">
                        <Stat label="Model Version" value={model.modelVersion} />
                        <Stat label="Algorithm" value={model.algorithm} />
                        <Stat label="Default Threshold" value={formatPercent(model.modelThreshold)} />
                        <Stat label="Safety Stop Threshold" value={formatPercent(model.safetyStopThreshold)} />
                    </div>
                    <h4>Training Dataset</h4><p>{model.dataset}</p>
                    <h4>Explainability Method</h4><p>{model.explainability}</p>
                    <h4>Model Input Features</h4>
                    <div className="ethics-feature-list">{(model.features ?? []).map(feature => <span key={feature}>{feature}</span>)}</div>
                    <div className="maintenance-warning-panel">
                        <strong>Model Limitations</strong>
                        <ul className="maintenance-reasons">{(model.limitations ?? []).map((item, index) => <li key={index}>{item}</li>)}</ul>
                        <p>AI4I product types and generic failure mechanisms are applied to simulated warehouse equipment. Diagnosis must be verified against the actual equipment design.</p>
                        <p>Model scores are not independently calibrated estimates of real-world failure probability.</p>
                    </div>
                </>}
            </section>

            <section className="card">
                <h3>Fairness &amp; Bias Mitigation</h3>
                <p className="maintenance-secondary">Performance is evaluated separately for AI4I product types L, M and H. This assesses technical group-level reliability, not demographic fairness.</p>
                {before.length > 0 && after.length > 0 ? <>
                    <div className="maintenance-detail-grid">
                        <Stat label="Recall Gap Before" value={pp(gapBefore)} />
                        <Stat label="Recall Gap After" value={pp(gapAfter)} />
                        <Stat label="Gap Reduction" value={pp(gapReduction)} />
                        <Stat label="Relative Gap Reduction" value={relativeReduction == null ? '—' : `${relativeReduction.toFixed(2)}%`} />
                    </div>
                    <FairnessChart fairness={fairness} />
                    <h4>Overall Impact of Bias Mitigation</h4>
                    <div className="maintenance-detail-grid">
                        <Stat label="Missed Failures Before" value={missedBefore} />
                        <Stat label="Missed Failures After" value={missedAfter} />
                        <Stat label="False Alarms Before" value={falseAlarmsBefore} />
                        <Stat label="False Alarms After" value={falseAlarmsAfter} />
                        <Stat label="Overall Recall Before" value={formatPercent(recallBefore)} />
                        <Stat label="Overall Recall After" value={formatPercent(recallAfter)} />
                    </div>
                    <p className="maintenance-secondary">Missed failures changed from {missedBefore} to {missedAfter}, and false alarms from {falseAlarmsBefore} to {falseAlarmsAfter}, across {totalFailures} failure samples in the evaluation dataset. Human review remains necessary to manage this trade-off.</p>
                    <h4>Group-Specific Alert Thresholds</h4>
                    <div className="maintenance-table-wrapper"><table>
                        <thead><tr><th>Type</th><th>Failure Samples</th><th>Before</th><th>After</th><th>Recall Before</th><th>Recall After</th></tr></thead>
                        <tbody>{before.map(group => { const updated = after.find(item => item.Type === group.Type); return <tr key={group.Type}><td>{group.Type}</td><td>{group.Failures}</td><td>{formatPercent(group.Threshold)}</td><td>{formatPercent(updated?.Threshold)}</td><td>{formatPercent(group.Recall)}</td><td>{formatPercent(updated?.Recall)}</td></tr>; })}</tbody>
                    </table></div>
                    <h4>Bias Mitigation Trade-offs</h4>
                    <div className="maintenance-table-wrapper"><table>
                        <thead><tr><th>Type</th><th>Precision Before</th><th>Precision After</th><th>Missed Failures Before</th><th>Missed Failures After</th><th>False Alarms Before</th><th>False Alarms After</th></tr></thead>
                        <tbody>{before.map(group => { const updated = after.find(item => item.Type === group.Type); return <tr key={group.Type}><td>{group.Type}</td><td>{formatPercent(group.Precision)}</td><td>{formatPercent(updated?.Precision)}</td><td>{group['Missed failures'] ?? '—'}</td><td>{updated?.['Missed failures'] ?? '—'}</td><td>{group['False alarms'] ?? '—'}</td><td>{updated?.['False alarms'] ?? '—'}</td></tr>; })}</tbody>
                    </table></div>
                    <div className="maintenance-info-panel">
                        <strong>Evaluation Method</strong><p>{fairness.method}</p>
                        <p>Lower alert thresholds can improve failure detection but may increase false alarms. These results describe the synthetic evaluation dataset, not verified warehouse performance.</p>
                        <p>Groups with few failure samples require additional evaluation. Thresholds should be validated on independent operational data.</p>
                    </div>
                </> : <p>Fairness metrics are unavailable.</p>}
            </section>

            <section className="card">
                <h3>Accountability &amp; Human Oversight</h3>
                <div className="maintenance-detail-grid">
                    <Stat label="Total Predictions" value={oversight?.totalPredictions} />
                    <Stat label="Approved / Completed" value={oversight?.approved} />
                    <Stat label="Rejected Recommendations" value={oversight?.rejected} />
                </div>
                <p>{oversight?.note}</p>
                <p>Maintenance AI does not execute physical equipment actions. The dispatcher reviews recommendations and records decisions. Actual maintenance requires appropriate technical personnel.</p>
                <Link className="maintenance-equipment-link" to="/dashboard/maintenance/recommendations">Open Maintenance Recommendations →</Link>
            </section>

            <section className="card">
                <h3>Privacy &amp; Data Governance</h3>
                {policy ? <div className="ethics-policy-list">
                    <div><h4>Purpose Limitation</h4><p>{policy.purpose}</p></div>
                    <div><h4>Data Minimization</h4><p>{policy.modelInputs}</p></div>
                    <div><h4>Personal Data</h4><p>{policy.personalDataStored}</p></div>
                    <div><h4>Storage Limitation</h4><p>Username pseudonymisation after {policy.retentionDays} days.</p><p>{policy.afterRetention}</p></div>
                    <div><h4>Access Control</h4><p>{policy.access}</p></div>
                </div> : <p>Data policy information unavailable.</p>}
                <h4>Data Governance Lifecycle</h4>
                <div className="ethics-lifecycle">{['Data collection', 'Validation', 'Model inference', 'Explanation', 'Human review', 'Audit & retention'].map((stage, index) => <div key={stage}><span>{index + 1}</span>{stage}</div>)}</div>
                <div className="maintenance-info-panel">
                    <strong>GDPR Design Considerations</strong>
                    <p>The system minimizes personal data processing and supports role-based access and storage limitation.</p>
                    <p>Pseudonymised records can still be personal data. A lawful basis, privacy notice and procedures for exercising data subject rights must be established before real-world deployment.</p>
                    <p>Consent mechanisms should be provided when consent is the appropriate lawful basis. Consent is not used as a substitute for mandatory operational accountability.</p>
                    <p>Production deployment additionally requires HTTPS, appropriate secret management and protection of administrative access.</p>
                </div>
            </section>

            <section className="card">
                <h3>Model Version History</h3>
                {(ethics?.modelVersions ?? []).length === 0 ? <p>No registered model versions.</p> : <div className="maintenance-table-wrapper"><table>
                    <thead><tr><th>Version</th><th>Algorithm</th><th>Threshold</th><th>Registered</th><th>Status</th></tr></thead>
                    <tbody>{ethics.modelVersions.map(v => <tr key={v.version}><td>{v.version}</td><td>{v.algorithm}</td><td>{formatPercent(v.threshold)}</td><td>{formatDate(v.registeredAt)}</td><td><span className={`maintenance-status ${v.isActive ? 'completed' : 'superseded'}`}>{v.isActive ? 'ACTIVE' : 'INACTIVE'}</span></td></tr>)}</tbody>
                </table></div>}
            </section>

            <section className="card">
                <h3>AI Audit Journal</h3>
                <p className="maintenance-secondary">Traceable AI-generated events, system events and human decisions.</p>
                <div className="recommendation-filters">
                    <div className="recommendation-field"><label htmlFor="audit-actor">Actor Type</label><select id="audit-actor" value={actorFilter} onChange={e => { setActorFilter(e.target.value); setAuditPage(1); }}><option value="ALL">All actors</option><option value="AI">AI</option><option value="USER">Human users</option><option value="SYSTEM">System</option></select></div>
                    <div className="recommendation-field"><label htmlFor="audit-search">Search Audit</label><input id="audit-search" type="search" placeholder="Equipment, actor or action..." value={search} onChange={e => { setSearch(e.target.value); setAuditPage(1); }} /></div>
                </div>
                <p className="maintenance-secondary">Showing {filteredAudit.length ? (currentPage - 1) * PAGE_SIZE + 1 : 0}–{Math.min(currentPage * PAGE_SIZE, filteredAudit.length)} of {filteredAudit.length} matching records ({audit.length} loaded).</p>
                {loading ? <p>Loading audit journal...</p> : filteredAudit.length === 0 ? <p>No matching audit records.</p> : <>
                    <div className="maintenance-table-wrapper"><table className="ethics-audit-table">
                        <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Equipment</th><th>Status Transition</th><th>Details</th></tr></thead>
                        <tbody>{displayedAudit.map(entry => <tr key={entry.id}>
                            <td>{formatDate(entry.timestamp)}</td>
                            <td><span className={`ethics-actor ${String(entry.actorType).toLowerCase()}`}>{entry.actorType}</span><div className="maintenance-secondary">{entry.actor}</div></td>
                            <td><strong>{readableAction(entry.action)}</strong>{entry.predictionId != null && <div className="maintenance-secondary">Prediction #{entry.predictionId}</div>}{entry.recommendationId != null && <div className="maintenance-secondary">Recommendation #{entry.recommendationId}</div>}</td>
                            <td>{entry.equipmentId != null ? <Link className="maintenance-equipment-link" to={`/dashboard/maintenance/equipment?id=${entry.equipmentId}`}>{entry.equipmentCode ?? entry.equipmentId}</Link> : '—'}</td>
                            <td>{entry.previousStatus || entry.newStatus ? `${entry.previousStatus ?? '—'} → ${entry.newStatus ?? '—'}` : '—'}</td>
                            <td>{entry.details ?? '—'}</td>
                        </tr>)}</tbody>
                    </table></div>
                    <div className="ethics-pagination">
                        <button disabled={currentPage <= 1} onClick={() => setAuditPage(currentPage - 1)}>Previous</button>
                        <span>Page {currentPage} of {pageCount}</span>
                        <button disabled={currentPage >= pageCount} onClick={() => setAuditPage(currentPage + 1)}>Next</button>
                    </div>
                </>}
            </section>

            <section className="card maintenance-notice">
                <h3>Responsible Use</h3>
                <p>This system is an academic prototype. It supports ethical decision-making but does not demonstrate certified GDPR compliance or industrial safety certification.</p>
            </section>
        </div>
    );
}
export default AiEthics;
