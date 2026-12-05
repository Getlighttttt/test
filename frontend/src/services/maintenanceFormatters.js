
export function formatDeadline(hours) {
    if (hours == null) return 'No deadline';

    const value = Number(hours);

    if (!Number.isFinite(value) || value < 0) {
        return 'Unavailable';
    }

    if (value === 0) return 'Immediate';

    const minutes = Math.round(value * 60);

    if (minutes === 0) return 'Within less than 1 min';

    const wholeHours = Math.floor(minutes / 60);
    const remainingMinutes = minutes % 60;

    const parts = [];

    if (wholeHours > 0) {
        parts.push(`${wholeHours} h`);
    }

    if (remainingMinutes > 0) {
        parts.push(`${remainingMinutes} min`);
    }

    return `Within ${parts.join(' ')}`;
}
