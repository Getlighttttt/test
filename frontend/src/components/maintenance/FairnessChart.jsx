
import { useState } from 'react';

const metrics = {
    Recall: {
        label: 'Recall',
        description:
            'Higher recall means fewer actual failures are missed.'
    },
    Precision: {
        label: 'Precision',
        description:
            'Higher precision means fewer predicted failures are false alarms.'
    },
    'False alarm rate': {
        label: 'False Alarm Rate',
        description:
            'The proportion of non-failure records incorrectly classified as failures.'
    }
};

function FairnessChart({ fairness }) {
    const [metric, setMetric] = useState('Recall');

    const before = fairness?.before ?? [];
    const after = fairness?.after ?? [];

    if (!before.length || !after.length) {
        return <p>Fairness evaluation data is unavailable.</p>;
    }

    function renderBar(value, variant) {
        if (value == null || !Number.isFinite(Number(value))) {
            return <span>Unavailable</span>;
        }

        const percent = Number(value) * 100;

        return (
            <div className="fairness-bar-row">
                <div className="fairness-track">
                    <div
                        className={`fairness-fill ${variant}`}
                        style={{
                            width: `${
                                Math.max(0, Math.min(100, percent))
                            }%`
                        }}
                    />
                </div>

                <strong>
                    {percent.toFixed(2)}%
                </strong>
            </div>
        );
    }

    return (
        <div className="fairness-chart">
            <div className="ethics-metric-controls">
                {Object.entries(metrics).map(([key, item]) => (
                    <button
                        key={key}
                        className={
                            metric === key
                                ? 'ethics-metric-active'
                                : ''
                        }
                        aria-pressed={metric === key}
                        onClick={() => setMetric(key)}
                    >
                        {item.label}
                    </button>
                ))}
            </div>

            <div className="fairness-legend">
                <span>
                    <i className="fairness-before" />
                    Before mitigation
                </span>

                <span>
                    <i className="fairness-after" />
                    After mitigation
                </span>
            </div>

            {before.map(group => {
                const updated = after.find(
                    item => item.Type === group.Type
                );

                return (
                    <div
                        className="fairness-group"
                        key={group.Type}
                    >
                        <div className="fairness-group-title">
                            <strong>Type {group.Type}</strong>

                            <small>
                                {group.Failures} failure samples
                            </small>
                        </div>

                        {renderBar(
                            group[metric],
                            'fairness-before'
                        )}

                        {renderBar(
                            updated?.[metric],
                            'fairness-after'
                        )}
                    </div>
                );
            })}

            <p className="maintenance-secondary">
                {metrics[metric].description}
            </p>
        </div>
    );
}

export default FairnessChart;
