
import { useState, useEffect, useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { maintenanceApi } from '../../services/maintenanceApi';
import ShapChart from '../../components/maintenance/ShapChart';
import { formatDeadline } from '../../services/maintenanceFormatters';

import '../Tsd.css';
import '../Dashboard.css';
import './Maintenance.css';

const fields = [
    {
        key: 'airTemperatureK',
        label: 'Air Temperature',
        unit: 'K',
        min: 250,
        max: 350
    },
    {
        key: 'processTemperatureK',
        label: 'Process Temperature',
        unit: 'K',
        min: 250,
        max: 380
    },
    {
        key: 'rotationalSpeedRpm',
        label: 'Rotational Speed',
        unit: 'RPM',
        min: 0,
        max: 5000
    },
    {
        key: 'torqueNm',
        label: 'Torque',
        unit: 'Nm',
        min: 0,
        max: 150
    },
    {
        key: 'toolWearMin',
        label: 'Tool Wear',
        unit: 'min',
        min: 0,
        max: 500
    }
];

function readingToForm(reading) {
    return Object.fromEntries(
        fields.map(f => [
            f.key,
            reading?.[f.key] ?? ''
        ])
    );
}

function formatDate(value) {
    return value
        ? new Date(value).toLocaleString('sk-SK')
        : '—';
}

function formatMoney(value) {
    return value == null
        ? '—'
        : `€${Number(value).toFixed(2)}`;
}

function RiskBadge({ level }) {
    return (
        <span className={
            `maintenance-badge maintenance-risk-${
                (level || 'unknown').toLowerCase()
            }`
        }>
            {level ?? 'NOT ANALYSED'}
        </span>
    );
}

function EquipmentAnalysis() {
    const [searchParams] = useSearchParams();

    const [equipment, setEquipment] = useState([]);
    const [selectedId, setSelectedId] = useState('');

    const [details, setDetails] = useState(null);
    const [reading, setReading] = useState(
        readingToForm(null)
    );

    const [editing, setEditing] = useState(false);
    const [loading, setLoading] = useState(true);
    const [detailLoading, setDetailLoading] = useState(false);
    const [running, setRunning] = useState(false);

    const [error, setError] = useState('');
    const [message, setMessage] = useState('');

    const requestedId = searchParams.get('id');

    useEffect(() => {
        let cancelled = false;

        async function loadEquipment() {
            setLoading(true);

            try {
                const result =
                    await maintenanceApi.getEquipment();

                if (cancelled) return;

                if (!result.ok ||
                    !Array.isArray(result.data)) {
                    setError(
                        'Unable to load equipment.'
                    );
                    return;
                }

                setEquipment(result.data);

                const requested = result.data.find(
                    e => String(e.id) === requestedId
                );

                setSelectedId(
                    String(
                        requested?.id ??
                        result.data[0]?.id ??
                        ''
                    )
                );
            } catch {
                if (!cancelled) {
                    setError('Equipment API is unavailable.');
                }
            } finally {
                if (!cancelled) setLoading(false);
            }
        }

        loadEquipment();

        return () => {
            cancelled = true;
        };
    }, [requestedId]);

    const loadDetails = useCallback(async (id) => {
        const result =
            await maintenanceApi.getEquipmentDetails(id);

        if (!result.ok || !result.data?.equipment) {
            throw new Error(
                result.data?.message ??
                'Unable to load equipment details.'
            );
        }

        return result.data;
    }, []);

    useEffect(() => {
        if (!selectedId) return;

        let cancelled = false;

        setDetailLoading(true);
        setError('');
        setMessage('');
        setDetails(null);
        setEditing(false);

        loadDetails(selectedId)
            .then(data => {
                if (cancelled) return;

                setDetails(data);
                setReading(
                    readingToForm(data.latestReading)
                );
            })
            .catch(err => {
                if (!cancelled) {
                    setError(err.message);
                }
            })
            .finally(() => {
                if (!cancelled) {
                    setDetailLoading(false);
                }
            });

        return () => {
            cancelled = true;
        };
    }, [selectedId, loadDetails]);

    function updateReading(key, value) {
        setReading(prev => ({
            ...prev,
            [key]: value
        }));
    }

    function validateReading() {
        for (const field of fields) {
            const raw = reading[field.key];
            const value = Number(raw);

            if (
                String(raw).trim() === '' ||
                !Number.isFinite(value) ||
                value < field.min ||
                value > field.max
            ) {
                return (
                    `${field.label} must be between ` +
                    `${field.min} and ${field.max} ` +
                    `${field.unit}.`
                );
            }
        }

        return null;
    }

    async function runAnalysis() {
        if (!selectedId || running) return;

        setError('');
        setMessage('');

        let payload = null;

        if (editing) {
            const validationError = validateReading();

            if (validationError) {
                setError(validationError);
                return;
            }

            payload = Object.fromEntries(
                fields.map(f => [
                    f.key,
                    Number(reading[f.key])
                ])
            );
        }

        setRunning(true);

        try {
            const result = await maintenanceApi.predict(
                Number(selectedId),
                payload
            );

            if (!result.ok) {
                setError(
                    result.data?.message ??
                    'Equipment analysis failed.'
                );

                return;
            }

            // Immediately display the persisted AI response.
            setDetails(prev => ({
                ...prev,
                latestPrediction: result.data.prediction,
                aiResult: result.data.aiResult,
                recommendation: result.data.recommendation
            }));

            setEditing(false);
            setMessage(
                'Analysis completed. Prediction and ' +
                'recommendation saved successfully.'
            );

            // Reload the authoritative data from the database.
            try {
                const updated =
                    await loadDetails(selectedId);

                setDetails(updated);
                setReading(
                    readingToForm(updated.latestReading)
                );
            } catch {
                setError(
                    'Prediction was saved, but refreshing ' +
                    'equipment details failed.'
                );
            }
        } catch {
            setError(
                'AI service request failed. Refresh the ' +
                'equipment details before trying again.'
            );
        } finally {
            setRunning(false);
        }
    }

    const prediction = details?.latestPrediction;
    const aiResult = details?.aiResult;
    const recommendation = details?.recommendation;
    const oversight = aiResult?.humanOversight;

    const alternatives =
        aiResult?.recommendation?.alternatives ?? [];

    if (loading) {
        return <p>Loading equipment...</p>;
    }

    return (
        <div className="tsd dash maintenance-page">
            <h1>Equipment Analysis</h1>

            <p className="maintenance-subtitle">
                Analyse individual equipment, investigate
                failure risks and understand AI recommendations.
            </p>

            {error && <p className="error">{error}</p>}

            {message && (
                <div className="maintenance-success">
                    {message}
                </div>
            )}

            <section className="card">
                <h3>Select Equipment</h3>

                <select
                    className="maintenance-select"
                    value={selectedId}
                    disabled={running}
                    onChange={e =>
                        setSelectedId(e.target.value)
                    }
                >
                    {equipment.length === 0 && (
                        <option value="">
                            No equipment available
                        </option>
                    )}

                    {equipment.map(e => (
                        <option key={e.id} value={e.id}>
                            {e.code} — {e.name}
                        </option>
                    ))}
                </select>

                {details?.equipment && (
                    <div className="maintenance-equipment-meta">
                        <span>
                            Category: {details.equipment.category}
                        </span>

                        <span>
                            AI4I Type: {details.equipment.machineType}
                        </span>
                    </div>
                )}
            </section>

            {detailLoading && (
                <p>Loading equipment details...</p>
            )}

            {details && !detailLoading && (
                <>
                    <section className="card">
                        <h3>Sensor Measurements</h3>

                        <div className="maintenance-secondary">
                            Source: {
                                details.latestReading?.source ??
                                'Unknown'
                            }
                            {' · '}
                            Recorded: {
                                formatDate(
                                    details.latestReading?.recordedAt
                                )
                            }
                        </div>

                        <div className="maintenance-reading-grid">
                            {fields.map(f => (
                                <div
                                    key={f.key}
                                    className="maintenance-reading"
                                >
                                    <label htmlFor={f.key}>
                                        {f.label} ({f.unit})
                                    </label>

                                    <input
                                        id={f.key}
                                        type="number"
                                        step="any"
                                        min={f.min}
                                        max={f.max}
                                        value={reading[f.key]}
                                        disabled={!editing || running}
                                        onChange={e =>
                                            updateReading(
                                                f.key,
                                                e.target.value
                                            )
                                        }
                                    />

                                    {editing && (
                                        <small>
                                            Range: {f.min}–{f.max} {f.unit}
                                        </small>
                                    )}
                                </div>
                            ))}
                        </div>

                        <div className="maintenance-toolbar">
                            <button
                                className="maintenance-primary"
                                onClick={runAnalysis}
                                disabled={
                                    running ||
                                    (!editing &&
                                        !details.latestReading)
                                }
                            >
                                {running
                                    ? 'Analysing equipment...'
                                    : editing
                                        ? 'Save Reading & Analyse'
                                        : 'Run Analysis'}
                            </button>

                            {!editing ? (
                                <button
                                    disabled={running}
                                    onClick={() =>
                                        setEditing(true)
                                    }
                                >
                                    Edit Measurements
                                </button>
                            ) : (
                                <button
                                    disabled={running}
                                    onClick={() => {
                                        setReading(
                                            readingToForm(
                                                details.latestReading
                                            )
                                        );
                                        setEditing(false);
                                    }}
                                >
                                    Cancel Editing
                                </button>
                            )}
                        </div>

                        <p className="maintenance-secondary">
                            Measurements are synthetic or manually
                            entered for demonstration purposes.
                            Accepted input ranges do not guarantee
                            reliable predictions outside the
                            training data distribution.
                        </p>
                    </section>

                    {!prediction && (
                        <section className="card">
                            <p>
                                This equipment has not been
                                analysed yet. Run analysis
                                to generate a prediction.
                            </p>
                        </section>
                    )}

                    {prediction && (
                        <section className="card">
                            <h3>AI Prediction Result</h3>

                            <div className="maintenance-prediction-header">
                                <div>
                                    <span className="maintenance-secondary">
                                        Estimated failure risk
                                    </span>

                                    <div className="maintenance-big-risk">
                                        {prediction.riskPercent.toFixed(1)}%
                                    </div>
                                </div>

                                <RiskBadge
                                    level={prediction.riskLevel}
                                />
                            </div>

                            <div className="maintenance-risk-track">
                                <div
                                    className={
                                        `maintenance-risk-fill maintenance-risk-${
                                            prediction.riskLevel.toLowerCase()
                                        }`
                                    }
                                    style={{
                                        width: `${
                                            Math.min(
                                                100,
                                                Math.max(
                                                    0,
                                                    prediction.riskPercent
                                                )
                                            )
                                        }%`
                                    }}
                                />
                            </div>

                            <div className="maintenance-detail-grid">
                                <div>
                                    <span>Failure Alert</span>
                                    <strong>
                                        {prediction.predictedFailure
                                            ? 'Triggered'
                                            : 'Not triggered'}
                                    </strong>
                                </div>

                                <div>
                                    <span>Type-specific threshold</span>
                                    <strong>
                                        {(
                                            prediction.alertThreshold * 100
                                        ).toFixed(1)}%
                                    </strong>
                                </div>

                                <div>
                                    <span>Model Version</span>
                                    <strong>
                                        {prediction.modelVersion ?? '—'}
                                    </strong>
                                </div>

                                <div>
                                    <span>Prediction Time</span>
                                    <strong>
                                        {formatDate(
                                            prediction.predictedAt
                                        )}
                                    </strong>
                                </div>
                            </div>

                            <p className="maintenance-secondary">
                                Risk refers to the current
                                equipment condition, not the
                                exact time until failure.
                            </p>
                        </section>
                    )}

                    {aiResult?.explanation && (
                        <section className="card">
                            <h3>Explainable AI — SHAP</h3>

                            <p className="maintenance-secondary">
                                Factors contributing to the
                                predicted equipment failure risk.
                            </p>

                            <ShapChart
                                explanation={
                                    aiResult.explanation
                                }
                            />
                        </section>
                    )}

                    {aiResult?.diagnosis && (
                        <section className="card">
                            <h3>Potential Failure Diagnosis</h3>

                            <div className="maintenance-diagnosis">
                                <h4>
                                    {aiResult.diagnosis.name ??
                                        'Unknown failure mode'}
                                </h4>

                                <p>
                                    {aiResult.diagnosis.basis}
                                </p>

                                <strong>Suggested measure</strong>

                                <p>
                                    {aiResult.diagnosis.measure}
                                </p>
                            </div>

                            <p className="maintenance-secondary">
                                This is a suggested diagnosis,
                                not a confirmed physical fault.
                            </p>
                        </section>
                    )}

                    {recommendation && (
                        <section className="card">
                            <h3>Maintenance Recommendation</h3>

                            <div className="maintenance-recommendation-heading">
                                <h4>{recommendation.title}</h4>

                                <span className={
                                    `maintenance-status ${
                                        recommendation.status.toLowerCase()
                                    }`
                                }>
                                    {
                                        recommendation.status
                                            .replaceAll('_', ' ')
                                    }
                                </span>
                            </div>

                            <p>{recommendation.description}</p>

                            <div className="maintenance-detail-grid">
                                <div>
                                    <span>Estimated Cost</span>
                                    <strong>
                                        {formatMoney(
                                            recommendation.estimatedCostEur
                                        )}
                                    </strong>
                                </div>

                                <div>
                                    <span>Estimated Downtime</span>
                                    <strong>
                                        {
                                            recommendation.estimatedDowntimeHours
                                        } h
                                    </strong>
                                </div>

                                <div>
                                    <span>Priority</span>
                                    <strong>
                                        {recommendation.priority} / 5
                                    </strong>
                                </div>

                                <div>
                                    <span>Deadline</span>
                                    <strong>
                                        {formatDeadline(recommendation.deadlineHours)}
                                    </strong>
                                </div>

                                <div>
                                    <span>Expected Saving</span>
                                    <strong>
                                        {formatMoney(
                                            recommendation.expectedSavingEur
                                        )}
                                    </strong>
                                </div>
                            </div>

                            {aiResult?.recommendation?.rationale
                                ?.length > 0 && (
                                <>
                                    <h4>Decision Rationale</h4>

                                    <ul className="maintenance-reasons">
                                        {aiResult.recommendation.rationale
                                            .map((reason, i) => (
                                                <li key={i}>
                                                    {reason}
                                                </li>
                                            ))}
                                    </ul>
                                </>
                            )}

                            {alternatives.length > 0 && (
                                <>
                                    <h4>Alternative Actions</h4>

                                    <div className="maintenance-table-wrapper">
                                        <table>
                                            <thead>
                                                <tr>
                                                    <th>Action</th>
                                                    <th>Expected Cost</th>
                                                </tr>
                                            </thead>

                                            <tbody>
                                                {alternatives.map((a, i) => (
                                                    <tr key={i}>
                                                        <td>
                                                            {
                                                                a.title ??
                                                                a.action ??
                                                                '—'
                                                            }
                                                        </td>

                                                        <td>
                                                            {formatMoney(
                                                                a.expectedCostEur
                                                            )}
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                </>
                            )}

                            <p className="maintenance-secondary">
                                Costs, savings and downtime are
                                illustrative engineering assumptions.
                                They are not verified financial estimates.
                            </p>
                            <div className="maintenance-toolbar">
                                <Link
                                    className="maintenance-equipment-link"
                                    to="/dashboard/maintenance/recommendations"
                                >
                                    Open Maintenance Recommendations →
                                </Link>
                            </div>
                        </section>
                    )}

                    {oversight && (
                        <section className="card">
                            <h3>Human Oversight</h3>

                            <div className={
                                oversight.requiresApproval
                                    ? 'maintenance-warning-panel'
                                    : 'maintenance-info-panel'
                            }>
                                <strong>
                                    {oversight.requiresApproval
                                        ? 'Human review required'
                                        : 'Informational recommendation'}
                                </strong>

                                <ul className="maintenance-reasons">
                                    {(oversight.reasons ?? [])
                                        .map((reason, i) => (
                                            <li key={i}>{reason}</li>
                                        ))}
                                </ul>

                                {(oversight.flags ?? [])
                                    .map(flag => (
                                        <span
                                            key={flag}
                                            className="maintenance-flag"
                                        >
                                            {
                                                flag.replaceAll('_', ' ')
                                            }
                                        </span>
                                    ))}

                                <p>{oversight.note}</p>
                            </div>
                        </section>
                    )}

                    <section className="card">
                        <h3>Prediction History</h3>

                        {(details.history ?? []).length === 0 ? (
                            <p>No previous predictions.</p>
                        ) : (
                            <div className="maintenance-table-wrapper">
                                <table>
                                    <thead>
                                        <tr>
                                            <th>Prediction ID</th>
                                            <th>Time</th>
                                            <th>Risk</th>
                                            <th>Level</th>
                                            <th>Model</th>
                                        </tr>
                                    </thead>

                                    <tbody>
                                        {details.history.map(p => (
                                            <tr key={p.id}>
                                                <td>#{p.id}</td>

                                                <td>
                                                    {formatDate(
                                                        p.predictedAt
                                                    )}
                                                </td>

                                                <td>
                                                    {p.riskPercent.toFixed(1)}%
                                                </td>

                                                <td>
                                                    <RiskBadge
                                                        level={p.riskLevel}
                                                    />
                                                </td>

                                                <td>{p.modelVersion}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </section>
                </>
            )}
        </div>
    );
}

export default EquipmentAnalysis;
