import { useState, useEffect } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Layout.css';

const warehouse = [
    ['/dashboard', 'Dashboard'],
    ['/dashboard/deviations', 'Deviations'],
    ['/dashboard/quarantine', 'Quarantine'],
    ['/dashboard/requests', 'Requests'],
    ['/dashboard/lines', 'Production Lines'],
];
const dispatcherGroups = [
    { title: 'Warehouse operations', links: warehouse },
    { title: 'Material intelligence', links: [
        ['/dashboard/material-shortage', 'AI Material Shortage'],
    ] },
    { title: 'Predictive maintenance', links: [
        ['/dashboard/maintenance', 'Maintenance Overview'],
        ['/dashboard/maintenance/equipment', 'Equipment Analysis'],
        ['/dashboard/maintenance/recommendations', 'Recommendations'],
        ['/dashboard/maintenance/ethics', 'AI Ethics & Audit'],
    ] },
    {
        title: 'Privacy',
        links: [
            ['/dashboard/privacy', 'Privacy & Data Protection']
        ]
    },
];
const workerGroups = [{ title: 'Warehouse operations', links: [
    ['/tsd', 'Income / Transfer'],
    ['/tsd/receiving', 'Receiving Area'],
    ['/tsd/line', 'Send to Line'],
    ['/tsd/consumption', 'Consumption'],
    ['/tsd/quarantine', 'Quarantine / Reject'],
    ['/tsd/privacy', 'Privacy & Data Protection'],
] }];

export default function Layout({ children }) {
    const [user, setUser] = useState(null);
    const [error, setError] = useState('');
    const navigate = useNavigate();
    useEffect(() => {
        let cancelled = false;
        api('/api/auth/me').then(result => {
            if (cancelled) return;
            if (result.ok) setUser(result.data);
            else setError('Unable to load session.');
        }).catch(() => { if (!cancelled) setError('Unable to load session.'); });
        return () => { cancelled = true; };
    }, []);
    async function handleLogout() {
        try {
            const result = await api('/api/auth/logout', 'POST');
            if (!result.ok) throw new Error();
            navigate('/');
        } catch { setError('Logout failed. Please retry.'); }
    }
    const groups = user?.role === 'Dispecer' ? dispatcherGroups : user?.role === 'Skladnik' ? workerGroups : [];
    return (
        <div className={`layout ${user?.role === 'Dispecer' ? 'dispatcher-layout' : ''}`}>
            <aside className="sidebar">
                <div className="brand"><h2>In-Plant WMS</h2><small>Logistics &amp; Material Flow</small></div>
                <nav aria-label="Main navigation">
                    {groups.map(group => <section className="nav-group" key={group.title}>
                        {user?.role === 'Dispecer' && <h3 className="nav-group-title">{group.title}</h3>}
                        {group.links.map(([to, label]) => <NavLink key={to} to={to} end className={({isActive}) => isActive ? 'active' : ''}>{label}</NavLink>)}
                    </section>)}
                </nav>
            </aside>
            <div className="main">
                <header className="topbar">
                    <div className="user-chip"><div className="avatar">{user?.username?.charAt(0).toUpperCase()}</div><div><b>{user?.username}</b><small>{user?.role === 'Skladnik' ? 'Skladník' : user?.role === 'Dispecer' ? 'Dispečer' : 'Loading session'}</small></div></div>
                    <button onClick={handleLogout}>Log out</button>
                </header>
                <main className="content">{error && <p className="error" role="alert">{error}</p>}{children}</main>
            </div>
        </div>
    );
}
