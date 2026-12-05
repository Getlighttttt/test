
import { useState, useEffect, useCallback } from 'react';
import { maintenanceApi } from '../../services/maintenanceApi';
import { Link } from 'react-router-dom';

import '../Tsd.css';
import '../Dashboard.css';
import './Maintenance.css';

function MaintenanceDashboard() {
    const [dashboard, setDashboard] = useState(null);
    const [health, setHealth] = useState(null);

    const [loading, setLoading] = useState(true);
    const [running, setRunning] = useState(false);

    const [error, setError] = useState('');
    const [message, setMessage] = useState('');

    const loadDashboard = useCallback(async () => {
        setLoading(true);
        setError('');

        try {
            const [dashboardRes, healthRes] =
                await Promise.all([
                    maintenanceApi.getDashboard(),
                    maintenanceApi.getHealth()
                ]);

            if (dashboardRes.ok && dashboardRes.data) {
                setDashboard(dashboardRes.data);
            } else {
                setError(
                    'Unable to load maintenance dashboard.'
                );
            }

            if (healthRes.ok) {
                setHealth(healthRes.data);
            } else {
                setHealth({ available: false });
            }
        } catch {
            setError(
                'Unable to communicate with the backend.'
            );
            setHealth({ available: false });
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        loadDashboard();
    }, [loadDashboard]);

    const modelReady =
        health?.available === true &&
        health?.service?.modelReady === true;

    async function runAnalysis() {
        setRunning(true);
        setError('');
        setMessage('');

        try {
            const result =
                await maintenanceApi.predictAll();

            if (!result.ok) {
                const errorMessage =
                    result.data?.message ??
                    'Unable to analyse equipment.';

                await loadDashboard();
                setError(errorMessage);
                return;
            }

            await loadDashboard();

            setMessage(
                `Analysis finished. ` +
                `Analysed: ${result.data.analysed ?? 0}. ` +
                `Failed: ${result.data.failed ?? 0}.`
            );

            if (result.data.errors?.length > 0) {
                setError(
                    result.data.errors
                        .map(e => `${e.code}: ${e.error}`)
                        .join('; ')
                );
            }
        } catch {
            await loadDashboard();
            setError('AI maintenance request failed.');
        } finally {
            setRunning(false);
        }
    }

    function formatDate(value) {
        if (!value) return '—';

        return new Date(value).toLocaleString('sk-SK');
    }

    function getRiskClass(level) {
        return `maintenance-risk-${
            (level || 'unknown').toLowerCase()
        }`;
    }

    function renderRisk(level) {
        return (
            <span className={
                `maintenance-badge ${getRiskClass(level)}`
            }>
                {level ?? 'NOT ANALYSED'}
            </span>
        );
    }

    if (loading && !dashboard) {
        return (
            <div className="tsd dash maintenance-page">
                <h1>Predictive Maintenance</h1>
                <p>Loading maintenance dashboard...</p>
            </div>
        );
    }

    const equipment = dashboard?.riskOverview ?? [];
    const recommendations =
        dashboard?.recentRecommendations ?? [];

    const distribution = [
        {
            label: 'Low',
            value: dashboard?.riskDistribution?.low ?? 0,
            level: 'LOW'
        },
        {
            label: 'Medium',
            value: dashboard?.riskDistribution?.medium ?? 0,
            level: 'MEDIUM'
        },
        {
            label: 'High',
            value: dashboard?.riskDistribution?.high ?? 0,
            level: 'HIGH'
        },
        {
            label: 'Critical',
            value: dashboard?.riskDistribution?.critical ?? 0,
            level: 'CRITICAL'
        },
        {
            label: 'Not analysed',
            value: dashboard?.riskDistribution?.notAnalysed ?? 0,
            level: 'UNKNOWN'
        }
    ];

    const total = distribution.reduce(
        (sum, item) => sum + item.value,
        0
    );

    return (
        <div className="tsd dash maintenance-page">
            <h1>Predictive Maintenance</h1>

            <p className="maintenance-subtitle">
                AI-based equipment condition monitoring
                and preventive maintenance recommendations.
            </p>

            <div className="maintenance-service-status">
                <span className={
                    modelReady
                        ? 'maintenance-dot online'
                        : 'maintenance-dot offline'
                } />

                {modelReady
                    ? 'AI maintenance model ready'
                    : 'AI maintenance model unavailable'}

                {health?.service?.modelVersion && (
                    <small>
                        Model: {health.service.modelVersion}
                    </small>
                )}
            </div>

            {error && <p className="error">{error}</p>}

            {message && (
                <div className="maintenance-success">
                    {message}
                </div>
            )}

            <div className="tiles">
                <div className="tile">
                    <span>Equipment Monitored</span>
                    <strong>
                        {dashboard?.equipmentMonitored ?? '—'}
                    </strong>
                </div>

                <div className="tile tile-danger">
                    <span>High Risk Equipment</span>
                    <strong>
                        {dashboard?.highRiskEquipment ?? '—'}
                    </strong>
                </div>

                <div className="tile tile-warn">
                    <span>Pending Actions</span>
                    <strong>
                        {dashboard?.pendingActions ?? '—'}
                    </strong>
                </div>

                <div className="tile">
                    <span>Approved Actions</span>
                    <strong>
                        {dashboard?.approvedInProgress ?? '—'}
                    </strong>
                </div>

                <div className="tile">
                    <span>Completed Maintenance</span>
                    <strong>
                        {dashboard?.completedMaintenance ?? '—'}
                    </strong>
                </div>
            </div>

            <div className="maintenance-toolbar">
                <button
                    className="maintenance-primary"
                    onClick={runAnalysis}
                    disabled={
                        running || loading || !modelReady
                    }
                >
                    {running
                        ? 'Analysing equipment...'
                        : 'Run Analysis'}
                </button>

                <button
                    onClick={loadDashboard}
                    disabled={loading || running}
                >
                    {loading ? 'Refreshing...' : 'Refresh'}
                </button>
            </div>

            {dashboard && (
                <section className="card">
                    <h3>Risk Distribution</h3>

                    <div className="maintenance-distribution">
                        {distribution.map(item => (
                            <div
                                key={item.level}
                                className="maintenance-distribution-item"
                            >
                                <div className="maintenance-distribution-label">
                                    <span>{item.label}</span>
                                    <strong>{item.value}</strong>
                                </div>

                                <div className="maintenance-risk-track">
                                    <div
                                        className={
                                            `maintenance-risk-fill ${
                                                getRiskClass(item.level)
                                            }`
                                        }
                                        style={{
                                            width: `${
                                                total
                                                    ? item.value / total * 100
                                                    : 0
                                            }%`
                                        }}
                                    />
                                </div>
                            </div>
                        ))}
                    </div>
                </section>
            )}

            <section className="card">
                <h3>Equipment Risk Overview</h3>

                {equipment.length === 0 ? (
                    <p>No equipment data available.</p>
                ) : (
                    <div className="maintenance-table-wrapper">
                        <table>
                            <thead>
                                <tr>
                                    <th>Equipment</th>
                                    <th>Category</th>
                                    <th>Type</th>
                                    <th>Failure Risk</th>
                                    <th>Risk Level</th>
                                    <th>Pending Action</th>
                                    <th>Last Prediction</th>
                                </tr>
                            </thead>

                            <tbody>
                                {equipment.map(e => (
                                    <tr key={e.equipmentId}>
                                        <td>
                                            <Link
                                                className="maintenance-equipment-link"
                                                to={`/dashboard/maintenance/equipment?id=${e.equipmentId}`}
                                            >
                                                {e.code}
                                            </Link>

                                            <div className="maintenance-secondary">
                                                {e.name}
                                            </div>
                                        </td>

                                        <td>{e.category}</td>

                                        <td>{e.machineType}</td>

                                        <td>
                                            {e.riskPercent == null ? (
                                                '—'
                                            ) : (
                                                <div className="maintenance-risk-cell">
                                                    <strong>
                                                        {e.riskPercent.toFixed(1)}%
                                                    </strong>

                                                    <div className="maintenance-risk-track">
                                                        <div
                                                            className={
                                                                `maintenance-risk-fill ${
                                                                    getRiskClass(e.riskLevel)
                                                                }`
                                                            }
                                                            style={{
                                                                width: `${
                                                                    Math.max(
                                                                        0,
                                                                        Math.min(
                                                                            100,
                                                                            e.riskPercent
                                                                        )
                                                                    )
                                                                }%`
                                                            }}
                                                        />
                                                    </div>
                                                </div>
                                            )}
                                        </td>

                                        <td>
                                            {renderRisk(e.riskLevel)}
                                        </td>

                                        <td>
                                            {e.hasPendingAction
                                                ? 'Yes'
                                                : 'No'}
                                        </td>

                                        <td>
                                            {formatDate(e.predictedAt)}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            <section className="card">
                <h3>Recent Recommendations</h3>
                
                <div className="maintenance-toolbar">
                    <Link
                        className="maintenance-equipment-link"
                        to="/dashboard/maintenance/recommendations"
                    >
                        View All Recommendations →
                    </Link>
                </div>

                {recommendations.length === 0 ? (
                    <p>
                        No recommendations available.
                        Run equipment analysis first.
                    </p>
                ) : (
                    <div className="maintenance-table-wrapper">
                        <table>
                            <thead>
                                <tr>
                                    <th>Equipment</th>
                                    <th>Recommendation</th>
                                    <th>Priority</th>
                                    <th>Estimated Cost</th>
                                    <th>Downtime</th>
                                    <th>Status</th>
                                </tr>
                            </thead>

                            <tbody>
                                {recommendations.map(r => (
                                    <tr key={r.id}>
                                        <td>{r.equipmentCode}</td>

                                        <td>
                                            <strong>{r.title}</strong>
                                        </td>

                                        <td>{r.priority}</td>

                                        <td>
                                            {r.estimatedCostEur == null
                                                ? '—'
                                                : `€${r.estimatedCostEur.toFixed(2)}`}
                                        </td>

                                        <td>
                                            {r.estimatedDowntimeHours == null
                                                ? '—'
                                                : `${r.estimatedDowntimeHours} h`}
                                        </td>

                                        <td>
                                            <span className={
                                                `maintenance-status ${
                                                    r.status.toLowerCase()
                                                }`
                                            }>
                                                {r.status.replaceAll('_', ' ')}
                                            </span>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            <section className="card maintenance-notice">
                <h3>Responsible AI Notice</h3>

                <p>
                    Predictions are based on equipment
                    measurements and a model trained on the
                    synthetic AI4I 2020 dataset.
                </p>

                <p>
                    The model estimates failure risk for the
                    current equipment condition. It does not
                    predict the exact time of failure.
                </p>

                <p>
                    Maintenance recommendations are advisory.
                    Actions requiring approval must be reviewed
                    by a responsible human operator.
                </p>
            </section>
        </div>
    );
}

export default MaintenanceDashboard;
