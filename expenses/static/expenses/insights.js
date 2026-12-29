'use strict';
/* ---------- Pivot table: drag any field between Rows and Columns ---------- */
(function () {
    const host = document.getElementById('pivot');
    const fresh = () => ({rows: ['Category'], cols: ['Month'], hidden: {}, measure: 'Sum', view: 0, rowSort: 0, colSort: 0});
    let pivot = fresh();
    const VIEWS = ['table', 'heatmap', 'bar', 'line'];
    const COLORS = ['#097965', '#66b79b', '#de9c48', '#8495d4', '#98b7bd', '#c38682', '#74736c', '#3d5a80'];
    const total = values => values.reduce((sum, v) => sum + v, 0);
    // Each gets the values of a cell, its row, its column and everything
    const MEASURES = {
        'Sum': v => cents(total(v)), 'Count': v => v.length, 'Average': v => total(v) / v.length,
        'Median': v => { const s = [...v].sort((a, b) => a - b), half = s.length >> 1; return s.length % 2 ? s[half] : (s[half - 1] + s[half]) / 2; },
        'Lowest': v => Math.min(...v), 'Highest': v => Math.max(...v),
        '% of total': (v, row, col, all) => total(v) / total(all) * 100, '% of row': (v, row) => total(v) / total(row) * 100,
        '% of column': (v, row, col) => total(v) / total(col) * 100,
    };
    const allWhole = EXPENSES.every(e => Number.isInteger(e.value));
    const show = v => pivot.measure === 'Count' ? v : pivot.measure[0] === '%' ? v.toFixed(1) + '%'
        : allWhole && ['Sum', 'Lowest', 'Highest'].includes(pivot.measure) ? v.toLocaleString('en-US') : figures(v);
    const zoneOf = field => pivot.rows.includes(field) ? 'rows' : pivot.cols.includes(field) ? 'cols' : 'unused';
    const isShown = e => Object.entries(pivot.hidden).every(([field, values]) => !values.has(FIELDS[field].of(e)));

    function move(field, zone, index) {
        const from = zoneOf(field);
        if (from !== 'unused') {
            const old = pivot[from].indexOf(field);
            pivot[from].splice(old, 1);
            if (from === zone && index > old) index--;
        }
        if (zone !== 'unused') pivot[zone].splice(index ?? pivot[zone].length, 0, field);
        render();
    }

    function compute() {
        const rows = EXPENSES.filter(isShown), cells = new Map(), R = new Map(), C = new Map(), all = [], ranks = new Map();
        const add = (map, key, value) => { if (!map.has(key)) map.set(key, []); map.get(key).push(value); };
        rows.forEach(e => {
            const part = (side, fields) => {
                const key = JSON.stringify(fields.map(f => FIELDS[f].of(e)));
                if (!ranks.has(side + key)) ranks.set(side + key, fields.map(f => FIELDS[f].rank(e)));
                return key;
            };
            const r = part('r', pivot.rows), c = part('c', pivot.cols);
            add(cells, r + c, e.value); add(R, r, e.value); add(C, c, e.value); all.push(e.value);
        });
        const measure = MEASURES[pivot.measure];
        const rowTotal = r => measure(R.get(r), R.get(r), all, all), colTotal = c => measure(C.get(c), all, C.get(c), all);
        const sorted = (map, side, sort, value) => [...map.keys()].sort((a, b) => {
            if (sort) { const gap = value(a) - value(b); if (gap) return sort === 1 ? -gap : gap; }
            const x = ranks.get(side + a), y = ranks.get(side + b);
            for (let i = 0; i < x.length; i++) { const o = order(x[i], y[i]); if (o) return o; }
            return 0;
        });
        return {count: rows.length, rowKeys: sorted(R, 'r', pivot.rowSort, rowTotal), colKeys: sorted(C, 'c', pivot.colSort, colTotal),
                rowTotal, colTotal, grand: all.length ? measure(all, all, all, all) : 0,
                cell: (r, c) => cells.has(r + c) ? measure(cells.get(r + c), R.get(r), C.get(c), all) : null};
    }

    function zone(name, label, hint) {
        const fields = name === 'unused' ? Object.keys(FIELDS).filter(f => zoneOf(f) === 'unused') : pivot[name];
        return `<div class="zone" data-zone="${name}"><small>${label}</small><div class="fields">${fields.map(f => {
            const off = pivot.hidden[f] && pivot.hidden[f].size;
            return `<button type="button" class="field-chip" data-field="${f}" aria-label="${fill(T.field_options, T[f], label)}">${icon(T.icons.grip)}${T[f]}${off ? `<em>${T.filtered}</em>` : ''}</button>`;
        }).join('') || `<span class="hint">${hint}</span>`}</div></div>`;
    }
    const changed = () => JSON.stringify({...pivot, hidden: Object.values(pivot.hidden).some(s => s.size)}) !== JSON.stringify({...fresh(), hidden: false});

    function render() {
        host.innerHTML = `<div class="between heading"><h2>${T.pivot}</h2><div class="actions">${changed() ? `<button type="button" class="link" data-reset>${T.reset}</button>` : ''}
            <button type="button" class="btn btn-secondary" data-swap>${icon(T.icons.swap)}${T.swap}</button>${segment(VIEWS.map(v => T[v]), pivot.view, 'view')}</div></div>
        <div class="pivot">${zone('unused', T.fields, T.all_used)}
            <div class="zone values"><small>${T.show}</small><details class="menu choose"><summary aria-label="${fill(T.change_measure, T[pivot.measure])}">${T[pivot.measure]}${icon(T.icons.down)}</summary><div role="menu">${Object.keys(MEASURES).map(m =>
                `<button type="button" role="menuitemradio" aria-checked="${m === pivot.measure}" data-measure="${m}">${T[m]}${m === pivot.measure ? icon(T.icons.tick) : ''}</button>`).join('')}</div></details></div>
            ${zone('cols', T.columns, T.drop_here)}${zone('rows', T.rows, T.drop_here)}<div class="output"></div></div>`;
        draw();
    }

    function draw() {
        const area = host.querySelector('.output'), data = compute();
        if (!data.count) { area.innerHTML = `<p class="muted">${T.no_match}</p>`; return; }
        if (data.rowKeys.length * data.colKeys.length > 6000) {
            area.innerHTML = `<p class="note">${fill(T.too_big, (data.rowKeys.length * data.colKeys.length).toLocaleString('en-US'))}</p>`;
            return;
        }
        if (pivot.view > 1) chart(area, data);
        else table(area, data);
    }

    function table(area, data) {
        const {rowKeys, colKeys} = data, R = rowKeys.map(k => JSON.parse(k)), C = colKeys.map(k => JSON.parse(k));
        // How many keys from i on share the same labels up to `depth`; 0 when i continues the run before it
        const run = (keys, i, depth) => {
            const same = (a, b) => { for (let d = 0; d <= depth; d++) if (keys[a][d] !== keys[b][d]) return false; return true; };
            if (i && same(i, i - 1)) return 0;
            let n = 1;
            while (i + n < keys.length && same(i, i + n)) n++;
            return n;
        };
        const values = rowKeys.flatMap(r => colKeys.map(c => data.cell(r, c))).filter(v => v !== null), peak = Math.max(...values), low = Math.min(...values);
        const heat = v => {
            if (VIEWS[pivot.view] !== 'heatmap' || v === null) return '';
            const t = peak === low ? 1 : (v - low) / (peak - low);
            return ` style="background:rgba(9,121,101,${(.06 + t * .82).toFixed(2)});${t > .52 ? 'color:#fff' : ''}"`;
        };
        const sortButton = (kind, label, name) => `<button type="button" class="sort" data-sort="${kind}" aria-label="${name}">${label} <span aria-hidden="true">${['↕', '↓', '↑'][pivot[kind]]}</span></button>`;
        const corner = pivot.rows.length || 1, wide = pivot.cols.length > 0;
        const rowHead = pivot.rows.map(f => `<th class="rowhead">${T[f]}</th>`).join('') || '<th class="rowhead"></th>';
        const head = wide ? pivot.cols.map((f, d) => `<tr>${d === pivot.cols.length - 1 ? rowHead : `<th class="rowhead" colspan="${corner}"></th>`}${C.map((k, i) => { const n = run(C, i, d); return n ? `<th colspan="${n}"${d < pivot.cols.length - 1 ? ' class="grouped"' : ''}>${escapeHtml(k[d])}</th>` : ''; }).join('')}${d ? '' : `<th rowspan="${pivot.cols.length}">${sortButton('rowSort', T.total, T.sort_rows)}</th>`}</tr>`).join('')
            : `<tr>${rowHead}<th>${sortButton('rowSort', T[pivot.measure], T.sort_rows)}</th></tr>`;
        area.innerHTML = `<div class="scroll" tabindex="0" role="region" aria-label="${T.pivot_result}"><table class="pivot-table"><thead>${head}</thead><tbody>${rowKeys.map((r, i) => `<tr>${
            pivot.rows.length ? R[i].map((label, d) => { const n = run(R, i, d); return n ? `<th class="rowhead${n > 1 ? ' tall' : ''}" rowspan="${n}"><bdi>${escapeHtml(label)}</bdi></th>` : ''; }).join('') : `<th class="rowhead">${T[pivot.measure]}</th>`}${
            colKeys.map((c, j) => { const v = data.cell(r, c); return `<td${heat(v)}>${v === null ? '<span class="nil">–</span>' : `<button type="button" data-row="${i}" data-col="${j}">${show(v)}</button>`}</td>`; }).join('')}${
            wide ? `<td class="total">${show(data.rowTotal(r))}</td>` : ''}</tr>`).join('')}</tbody>${pivot.rows.length ? `<tfoot><tr><th class="rowhead" colspan="${corner}">${wide ? sortButton('colSort', T.total, T.sort_columns) : T.total}</th>${wide ? colKeys.map(c => `<td>${show(data.colTotal(c))}</td>`).join('') : ''}<td>${show(data.grand)}</td></tr></tfoot>` : ''}</table></div>`;
        area.onclick = event => {
            const hit = event.target.closest('[data-row]');
            if (hit) behind(R[hit.dataset.row], C[hit.dataset.col]);
        };
    }

    // The expenses that add up to one number
    function behind(r, c) {
        const wanted = [...pivot.rows.map((f, i) => [f, r[i]]), ...pivot.cols.map((f, i) => [f, c[i]])];
        const rows = EXPENSES.filter(e => isShown(e) && wanted.every(([f, v]) => FIELDS[f].of(e) === v));
        openDialog(`${closeButton()}<h2>${wanted.map(w => `<bdi>${escapeHtml(w[1])}</bdi>`).join(' · ') || T.all_expenses}</h2><p class="muted">${money(sumOf(rows.map(e => e.value)))}</p><div class="tall-list">${rows.slice(0, 300).map(expenseItem).join('')}</div>`);
    }

    // Columns run along the axis and rows become the series. With no columns, rows run along the axis.
    function chart(area, data) {
        const flat = !pivot.cols.length, axis = flat ? data.rowKeys : data.colKeys, name = key => JSON.parse(key).join(' · ') || T.all;
        let series = (flat ? [null] : data.rowKeys).map(r => ({name: r === null ? T[pivot.measure] : name(r),
            values: axis.map(x => (flat ? data.cell(x, data.colKeys[0]) : data.cell(r, x)) ?? 0)}));
        const cut = series.length > 8;
        if (cut) series = series.sort((a, b) => total(b.values) - total(a.values)).slice(0, 8);
        series.forEach((s, i) => { s.color = COLORS[i]; });
        area.innerHTML = '<div></div>' + (series.length > 1 ? `<div class="legend">${series.map(s => `<span><i class="dot" style="background:${s.color}"></i><bdi>${escapeHtml(s.name)}</bdi></span>`).join('')}</div>` : '') + (cut ? `<small>${T.largest_8}</small>` : '');
        const plot = area.firstElementChild;
        if (VIEWS[pivot.view] === 'line') {
            lineChart(plot, {labels: axis.map(x => escapeHtml(name(x))), series: series.map(s => ({...s, fill: series.length === 1})), format: show});
            return;
        }
        const stacked = ['Sum', 'Count', '% of total', '% of column'].includes(pivot.measure);
        const heights = axis.map((_, i) => stacked ? total(series.map(s => s.values[i])) : Math.max(...series.map(s => s.values[i]))), peak = Math.max(...heights, .01);
        const label = v => pivot.measure[0] === '%' ? Math.round(v) + '%' : Math.round(v).toLocaleString('en-US');
        plot.innerHTML = `<div class="scroll"><div class="stacks" style="min-width:${axis.length * (stacked ? 38 : Math.max(38, series.length * 9 + 10))}px">${axis.map((x, i) => {
            const words = name(x) + '\n' + series.filter(s => s.values[i]).map(s => s.name + ' ' + show(s.values[i])).join('\n');
            return `<div title="${escapeHtml(words)}"><b>${stacked ? label(heights[i]) : ''}</b><div class="${stacked ? 'piled' : 'sided'}">${series.map(s => `<i style="height:${s.values[i] / peak * 200}px;background:${s.color}"></i>`).join('')}</div><span>${escapeHtml(name(x))}</span></div>`;
        }).join('')}</div></div>`;
    }

    // Where a field goes and which of its values count. The keyboard way to do everything dragging does.
    function options(field) {
        const values = group(EXPENSES, field), hidden = pivot.hidden[field] ??= new Set(), at = zoneOf(field), list = pivot[at] || [];
        const zones = ['rows', 'cols', 'unused'];
        openDialog(`${closeButton()}<h2>${T[field]}</h2><p class="muted">${T.place_in}</p>
            <div class="segment wide">${[T.rows, T.columns, T.not_used].map((label, i) => `<button type="button" aria-pressed="${zones[i] === at}" data-move="${zones[i]}">${label}</button>`).join('')}</div>
            ${list.length > 1 ? `<div class="actions"><button type="button" class="btn btn-secondary" data-shift="-1" ${list[0] === field ? 'disabled' : ''}>${T.move_earlier}</button><button type="button" class="btn btn-secondary" data-shift="1" ${list[list.length - 1] === field ? 'disabled' : ''}>${T.move_later}</button></div>` : ''}
            <div class="between include"><span class="muted">${T.include}</span><span><button type="button" class="link" data-all="1">${T.all}</button><button type="button" class="link" data-all="">${T.none}</button></span></div>
            ${values.length > 8 ? `<input type="search" placeholder="${T.find_value}" aria-label="${T.find_value}">` : ''}
            <div class="checks">${values.map((v, i) => `<div class="check-row"><label><input type="checkbox" data-value="${i}" ${hidden.has(v.key) ? '' : 'checked'}><bdi>${escapeHtml(v.key)}</bdi><small>${v.count}</small></label><button type="button" class="link" data-only="${i}">${T.only}</button></div>`).join('')}</div>`);
        // The dialog is drawn again after each choice, so put the focus back where it was
        const again = button => {
            render();
            options(field);
            const [name, value] = Object.entries(button.dataset)[0], same = modal.querySelector(`[data-${name}="${value}"]`);
            if (same) (same.disabled ? modal.querySelector('[data-move][aria-pressed="true"]') : same).focus();
        };
        modal.dataset.field = field;
        modal.onclick = event => {
            const button = event.target.closest('button');
            if (!button) return;
            const {move: to, shift, all, only} = button.dataset;
            if (to) { if (to !== at) move(field, to); again(button); }
            if (shift) { const i = list.indexOf(field), j = i + Number(shift); [list[i], list[j]] = [list[j], list[i]]; again(button); }
            if (all !== undefined) { hidden.clear(); if (!all) values.forEach(v => hidden.add(v.key)); again(button); }
            if (only) { hidden.clear(); values.forEach((v, i) => { if (i !== Number(only)) hidden.add(v.key); }); again(button); }
        };
        modal.onchange = event => {
            const i = event.target.dataset.value;
            if (i !== undefined) { hidden[event.target.checked ? 'delete' : 'add'](values[i].key); render(); }
        };
        const search = modal.querySelector('[type=search]');
        if (search) search.oninput = () => modal.querySelectorAll('.check-row').forEach((row, i) => { row.hidden = !values[i].key.toLowerCase().includes(search.value.trim().toLowerCase()); });
    }
    modal.addEventListener('close', () => {
        modal.onclick = modal.onchange = null;
        const chip = modal.dataset.field && host.querySelector(`[data-field="${modal.dataset.field}"]`);
        delete modal.dataset.field;
        if (chip) chip.focus();
    });

    // Pointer events, so a finger can drag as well as a mouse
    host.addEventListener('pointerdown', down => {
        const chip = down.target.closest('.field-chip');
        if (!chip || down.button) return;
        const box = chip.getBoundingClientRect(), marker = document.createElement('i');
        marker.className = 'marker';
        let ghost, drop;
        const onMove = event => {
            if (!ghost) {
                if (Math.hypot(event.clientX - down.clientX, event.clientY - down.clientY) < 6) return;
                ghost = chip.cloneNode(true);
                ghost.classList.add('ghost');
                ghost.style.width = box.width + 'px';
                document.body.append(ghost);
                chip.classList.add('lifted');
            }
            ghost.style.transform = `translate(${box.left + event.clientX - down.clientX}px,${box.top + event.clientY - down.clientY}px)`;
            const under = document.elementFromPoint(event.clientX, event.clientY), target = under && under.closest('.zone[data-zone]');
            host.querySelectorAll('.zone.over').forEach(z => { if (z !== target) z.classList.remove('over'); });
            marker.remove();
            drop = null;
            if (!target) return;
            target.classList.add('over');
            const chips = [...target.querySelectorAll('.field-chip')];
            const next = chips.findIndex(c => {
                const b = c.getBoundingClientRect(), middle = b.left + b.width / 2;
                return event.clientY < b.top || event.clientY < b.bottom && (RTL ? event.clientX > middle : event.clientX < middle);
            });
            drop = {zone: target.dataset.zone, index: next < 0 ? chips.length : next};
            if (drop.zone !== 'unused') target.querySelector('.fields').insertBefore(marker, chips[next] || null);
        };
        const onEnd = event => {
            ['pointermove', 'pointerup', 'pointercancel'].forEach((name, i) => removeEventListener(name, i ? onEnd : onMove));
            marker.remove();
            chip.classList.remove('lifted');
            host.querySelectorAll('.zone.over').forEach(z => z.classList.remove('over'));
            if (!ghost) return;
            ghost.remove();
            // The click that ends a drag is not a tap on the field
            const swallow = click => click.stopPropagation();
            addEventListener('click', swallow, {capture: true});
            setTimeout(() => removeEventListener('click', swallow, {capture: true}), 0);
            if (event.type === 'pointerup' && drop) move(chip.dataset.field, drop.zone, drop.index);
        };
        ['pointermove', 'pointerup', 'pointercancel'].forEach((name, i) => addEventListener(name, i ? onEnd : onMove));
    });
    host.addEventListener('click', event => {
        const hit = event.target.closest('[data-field], [data-view], [data-swap], [data-reset], [data-measure], [data-sort]');
        if (!hit) return;
        const {field, view, measure, sort} = hit.dataset;
        if (field) { options(field); return; }
        if (view) pivot.view = Number(view);
        else if (measure) pivot.measure = measure;
        else if (sort) pivot[sort] = (pivot[sort] + 1) % 3;
        else if ('swap' in hit.dataset) [pivot.rows, pivot.cols, pivot.rowSort, pivot.colSort] = [pivot.cols, pivot.rows, pivot.colSort, pivot.rowSort];
        else pivot = fresh();
        render();
        const again = view ? `[data-view="${view}"]` : measure ? '.choose summary' : sort ? `[data-sort="${sort}"]` : '[data-swap]';
        if (host.querySelector(again)) host.querySelector(again).focus();
    });
    // The list opens on the current choice and never hides behind the phone's bottom bar
    host.addEventListener('toggle', event => {
        if (!event.target.matches('.choose') || !event.target.open) return;
        event.target.lastElementChild.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        event.target.querySelector('[aria-checked=true]').focus({preventScroll: true});
    }, true);
    redrawOnResize(draw);
    render();
})();

/* ---------- Forecast for this month ---------- */
(function () {
    const host = document.getElementById('forecast'), SPANS = [3, 6, 12];
    const today = parseDay(DATA.today), thisMonth = DATA.today.slice(0, 7);
    let span = 1, category = '';
    function render() {
        const months = Array.from({length: SPANS[span]}, (_, i) => new Date(today.getFullYear(), today.getMonth() - SPANS[span] + i, 1));
        const rows = EXPENSES.filter(e => !category || e.category.key === category);
        const keyOf = m => m.getFullYear() + '-' + String(m.getMonth() + 1).padStart(2, '0');
        // Start at the first month with spending, so months before the app was used don't pull the average down
        const first = EXPENSES.length ? EXPENSES[EXPENSES.length - 1].month : thisMonth;
        const used = months.filter(m => keyOf(m) >= first);
        const values = used.map(m => sumOf(rows.filter(e => e.month === keyOf(m)).map(e => e.value)));
        const spent = sumOf(rows.filter(e => e.month === thisMonth).map(e => e.value)), average = values.length ? sumOf(values) / values.length : 0;
        host.innerHTML = `<div class="between heading"><h2>${fill(T.forecast, monthLabel(today, {month: 'long'}))}</h2><div class="actions"><select aria-label="${T.category_filter}"><option value="">${T.all_categories}</option>${DATA.categories.map(c => `<option value="${c.key}"${c.key === category ? ' selected' : ''}>${escapeHtml(c.label)}</option>`).join('')}</select>${segment(SPANS.map(n => T['months_' + n]), span, 'span')}</div></div>
            ${average ? `<div class="figure">${money(Math.max(spent, average))}</div><div class="viz"></div>` : `<p class="muted">${T.no_history}</p>`}`;
        if (average) lineChart(host.querySelector('.viz'), {labels: used.map(m => monthLabel(m)), tip: i => monthLabel(used[i], {month: 'long', year: 'numeric'}), series: [{name: T.spent, values, color: '#007b68', fill: true}],
            pick: i => { location.href = `/expenses/?month=${keyOf(used[i])}${category ? '&category=' + category : ''}`; }});
    }
    host.addEventListener('change', event => { category = event.target.value; render(); host.querySelector('select').focus(); });
    host.addEventListener('click', event => {
        const hit = event.target.closest('[data-span]');
        if (hit) { span = Number(hit.dataset.span); render(); host.querySelector(`[data-span="${span}"]`).focus(); }
    });
    redrawOnResize(render);
    render();
})();
