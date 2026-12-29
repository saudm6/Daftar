'use strict';
(function () {
    const data = JSON.parse(document.getElementById('trend-data').textContent), host = document.getElementById('trend');
    const buttons = [...document.querySelectorAll('[data-trend-switch] button')];
    const now = document.querySelector('[data-trend-now]'), before = document.querySelector('[data-trend-before]');
    const thisMonth = parseDay(data.month), lastMonth = parseDay(data.last_month), monthName = now.textContent;
    let yearly = false;
    function draw() {
        buttons.forEach((button, i) => button.setAttribute('aria-pressed', Boolean(i) === yearly));
        before.hidden = yearly;
        now.textContent = yearly ? T.last_12 : monthName;
        if (yearly) {
            const months = data.year.map(row => parseDay(row.month));
            lineChart(host, {labels: months.map(m => monthLabel(m)), tip: i => monthLabel(months[i], {month: 'long', year: 'numeric'}),
                series: [{name: T.spent, values: data.year.map(row => row.total), color: '#007b68', fill: true}],
                pick: i => { location.href = '/expenses/?month=' + data.year[i].month.slice(0, 7); }});
        } else {
            lineChart(host, {labels: data.current.map((_, i) => i + 1 + ' ' + monthLabel(thisMonth)),
                series: [{name: monthLabel(thisMonth), values: data.current, color: '#007b68', fill: true},
                         {name: monthLabel(lastMonth), values: data.previous, color: '#9ab9b3', dash: true}]});
        }
    }
    buttons.forEach((button, i) => button.addEventListener('click', () => { yearly = Boolean(i); draw(); }));
    redrawOnResize(draw);
    draw();
})();
