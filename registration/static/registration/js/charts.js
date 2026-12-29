'use strict';
const locale = T.language.startsWith('ar') ? 'ar-u-nu-latn' : 'en-US';
const parseDay = text => { const [y, m, d] = text.split('-').map(Number); return new Date(y, m - 1, d); };
const monthLabel = (date, options = {month: 'short'}) => new Intl.DateTimeFormat(locale, options).format(date);
// 'Dec' this year, 'Dec 25' in another
const shortMonth = key => monthLabel(parseDay(key + '-01')) + (key.slice(0, 4) === DATA.today.slice(0, 4) ? '' : ' ' + key.slice(2, 4));
const dayLabel = date => date.getDate() + ' ' + monthLabel(date);
const sumOf = list => cents(list.reduce((sum, value) => sum + value, 0));
const segment = (labels, active, name) => `<div class="segment">${labels.map((label, i) => `<button type="button" aria-pressed="${i === active}" data-${name}="${i}">${label}</button>`).join('')}</div>`;

function niceStep(peak) {
    const raw = Math.max(peak, 1) / 4, size = 10 ** Math.floor(Math.log10(raw));
    return [1, 2, 2.5, 5, 10].find(n => n * size >= raw) * size;
}

// series: [{name, values, color, fill, dash}]. Time always runs left to right here, in Arabic too.
let gradients = 0;
function lineChart(host, {labels, series, tip, pick, format = money}) {
    const id = 'gradient-' + gradients++;
    host.innerHTML = `<div class="plot" dir="ltr"><svg class="graph" tabindex="0" role="img" aria-label="${T.line_chart}"></svg><div class="tip" hidden></div></div>`;
    const svg = host.querySelector('svg'), box = host.querySelector('.tip');
    const n = labels.length, width = svg.clientWidth, height = svg.clientHeight;
    const step = niceStep(Math.max(0, ...series.flatMap(s => s.values)));
    const x = i => n === 1 ? width / 2 : 44 + i * (width - 62) / (n - 1), y = v => height - 25 - v / (4 * step) * (height - 39);
    const path = values => values.map((v, i) => {
        if (!i) return 'M' + x(0) + ' ' + y(v);
        const middle = (x(i) + x(i - 1)) / 2;
        return `C${middle} ${y(values[i - 1])} ${middle} ${y(v)} ${x(i)} ${y(v)}`;
    }).join(' ');
    const every = Math.ceil(n / (width < 480 ? 4 : 8)), tick = v => v >= 1000 ? +(v / 1000).toFixed(2) + 'k' : +v.toFixed(2);
    svg.innerHTML = `<defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="#5ad7af" stop-opacity=".4"/><stop offset="1" stop-color="#b4f1d3" stop-opacity=".06"/></linearGradient></defs>
        ${[0, 1, 2, 3, 4].map(j => `<path d="M44 ${y(step * j)}H${width - 12}" class="gridline"/><text x="0" y="${y(step * j) + 4}">${tick(j * step)}</text>`).join('')}
        ${labels.map((label, i) => i === n - 1 || i % every === 0 && i < n - every ? `<text x="${x(i)}" y="${height - 3}" text-anchor="${n === 1 ? 'middle' : i === n - 1 ? 'end' : i ? 'middle' : 'start'}">${label}</text>` : '').join('')}
        ${[...series].reverse().map(s => (s.fill && n > 1 ? `<path d="${path(s.values)} L${x(n - 1)} ${y(0)}H44Z" fill="url(#${id})"/>` : '')
            + `<path d="${path(s.values)}" fill="none" stroke="${s.color}" stroke-width="${s.dash ? 2 : 2.5}" ${s.dash ? 'stroke-dasharray="5 5"' : ''}/>`
            + (s.dash ? '' : `<circle cx="${x(n - 1)}" cy="${y(s.values[n - 1])}" r="4.5" stroke="#fff" stroke-width="2" fill="${s.color}"/>`)).join('')}<g></g>`;
    const cursor = svg.lastElementChild;
    let index = n - 1;
    const show = i => {
        index = Math.min(n - 1, Math.max(0, i));
        box.hidden = false;
        box.innerHTML = `<b>${tip ? tip(index) : labels[index]}</b>` + series.map(s => `<br>${series.length > 1 ? escapeHtml(s.name) + ' · ' : ''}${format(s.values[index])}`).join('');
        box.style.left = Math.min(width - box.offsetWidth, Math.max(0, x(index) - box.offsetWidth / 2)) + 'px';
        box.style.top = Math.max(-20, y(Math.max(...series.map(s => s.values[index]))) - box.offsetHeight - 12) + 'px';
        cursor.innerHTML = `<path d="M${x(index)} 12V${y(0)}" stroke="#6aa89e" stroke-dasharray="4 3"/>` + series.map(s => `<circle cx="${x(index)}" cy="${y(s.values[index])}" r="4" fill="${s.color}" stroke="#fff" stroke-width="2"/>`).join('');
    };
    svg.onpointermove = svg.onpointerdown = event => show(n === 1 ? 0 : Math.round((event.clientX - svg.getBoundingClientRect().left - 44) * (n - 1) / (width - 62)));
    svg.onblur = svg.onpointerleave = () => { box.hidden = true; cursor.innerHTML = ''; };
    svg.onfocus = () => show(index);
    if (pick) { svg.style.cursor = 'pointer'; svg.onclick = () => pick(index); }
    svg.onkeydown = event => {
        if (event.key === 'Enter' && pick) pick(index);
        if (event.key === 'ArrowRight') show(index + 1);
        if (event.key === 'ArrowLeft') show(index - 1);
    };
}

function redrawOnResize(draw) {
    let width = innerWidth;
    addEventListener('resize', () => { if (innerWidth !== width) { width = innerWidth; draw(); } });
}

/* ---------- The user's expenses, on the pages that carry them ---------- */

const DATA = JSON.parse((document.getElementById('expense-data') || {textContent: 'null'}).textContent);
const categories = new Map(DATA ? DATA.categories.map((c, rank) => [c.key, {...c, rank}]) : []);
const EXPENSES = DATA ? DATA.expenses.map(e => {
    const day = parseDay(e.date);
    return {...e, day, month: e.date.slice(0, 7), category: categories.get(e.category) || categories.get('other')};
}) : [];
const weekdayName = date => new Intl.DateTimeFormat(locale, {weekday: 'short'}).format(date);
const monthOf = key => parseDay(key + '-01');

// How expenses can be grouped: the label shown, and what puts the groups in order
const FIELDS = {
    Category: {of: e => e.category.label, rank: e => e.category.rank},
    Name: {of: e => e.note || T.no_name, rank: e => e.note.toLowerCase()},
    Month: {of: e => shortMonth(e.month), rank: e => e.month},
    Quarter: {of: e => fill(T.quarter_name, Math.floor(e.day.getMonth() / 3) + 1, e.day.getFullYear()), rank: e => e.day.getFullYear() * 4 + Math.floor(e.day.getMonth() / 3)},
    Year: {of: e => String(e.day.getFullYear()), rank: e => e.day.getFullYear()},
    Weekday: {of: e => weekdayName(e.day), rank: e => e.day.getDay()},
    Size: {of: e => [T.under_20, T['20_to_50'], T['50_to_100'], T.over_100][FIELDS.Size.rank(e)], rank: e => e.value < 20 ? 0 : e.value < 50 ? 1 : e.value <= 100 ? 2 : 3},
};
const order = (a, b) => a < b ? -1 : a > b ? 1 : 0;

function group(rows, field) {
    const groups = new Map();
    rows.forEach(e => {
        const key = FIELDS[field].of(e);
        if (!groups.has(key)) groups.set(key, {key, rank: FIELDS[field].rank(e), value: 0, count: 0, category: e.category});
        const g = groups.get(key);
        g.value = cents(g.value + e.value);
        g.count++;
    });
    return [...groups.values()].sort((a, b) => order(a.rank, b.rank));
}

const expenseItem = e => `<a class="item" href="${DATA.edit_url.replace('/0/', `/${e.id}/`)}" data-modal><span class="medallion">${icon(e.category.icon)}</span>
    <span class="item-main"><b><bdi>${escapeHtml(e.note || e.category.label)}</bdi></b><small>${escapeHtml(e.category.label)} · ${dayLabel(e.day)}${e.month.slice(0, 4) === DATA.today.slice(0, 4) ? '' : ' ' + e.month.slice(0, 4)}${e.goal ? ' · ' + fill(T.from_goal, `<bdi>${escapeHtml(e.goal)}</bdi>`) : ''}</small></span><strong><bdi dir="ltr">−&#8198;${money(e.value)}</bdi></strong></a>`;
