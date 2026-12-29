'use strict';
(function () {
    const host = document.getElementById('expenses');
    if (!EXPENSES.length) return;
    const thisMonth = DATA.today.slice(0, 7);
    const months = [];
    for (let m = monthOf([...EXPENSES.map(e => e.month), DATA.month.slice(0, 7)].sort()[0]); ; m = new Date(m.getFullYear(), m.getMonth() + 1, 1)) {
        const key = m.getFullYear() + '-' + String(m.getMonth() + 1).padStart(2, '0');
        months.push(key);
        if (key >= thisMonth) break;
    }
    const asked = categories.get(new URLSearchParams(location.search).get('category'));
    const state = {period: DATA.month.slice(0, 7), Category: asked ? asked.label : '', Name: '', Weekday: '', type: 0, by: 'Category', time: 'day', shown: 12};
    const FILTERS = ['Category', 'Name', 'Weekday'], TYPES = ['bar', 'pie', 'line'], GROUPS = ['Category', 'Name', 'Weekday', 'Month'];
    const single = () => state.period.includes('-');
    const firstMonth = () => single() ? state.period : state.period === 'all' ? months[0] : months[Math.max(0, months.length - Number(state.period))];
    const inPeriod = e => single() ? e.month === state.period : e.month >= firstMonth();
    // A chart leaves out its own filter, so the other bars stay visible and can be picked instead
    const pick = skip => EXPENSES.filter(e => (skip === 'Month' || inPeriod(e)) && FILTERS.every(f => f === skip || !state[f] || FIELDS[f].of(e) === state[f]));
    const monthKey = label => months.find(m => shortMonth(m) === label);
    const selected = by => by === 'Month' ? (single() ? shortMonth(state.period) : '') : state[by];
    const option = (value, label, chosen) => `<option value="${escapeHtml(value)}"${value === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`;
    const times = () => single() ? ['day', 'week'] : ['week', 'Month'];
    const time = () => times().includes(state.time) ? state.time : single() ? 'day' : 'Month';

    function render() {
        const rows = pick();
        const chips = ['Name', 'Weekday'].filter(f => state[f]).map(f => `<button type="button" class="chip" data-clear="${f}" aria-label="${escapeHtml(fill(T.remove_filter, state[f]))}"><bdi>${escapeHtml(state[f])}</bdi>${icon(T.icons.close)}</button>`).join('');
        const line = TYPES[state.type] === 'line';
        host.innerHTML = `<div class="filterbar"><div class="figure">${money(sumOf(rows.map(e => e.value)))}</div><div class="actions">${chips}
            <select data-set="Category" aria-label="${T.category_filter}">${option('', T.all_categories, state.Category)}${DATA.categories.map(c => option(c.label, c.label, state.Category)).join('')}</select>
            <select data-set="period" aria-label="${T.period}">${[['3', T.last_3], ['6', T.last_6], ['12', T.last_12], ['all', T.everything]].map(([v, l]) => option(v, l, state.period)).join('')}
                <optgroup label="${T.one_month}">${[...months].reverse().map(m => option(m, monthLabel(monthOf(m), {month: 'long', year: 'numeric'}), state.period)).join('')}</optgroup></select></div></div>
        <div class="grid"><section class="card charts"><div class="between heading">${segment([T.bar, T.pie, T.line], state.type, 'type')}
            <label class="by">${T.by} ${line ? `<select data-set="time">${times().map(t => option(t, T[t], time())).join('')}</select>` : `<select data-set="by">${GROUPS.map(g => option(g, T[g], state.by)).join('')}</select>`}</label></div><div class="viz"></div></section>
        <section class="card"><div class="between heading"><h2>${T.transactions}</h2><span class="muted">${rows.length}</span></div>
            ${rows.slice(0, state.shown).map(expenseItem).join('') || `<p class="muted">${T.no_match}</p>`}
            ${rows.length > state.shown ? `<button type="button" class="btn btn-secondary btn-block more" data-more>${fill(T.show_more, Math.min(24, rows.length - state.shown))}</button>` : ''}</section></div>`;
        draw();
    }

    function ranked(by) {
        let list = group(pick(by), by);
        if (by === 'Category' || by === 'Name') list.sort((a, b) => b.value - a.value);
        const on = selected(by);
        return list.map(g => ({...g, color: by === 'Category' ? g.category.color : '#0d7867', dim: on && on !== g.key}));
    }
    // Keeps the largest groups and adds the others up, so nothing drops out of the total unseen
    function shorten(list, size) {
        if (list.length <= size + 1) return list;
        const rest = list.slice(size);
        return [...list.slice(0, size), {key: fill(T.more, rest.length), value: sumOf(rest.map(g => g.value)), color: '#b9c4bf', rest: true}];
    }
    const attributes = (g, by) => g.rest ? 'disabled' : `data-group="${escapeHtml(g.key)}" aria-pressed="${selected(by) === g.key}"`;
    function bars(area, by) {
        let list = ranked(by);
        if (by !== 'Month') list = shorten(list, 12);
        const peak = Math.max(...list.map(g => g.value));
        const upright = by === 'Month' || area.clientWidth / list.length >= {Name: 104, Category: 84, Weekday: 38}[by];
        area.innerHTML = `<div class="scroll"><div class="${upright ? 'columns' : 'lines'}"${by === 'Month' ? ` style="min-width:${list.length * (T.language.startsWith('ar') ? 66 : 46)}px"` : ''}>${list.map(g => `<button type="button" class="${g.dim ? 'dim' : ''}" ${attributes(g, by)}>${upright
            ? `<b>${Math.round(g.value).toLocaleString('en-US')}</b><i style="height:${g.value / peak * 180}px;background:${g.color}"></i><span>${escapeHtml(g.key)}</span>`
            : `<span><bdi>${escapeHtml(g.key)}</bdi></span><b>${figures(g.value)}</b><i><i style="width:${g.value / peak * 100}%;background:${g.color}"></i></i>`}</button>`).join('')}</div></div>`;
        // Many months scroll sideways: start at the chosen one, or the latest
        const target = area.querySelector('[aria-pressed="true"]') || area.querySelector('button:last-child');
        if (by === 'Month') {
            const scroller = area.firstElementChild, box = scroller.getBoundingClientRect(), spot = target.getBoundingClientRect();
            scroller.scrollLeft += spot.left + spot.width / 2 - box.left - box.width / 2;
        }
    }
    function pie(area, by) {
        let list = ranked(by);
        if (by === 'Name') list = shorten(list, 6);
        if (by === 'Month') {
            // The latest first, with a chosen older month kept in view
            list.reverse();
            const chosen = list.findIndex(g => g.key === selected(by));
            if (chosen > 11) list.splice(11, 0, ...list.splice(chosen, 1));
            list = shorten(list, 12);
        }
        const whole = sumOf(list.map(g => g.value)), on = list.find(g => g.key === selected(by));
        if (by !== 'Category') list.forEach((g, i) => { if (!g.rest) g.color = `hsl(168 ${60 - i * 3}% ${20 + i * Math.min(9, 60 / list.length)}%)`; });
        const point = (t, r) => [100 + r * Math.sin(t * 2 * Math.PI), 100 - r * Math.cos(t * 2 * Math.PI)].map(v => v.toFixed(2)).join(' ');
        let at = 0;
        const slices = list.map(g => {
            const from = at, to = from + Math.min(g.value / whole, .9999), big = to - from > .5 ? 1 : 0;
            at += g.value / whole;
            return `<path class="${g.dim ? 'dim' : ''}" ${g.rest ? '' : `data-group="${escapeHtml(g.key)}"`} fill="${g.color}" stroke="#fff" stroke-width="2" d="M${point(from, 92)}A92 92 0 ${big} 1 ${point(to, 92)}L${point(to, 56)}A56 56 0 ${big} 0 ${point(from, 56)}Z"/>`;
        }).join('');
        area.innerHTML = `<div class="pie"><div class="donut"><svg viewBox="0 0 200 200" role="img" aria-label="${T.pie_chart}">${slices}</svg><div><b>${shortMoney(Math.round(on ? on.value : whole))}</b><small>${on ? escapeHtml(on.key) : T.total}</small></div></div>
            <div class="pie-list">${list.map(g => `<button type="button" class="${g.dim ? 'dim' : ''}" ${attributes(g, by)}><i class="dot" style="background:${g.color}"></i><span><bdi>${escapeHtml(g.key)}</bdi></span><b>${figures(g.value)}</b><small>${Math.round(g.value / whole * 100)}%</small></button>`).join('')}</div></div>`;
    }
    function overTime(area) {
        const rows = pick(), unit = time();
        const from = monthOf(firstMonth()), to = single() ? monthOf(state.period) : monthOf(thisMonth);
        if (unit === 'Month') {
            const keys = months.filter(m => m >= firstMonth());
            lineChart(area, {labels: keys.map(m => monthLabel(monthOf(m))), tip: i => monthLabel(monthOf(keys[i]), {month: 'long', year: 'numeric'}),
                series: [{name: T.spent, values: keys.map(m => sumOf(rows.filter(e => e.month === m).map(e => e.value))), color: '#007b68', fill: true}],
                pick: i => { state.period = keys[i]; render(); }});
            return;
        }
        const size = unit === 'day' ? 1 : 7, today = parseDay(DATA.today);
        let end = new Date(to.getFullYear(), to.getMonth() + 1, 0);
        if (end > today) end = today;
        const slot = day => Math.floor(Math.round((day - from) / 864e5) / size);
        const values = Array(slot(end) + 1).fill(0);
        rows.forEach(e => { values[slot(e.day)] = cents(values[slot(e.day)] + e.value); });
        const labels = values.map((_, i) => dayLabel(new Date(from.getFullYear(), from.getMonth(), 1 + i * size)));
        lineChart(area, {labels, tip: i => size === 7 ? fill(T.week_of, labels[i]) : labels[i], series: [{name: T.spent, values, color: '#007b68', fill: true}]});
    }
    function draw() {
        const area = host.querySelector('.viz'), type = TYPES[state.type];
        if (!pick(type === 'line' ? '' : state.by).length) { area.innerHTML = `<p class="muted">${T.no_match}</p>`; return; }
        if (type === 'bar') bars(area, state.by);
        if (type === 'pie') pie(area, state.by);
        if (type === 'line') overTime(area);
    }

    // Budgets are monthly, so the card below shows the month that was picked
    async function followBudgets() {
        const month = state.period;
        if (!single()) return;
        const response = await fetch('?month=' + month, {credentials: 'same-origin'});
        const card = new DOMParser().parseFromString(await response.text(), 'text/html').querySelector('.budgets');
        if (card && state.period === month) document.querySelector('.budgets').replaceWith(card);
    }

    host.addEventListener('change', event => {
        const name = event.target.dataset.set;
        if (!name) return;
        state[name] = event.target.value;
        state.shown = 12;
        render();
        if (name === 'period') followBudgets();
        host.querySelector(`[data-set="${name}"]`).focus();
    });
    host.addEventListener('click', event => {
        const hit = event.target.closest('[data-type], [data-clear], [data-more], [data-group]');
        if (!hit) return;
        const {type, clear, group: key} = hit.dataset;
        if (type) state.type = Number(type);
        else if (clear) state[clear] = '';
        else if (key === undefined) state.shown += 24;
        else {
            state.shown = 12;
            if (state.by === 'Month') state.period = selected('Month') === key ? '12' : monthKey(key);
            else state[state.by] = state[state.by] === key ? '' : key;
        }
        const before = host.querySelectorAll('.item').length;
        render();
        if (key !== undefined && state.by === 'Month') followBudgets();
        if ('more' in hit.dataset) host.querySelectorAll('.item')[before].focus();
        const again = type ? `[data-type="${type}"]` : key !== undefined ? `button[data-group="${CSS.escape(key)}"]` : '';
        if (again && host.querySelector(again)) host.querySelector(again).focus();
    });
    redrawOnResize(draw);
    render();
})();
