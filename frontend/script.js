// Same origin when served by FastAPI; fall back to the local dev server when opened as a file.
const API_BASE = location.protocol.startsWith('http') ? '' : 'http://127.0.0.1:8000';

const SAMPLE = {
    days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
    periods_per_day: 4,
    teachers: [
        { id: "t1", name: "Smith", subject: ["Math"], available_days: ["Mon", "Tue", "Wed"], max_hours_per_week: 15 },
        { id: "t2", name: "Rao", subject: ["Physics", "Math"], available_days: ["Mon", "Tue", "Wed", "Thu", "Fri"], max_hours_per_week: 12 },
        { id: "t3", name: "Lee", subject: ["English"], available_days: ["Tue", "Thu", "Fri"], max_hours_per_week: 10 }
    ],
    rooms: [
        { id: "r1", capacity: 30, is_lab: false },
        { id: "r2", capacity: 20, is_lab: false },
        { id: "lab1", capacity: 25, is_lab: true }
    ],
    courses: [
        { id: "math10", subject: "Math", required_hours: 3, requires_lab: false, allowed_teachers: ["t1"], num_students: 28 },
        { id: "math11", subject: "Math", required_hours: 4, requires_lab: false, allowed_teachers: [], num_students: 18 },
        { id: "phys10", subject: "Physics", required_hours: 3, requires_lab: true, allowed_teachers: ["t2"], num_students: 24 },
        { id: "eng10", subject: "English", required_hours: 3, requires_lab: false, allowed_teachers: ["t3"], num_students: 30 }
    ]
};

const input = document.getElementById('input');
const resultsDiv = document.getElementById('results');
const resetSample = () => { input.value = JSON.stringify(SAMPLE, null, 2); };
resetSample();
document.getElementById('resetBtn').addEventListener('click', resetSample);

document.getElementById('optimizeBtn').addEventListener('click', async () => {
    let payload;
    try {
        payload = JSON.parse(input.value);
    } catch (e) {
        showMessages('Invalid JSON', [e.message]);
        return;
    }
    resultsDiv.textContent = 'Processing constraints...';

    try {
        const response = await fetch(`${API_BASE}/api/optimize`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (response.status === 422) {
            showMessages('Invalid input', (data.detail || []).map(d => `${(d.loc || []).join('.')}: ${d.msg}`));
            return;
        }
        if (!response.ok) {
            showMessages(`Server error (${response.status})`, [JSON.stringify(data.detail ?? data)]);
            return;
        }
        displayTimetable(data);
    } catch (error) {
        showMessages('Connection error', ['Ensure the server is running: cd backend && uvicorn app:app --reload']);
    }
});

function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function showMessages(title, items) {
    resultsDiv.innerHTML = `<h3 class="error">${escapeHtml(title)}</h3><ul>` +
        items.map(i => `<li>${escapeHtml(i)}</li>`).join('') + '</ul>';
}

function displayTimetable(data) {
    if (data.status !== 'success') {
        showMessages(`No schedule (${data.solver_status || data.status})`, data.reasons || []);
        return;
    }

    const days = data.days;
    const periods = Array.from({ length: data.periods }, (_, i) => i + 1);

    let html = '<h3>Timetable Schedule</h3><table><tr><th></th>';
    periods.forEach(p => { html += `<th>P${p}</th>`; });
    html += '</tr>';

    days.forEach(day => {
        html += `<tr><th>${escapeHtml(day)}</th>`;
        periods.forEach(p => {
            const slots = data.schedule.filter(s => s.day === day && s.period === p);
            const content = slots.length
                ? slots.map(s => `<div><strong>${escapeHtml(s.course)}</strong> by ${escapeHtml(s.teacher)} in ${escapeHtml(s.room)}</div>`).join('')
                : '&ndash;';
            html += `<td>${content}</td>`;
        });
        html += '</tr>';
    });
    html += '</table>';

    const hours = Object.entries(data.teacher_hours || {}).map(([t, h]) => `${escapeHtml(t)}: ${h}h`).join(', ');
    html += `<p class="muted">Solver: ${escapeHtml(data.solver_status)}` +
        (data.objective_value != null ? ` &middot; objective ${data.objective_value}` : '') +
        (hours ? ` &middot; teacher hours: ${hours}` : '') + '</p>';

    if (data.violations && data.violations.length) {
        html += '<h4 class="error">Checker found constraint violations</h4><ul>' +
            data.violations.map(v => `<li>${escapeHtml(v)}</li>`).join('') + '</ul>';
    } else {
        html += '<p class="ok">Checker: all hard constraints satisfied.</p>';
    }
    resultsDiv.innerHTML = html;
}
