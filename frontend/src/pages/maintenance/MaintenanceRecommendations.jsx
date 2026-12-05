
import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { maintenanceApi } from '../../services/maintenanceApi';
import { formatDeadline } from '../../services/maintenanceFormatters';

import '../Tsd.css';
import '../Dashboard.css';
import './Maintenance.css';

const statuses = [
    { value: 'ALL', label: 'All recommendations' },
    { value: 'PENDING_APPROVAL', label: 'Pending approval' },
    { value: 'APPROVED', label: 'Approved' },
    { value: 'REJECTED', label: 'Rejected' },
    { value: 'COMPLETED', label: 'Completed' },
    { value: 'INFORMATIONAL', label: 'Informational' },
    { value: 'SUPERSEDED', label: 'Superseded' }
];

function formatMoney(value) {
    return value == null
        ? '—'
        : `€${Number(value).toFixed(2)}`;
}

function formatDate(value) {
    return value
        ? new Date(value).toLocaleString('sk-SK')
        : '—';
}

function StatusBadge({ status }) {
    return (
        <span className={
            `maintenance-status ${status.toLowerCase()}`
        }>
            {status.replaceAll('_', ' ')}
        </span>
    );
}

function MaintenanceRecommendations() {
    const [recommendations, setRecommendations] =
        useState([]);

    const [dashboard, setDashboard] = useState(null);

    const [statusFilter, setStatusFilter] =
        useState('ALL');

    const [search, setSearch] = useState('');
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);

    const [error, setError] = useState('');
    const [message, setMessage] = useState('');

    const [decision, setDecision] = useState(null);
    const [decisionText, setDecisionText] = useState('');

    const loadRecommendations = useCallback(async () => {
        setLoading(true);
        setError('');

        try {
            const [recRes, dashRes] =
                await Promise.all([
                    maintenanceApi.getRecommendations(
                        statusFilter === 'ALL'
                            ? ''
                            : statusFilter
                    ),
                    maintenanceApi.getDashboard()
                ]);

            if (
                !recRes.ok ||
                !Array.isArray(recRes.data)
            ) {
                throw new Error(
                    recRes.data?.message ??
                    'Unable to load recommendations.'
                );
            }

            setRecommendations(recRes.data);

            setDashboard(
                dashRes.ok ? dashRes.data : null
            );

        } catch (err) {
            setRecommendations([]);
            setDashboard(null);
            setError(err.message ??
                'Unable to communicate with backend.');
        } finally {
            setLoading(false);
        }
    }, [statusFilter]);

    useEffect(() => {
        loadRecommendations();
    }, [loadRecommendations]);

    function openDecision(recommendation, action) {
        setDecision({
            recommendation,
            action
        });

        setDecisionText('');
        setError('');
        setMessage('');
    }

    function closeDecision() {
        if (submitting) return;

        setDecision(null);
        setDecisionText('');
    }

    async function submitDecision(event) {
        event.preventDefault();

        if (!decision || submitting) return;

        const text = decisionText.trim();

        if (
            decision.action === 'reject' &&
            text.length < 3
        ) {
            setError(
                'Please provide a rejection reason ' +
                'of at least 3 characters.'
            );
            return;
        }

        setSubmitting(true);
        setError('');
        setMessage('');

        const id = decision.recommendation.id;
        const action = decision.action;

        try {
            let result;

            if (action === 'approve') {
                result =
                    await maintenanceApi
                        .approveRecommendation(id, text);
            } else if (action === 'reject') {
                result =
                    await maintenanceApi
                        .rejectRecommendation(id, text);
            } else if (action === 'complete') {
                result =
                    await maintenanceApi
                        .completeRecommendation(id, text);
            }

            if (!result?.ok) {
                const failureMessage =
                    result?.data?.message ??
                    'Unable to save decision.';

                if (
                    result?.status === 409 ||
                    result?.status === 404
                ) {
                    setDecision(null);
                    setDecisionText('');

                    await loadRecommendations();
                }

                setError(failureMessage);
                return;
            }

            setDecision(null);
            setDecisionText('');

            await loadRecommendations();

            const messages = {
                approve:
                    'Recommendation approved successfully.',
                reject:
                    'Recommendation rejected successfully.',
                complete:
                    'Maintenance marked as completed.'
            };

            setMessage(messages[action]);

        } catch {
            setDecision(null);
            await loadRecommendations();

            setError(
                'The request could not be confirmed. ' +
                'Check the current status before retrying.'
            );
        } finally {
            setSubmitting(false);
        }
    }

    const filteredRecommendations =
        recommendations.filter(r => {
            const query = search.trim().toLowerCase();

            if (!query) return true;

            return [
                r.equipmentCode,
                r.equipmentName,
                r.title,
                r.description,
                r.actionType
            ].some(value =>
                String(value ?? '')
                    .toLowerCase()
                    .includes(query)
            );
        });

    const decisionTitles = {
        approve: 'Approve Recommendation',
        reject: 'Reject Recommendation',
        complete: 'Complete Maintenance'
    };

    return (
        <div className="tsd dash maintenance-page">
            <h1>Maintenance Recommendations</h1>

            <p className="maintenance-subtitle">
                Review AI-generated preventive measures,
                evaluate their impact and record
                responsible human decisions.
            </p>

            {error && (
                <p className="error" role="alert">
                    {error}
                </p>
            )}

            {message && (
                <div
                    className="maintenance-success"
                    role="status"
                >
                    {message}
                </div>
            )}

            <div className="tiles">
                <div className="tile tile-warn">
                    <span>Pending Approval</span>
                    <strong>
                        {dashboard?.pendingActions ?? '—'}
                    </strong>
                </div>

                <div className="tile">
                    <span>Approved / In Progress</span>
                    <strong>
                        {
                            dashboard?.approvedInProgress
                                ?? '—'
                        }
                    </strong>
                </div>

                <div className="tile">
                    <span>Completed Maintenance</span>
                    <strong>
                        {
                            dashboard?.completedMaintenance
                                ?? '—'
                        }
                    </strong>
                </div>
            </div>

            <section className="card">
                <h3>Filter Recommendations</h3>

                <div className="recommendation-filters">
                    <div className="recommendation-field">
                        <label htmlFor="status-filter">
                            Status
                        </label>

                        <select
                            id="status-filter"
                            value={statusFilter}
                            disabled={submitting}
                            onChange={e =>
                                setStatusFilter(e.target.value)
                            }
                        >
                            {statuses.map(status => (
                                <option
                                    key={status.value}
                                    value={status.value}
                                >
                                    {status.label}
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="recommendation-field">
                        <label htmlFor="equipment-search">
                            Search
                        </label>

                        <input
                            id="equipment-search"
                            type="search"
                            placeholder="Equipment or recommendation..."
                            value={search}
                            onChange={e =>
                                setSearch(e.target.value)
                            }
                        />
                    </div>

                    <button
                        onClick={loadRecommendations}
                        disabled={loading || submitting}
                    >
                        {loading ? 'Loading...' : 'Refresh'}
                    </button>
                </div>

                <p className="maintenance-secondary">
                    Showing {filteredRecommendations.length}
                    {' '}recommendations from the latest
                    records returned by the API.
                </p>
            </section>

            {loading ? (
                <section className="card">
                    <p>Loading recommendations...</p>
                </section>
            ) : filteredRecommendations.length === 0 ? (
                <section className="card">
                    <p>No matching recommendations.</p>
                </section>
            ) : (
                filteredRecommendations.map(r => (
                    <section
                        key={r.id}
                        className={
                            `card recommendation-card ${
                                r.status === 'PENDING_APPROVAL'
                                    ? 'recommendation-pending'
                                    : ''
                            }`
                        }
                    >
                        <div className="recommendation-top">
                            <div>
                                <Link
                                    className="maintenance-equipment-link"
                                    to={
                                        `/dashboard/maintenance/equipment?id=${r.equipmentId}`
                                    }
                                >
                                    {
                                        r.equipmentCode ??
                                        `Equipment #${r.equipmentId}`
                                    }
                                </Link>

                                <div className="maintenance-secondary">
                                    {r.equipmentName}
                                </div>
                            </div>

                            <StatusBadge status={r.status} />
                        </div>

                        <h3 className="recommendation-title">
                            {r.title}
                        </h3>

                        <p>{r.description}</p>

                        <div className="recommendation-meta">
                            <span>
                                Recommendation #{r.id}
                            </span>

                            <span>
                                Prediction #{r.predictionId}
                            </span>

                            <span>
                                Created: {
                                    formatDate(r.createdAt)
                                }
                            </span>
                        </div>

                        <div className="maintenance-detail-grid">
                            <div>
                                <span>Priority</span>
                                <strong>{r.priority} / 5</strong>
                            </div>

                            <div>
                                <span>Estimated Cost</span>
                                <strong>
                                    {formatMoney(
                                        r.estimatedCostEur
                                    )}
                                </strong>
                            </div>

                            <div>
                                <span>Estimated Downtime</span>
                                <strong>
                                    {
                                        r.estimatedDowntimeHours
                                            ?? '—'
                                    } h
                                </strong>
                            </div>

                            <div>
                                <span>Deadline</span>
                                <strong>
                                    {formatDeadline(r.deadlineHours)}
                                </strong>
                            </div>

                            <div>
                                <span>Expected Saving</span>
                                <strong>
                                    {formatMoney(
                                        r.expectedSavingEur
                                    )}
                                </strong>
                            </div>
                        </div>

                        {r.oversightNotes && (
                            <div className={
                                r.requiresApproval
                                    ? 'maintenance-warning-panel'
                                    : 'maintenance-info-panel'
                            }>
                                <strong>
                                    {r.requiresApproval
                                        ? 'Human review required at prediction time'
                                        : 'Advisory information'}
                                </strong>

                                <p>{r.oversightNotes}</p>
                            </div>
                        )}

                        {r.decidedAt && (
                            <div className="recommendation-decision-info">
                                <h4>Recorded Human Decision</h4>

                                <p>
                                    <strong>Decided by: </strong>
                                    {r.decidedBy ?? '—'}
                                </p>

                                <p>
                                    <strong>Decision time: </strong>
                                    {formatDate(r.decidedAt)}
                                </p>

                                {r.decisionReason && (
                                    <p>
                                        <strong>Comment / reason: </strong>
                                        {r.decisionReason}
                                    </p>
                                )}
                            </div>
                        )}

                        <div className="recommendation-actions">
                            {r.status === 'PENDING_APPROVAL' && (
                                <>
                                    <button
                                        className="recommendation-approve"
                                        disabled={submitting}
                                        onClick={() =>
                                            openDecision(
                                                r,
                                                'approve'
                                            )
                                        }
                                    >
                                        Approve
                                    </button>

                                    <button
                                        className="recommendation-reject"
                                        disabled={submitting}
                                        onClick={() =>
                                            openDecision(
                                                r,
                                                'reject'
                                            )
                                        }
                                    >
                                        Reject
                                    </button>
                                </>
                            )}

                            {r.status === 'APPROVED' && (
                                <button
                                    className="recommendation-approve"
                                    disabled={submitting}
                                    onClick={() =>
                                        openDecision(
                                            r,
                                            'complete'
                                        )
                                    }
                                >
                                    Mark Maintenance Completed
                                </button>
                            )}

                            {r.status === 'INFORMATIONAL' && (
                                <span className="maintenance-secondary">
                                    No approval required.
                                </span>
                            )}

                            {r.status === 'SUPERSEDED' && (
                                <span className="maintenance-secondary">
                                    Replaced by a newer prediction.
                                </span>
                            )}

                            {r.status === 'COMPLETED' && (
                                <span className="maintenance-secondary">
                                    Maintenance completion recorded.
                                </span>
                            )}

                            {r.status === 'REJECTED' && (
                                <span className="maintenance-secondary">
                                    Rejection recorded.
                                </span>
                            )}

                            <Link
                                className="maintenance-equipment-link"
                                to={
                                    `/dashboard/maintenance/equipment?id=${r.equipmentId}`
                                }
                            >
                                View Latest Equipment Analysis
                            </Link>
                        </div>

                        <p className="maintenance-secondary">
                            Estimated costs and savings are
                            illustrative. AI recommendations
                            require appropriate technical review.
                        </p>
                    </section>
                ))
            )}

            {decision && (
                <div className="recommendation-modal-overlay">
                    <section
                        className="recommendation-modal"
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="decision-title"
                    >
                        <h2 id="decision-title">
                            {decisionTitles[decision.action]}
                        </h2>

                        <p>
                            <strong>
                                {
                                    decision.recommendation
                                        .equipmentCode
                                }
                            </strong>
                            {' — '}
                            {decision.recommendation.title}
                        </p>

                        {decision.action === 'approve' && (
                            <p>
                                Confirm that the proposed
                                maintenance action has been
                                reviewed and approved.
                                Approval does not automatically
                                operate or stop equipment.
                            </p>
                        )}

                        {decision.action === 'reject' && (
                            <p>
                                Explain why you disagree
                                with the recommendation.
                                Your reason will be recorded
                                in the audit history.
                            </p>
                        )}

                        {decision.action === 'complete' && (
                            <p>
                                Confirm only after the
                                approved maintenance has
                                actually been performed.
                            </p>
                        )}

                        <form onSubmit={submitDecision}>
                            <label htmlFor="decision-text">
                                {decision.action === 'reject'
                                    ? 'Rejection reason (required)'
                                    : decision.action === 'complete'
                                        ? 'Maintenance notes (optional)'
                                        : 'Approval comment (optional)'}
                            </label>

                            <textarea
                                id="decision-text"
                                value={decisionText}
                                onChange={e =>
                                    setDecisionText(
                                        e.target.value
                                    )
                                }
                                rows={4}
                                maxLength={500}
                                required={
                                    decision.action === 'reject'
                                }
                                minLength={
                                    decision.action === 'reject'
                                        ? 3
                                        : undefined
                                }
                                disabled={submitting}
                                autoFocus
                            />

                            <small className="maintenance-secondary">
                                {decisionText.length}/500 characters.
                                Do not include unnecessary
                                personal information.
                            </small>

                            {error && (
                                <p className="error">
                                    {error}
                                </p>
                            )}

                            <div className="recommendation-modal-actions">
                                <button
                                    type="button"
                                    onClick={closeDecision}
                                    disabled={submitting}
                                >
                                    Cancel
                                </button>

                                <button
                                    type="submit"
                                    className={
                                        decision.action === 'reject'
                                            ? 'recommendation-reject'
                                            : 'recommendation-approve'
                                    }
                                    disabled={
                                        submitting ||
                                        (
                                            decision.action === 'reject' &&
                                            decisionText.trim().length < 3
                                        )
                                    }
                                >
                                    {submitting
                                        ? 'Saving...'
                                        : 'Confirm Decision'}
                                </button>
                            </div>
                        </form>
                    </section>
                </div>
            )}

            <section className="card maintenance-notice">
                <h3>Accountability & Human Oversight</h3>

                <p>
                    AI supports maintenance planning.
                    It does not execute physical
                    maintenance actions automatically.
                </p>

                <p>
                    Approvals, rejections and maintenance
                    completions are recorded together
                    with the responsible user's identity
                    and timestamp.
                </p>

                <p>
                    The dispatcher remains responsible
                    for reviewing recommendations and
                    obtaining appropriate technical
                    verification.
                </p>
            </section>
        </div>
    );
}

export default MaintenanceRecommendations;
