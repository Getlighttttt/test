
import { api } from '../api';

export const maintenanceApi = {
    getHealth: () =>
        api('/api/ai/health'),

    getDashboard: () =>
        api('/api/ai/dashboard'),

    getEquipment: () =>
        api('/api/ai/equipment'),

    getEquipmentDetails: (id) =>
        api(`/api/ai/equipment/${id}`),

    predict: (equipmentId, reading = null) =>
        api('/api/ai/predict', 'POST', {
            equipmentId,
            reading
        }),

    predictAll: () =>
        api('/api/ai/predict-all', 'POST'),

    getRecommendations: (status = '') =>
        api(
            '/api/ai/recommendations' +
            (status
                ? `?status=${encodeURIComponent(status)}`
                : '')
        ),

    approveRecommendation: (id, comment = '') =>
        api(
            `/api/ai/recommendations/${id}/approve`,
            'POST',
            { comment }
        ),

    rejectRecommendation: (id, reason) =>
        api(
            `/api/ai/recommendations/${id}/reject`,
            'POST',
            { reason }
        ),

    completeRecommendation: (id, notes = '') =>
        api(
            `/api/ai/recommendations/${id}/complete`,
            'POST',
            { notes }
        ),

    getEthics: () =>
        api('/api/ai/ethics'),

    getAudit: () =>
        api('/api/ai/audit')
};
