import { useState, useEffect } from 'react';
import { api } from '../api';
import './Privacy.css';

export default function Privacy() {
    const [data, setData] = useState(null);
    const [rating, setRating] = useState('');
    const [consent, setConsent] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [message, setMessage] = useState('');

    async function load() {
        const res = await api('/api/privacy/feedback');
        if (!res.ok) throw new Error(res.data?.message || `HTTP ${res.status}`);
        setData(res.data);
        setRating(res.data.feedback ? String(res.data.feedback.rating) : '');
        setConsent(false);
    }
    useEffect(() => { load().catch(e => setError(e.message)); }, []);
    async function change(method) {
        setBusy(true); setError(''); setMessage('');
        try {
            const res = await api('/api/privacy/feedback', method, method === 'PUT' ? {
                rating: Number(rating), consent, policyVersion: data.policyVersion
            } : null);
            if (!res.ok) throw new Error(res.data?.message || `HTTP ${res.status}`);
            await load();
            setMessage(res.data.message);
        } catch (e) { setError(`${e.message}. Refresh to verify the saved state.`); }
        finally { setBusy(false); }
    }
    return <div className="tsd privacy-page">
        <h1>Privacy &amp; Data Protection</h1>
        <section className="card">
            <h3>Operational data</h3>
            <p>The WMS stores account identifiers, roles, warehouse activities and decision records for authentication, operational management and accountability. Avoid including unnecessary personal information in comments.</p>
            <p>These essential functions are separate from optional feedback. A production deployment must establish and document an appropriate lawful basis and provide a complete privacy notice.</p>
        </section>
        <section className="card">
            <h3>AI and data minimization</h3>
            <p>The maintenance model uses machine type and five technical sensor measurements. It does not use employee identities or evaluate employee performance. Dispatcher identities and decision reasons are restricted to authorized dispatchers in maintenance recommendation responses.</p>
            <p>Maintenance audit identities, decision identities and completion identities are scheduled for pseudonymisation after 365 days. Technical records remain. This policy does not cover all WMS records or free-text notes.</p>
        </section>
        <section className="card">
            <h3>Optional WMS usability feedback</h3>
            <p>Help the university project team evaluate the usability of the application by voluntarily providing a rating from 1 to 5. Your rating, account ID, consent timestamp and notice version are stored in the operational database. Authorized database administrators can access these records. Feedback is not used for employee evaluation, ML training or operational decisions.</p>
            <p>One rating per account is retained until withdrawal or removal of the project database. You can update or delete it at any time. Declining or withdrawing consent does not affect access to the WMS.</p>
            {error && <p className="error" role="alert">{error}</p>}
            {message && <p className="ok" role="status">{message}</p>}
            {data ? <>
                <p><strong>Current status:</strong> {data.feedback ? `Feedback saved (${data.feedback.rating}/5)` : 'No feedback stored'}</p>
                {data.feedback && <p><small>Consent recorded: {new Date(data.feedback.consentedAt).toLocaleString('sk-SK')} · {data.feedback.policyVersion}</small></p>}
                <form onSubmit={e => { e.preventDefault(); if (consent && rating && !busy) change('PUT'); }}>
                    <div className="field"><label htmlFor="privacy-rating">Usability rating</label>
                    <select id="privacy-rating" value={rating} onChange={e => setRating(e.target.value)} required disabled={busy}>
                        <option value="">Select a rating</option>
                        {[1,2,3,4,5].map(n => <option key={n} value={n}>{n} / 5</option>)}
                    </select></div>
                    <label className="check"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} disabled={busy}/> I voluntarily consent to the optional feedback processing described above.</label>
                    <div className="row"><button className="primary" disabled={busy || !consent || !rating} type="submit">Save feedback</button>
                    {data.feedback && <button type="button" disabled={busy} onClick={() => change('DELETE')}>Withdraw consent and delete feedback</button>}</div>
                </form>
            </> : <p>{error ? 'Refresh the page to retry.' : 'Loading preferences…'}</p>}
        </section>
        <section className="card">
            <h3>Privacy rights and limitations</h3>
            <p>For this academic prototype, contact the project team through the university project channel to request access, correction, applicable erasure or restriction of personal data. A real deployment requires a designated controller, contact information, a documented retention schedule, rights-handling procedures and production security controls. This page is not a certification of GDPR compliance.</p>
        </section>
    </div>;
}
