
function ShapChart({ explanation }) {
    const factors = [...(explanation?.allFactors ?? [])]
        .sort(
            (a, b) =>
                Math.abs(b.contributionPercentPoints) -
                Math.abs(a.contributionPercentPoints)
        );

    if (factors.length === 0) {
        return <p>No SHAP explanation available.</p>;
    }

    const maxContribution = Math.max(
        ...factors.map(
            f => Math.abs(f.contributionPercentPoints)
        ),
        1
    );

    function formatPercent(value) {
        return value == null
            ? '—'
            : `${(value * 100).toFixed(1)}%`;
    }

    return (
        <div className="shap-chart">
            <div className="shap-baseline">
                <strong>Model baseline: </strong>
                {formatPercent(explanation.baseValue)}
            </div>

            <div className="shap-legend">
                <span>
                    <i className="shap-positive" />
                    Increases risk
                </span>

                <span>
                    <i className="shap-negative" />
                    Decreases risk
                </span>
            </div>

            {factors.map(f => {
                const value =
                    f.contributionPercentPoints;

                const width =
                    Math.abs(value) / maxContribution * 100;

                return (
                    <div className="shap-factor" key={f.feature}>
                        <div className="shap-factor-header">
                            <strong>{f.feature}</strong>

                            <span>
                                {value > 0 ? '+' : ''}
                                {value.toFixed(1)} pp
                            </span>
                        </div>

                        <div className="shap-diverging-bar">
                            <div className="shap-half left">
                                {value < 0 && (
                                    <div
                                        className="shap-bar shap-negative"
                                        style={{
                                            width: `${width}%`
                                        }}
                                    />
                                )}
                            </div>

                            <div className="shap-half right">
                                {value > 0 && (
                                    <div
                                        className="shap-bar shap-positive"
                                        style={{
                                            width: `${width}%`
                                        }}
                                    />
                                )}
                            </div>
                        </div>

                        <small className="maintenance-secondary">
                            {f.text}
                        </small>
                    </div>
                );
            })}

            <div className="shap-summary">
                {explanation.summary}
            </div>

            <p className="maintenance-secondary">
                SHAP values explain how individual inputs
                contribute to the model output. Contributions
                are expressed in percentage points (pp)
                and do not establish physical causation.
            </p>
        </div>
    );
}

export default ShapChart;
