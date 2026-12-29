'use strict';
// Shared by every signed-in page. Pages work without it: forms open as pages of their own.
const T = JSON.parse(document.getElementById('ui-text').textContent);
const RTL = document.documentElement.dir === 'rtl';
const modal = document.getElementById('modal');

const fill = (text, ...values) => values.reduce((out, value) => out.replace('{}', () => value), text);
const escapeHtml = value => String(value).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const figures = value => Number(value).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const withSymbol = text => `<bdi dir="ltr" class="money">${T.symbol} ${text}</bdi>`;
const money = value => withSymbol(figures(value));
const shortMoney = value => withSymbol(figures(value).replace(/\.00$/, ''));
const icon = path => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>`;
const cents = value => Math.round(value * 100) / 100;
const closeButton = () => `<button type="button" class="link close" data-close aria-label="${T.close}">${icon(T.icons.close)}</button>`;

/* ---------- Dialogs ---------- */

function openDialog(html) {
    modal.innerHTML = html;
    if (!modal.open) modal.showModal();
}

// Shows the form of another page on top of this one. Saving it is an ordinary submit.
async function openSheet(url) {
    let response;
    try {
        response = await fetch(url, {credentials: 'same-origin'});
    } catch (error) {
        location.href = url;
        return;
    }
    const page = new DOMParser().parseFromString(await response.text(), 'text/html');
    const sheet = page.querySelector('.sheet');
    if (!response.ok || !sheet) {
        location.href = url;
        return;
    }
    sheet.querySelectorAll('form:not([action])').forEach(form => form.setAttribute('action', response.url));
    // A message waiting for this page would otherwise be lost
    const notices = [...page.querySelectorAll('#main-content > .alert')].map(alert => alert.outerHTML).join('');
    openDialog(closeButton() + notices + sheet.innerHTML);
    prepareForms(modal);
    const first = modal.querySelector('input:not([type=hidden]):not([type=radio]), select');
    if (first) first.focus();
}

document.addEventListener('click', event => {
    const plain = !(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button);
    const opener = event.target.closest('a[data-modal]');
    if (opener && plain) {
        event.preventDefault();
        openSheet(opener.href);
        return;
    }
    if (event.target.closest('[data-close]') && modal.contains(event.target)) {
        event.preventDefault();
        modal.close();
    }
    if (event.target === modal) modal.close();
    document.querySelectorAll('details.menu[open]').forEach(menu => { if (!menu.contains(event.target)) menu.open = false; });
});

document.addEventListener('keydown', event => {
    const menu = event.target.closest && event.target.closest('details.menu[open]');
    if (!menu) return;
    const choices = [...menu.querySelectorAll('div a, div button')], at = choices.indexOf(event.target);
    if (event.key === 'Escape') { menu.open = false; menu.firstElementChild.focus(); }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        choices[(at + (event.key === 'ArrowDown' ? 1 : choices.length - 1) + choices.length) % choices.length].focus();
    }
});

/* ---------- Forms ---------- */

function prepareForms(root) {
    root.querySelectorAll('[aria-invalid="true"]').forEach(input => {
        const list = input.parentNode.querySelector('.errorlist');
        if (!list) return;
        list.id = list.id || input.id + '_error';
        input.setAttribute('aria-describedby', list.id);
    });
    root.querySelectorAll('[data-payment-form]').forEach(paymentPreview);
    root.querySelectorAll('[data-debt-form]').forEach(debtPreview);
    root.querySelectorAll('[data-switch]').forEach(select => select.addEventListener('change', () => {
        if (modal.contains(select)) openSheet(select.value);
        else location.href = select.value;
    }));
}

function paymentPreview(form) {
    const note = form.querySelector('[data-preview]'), field = form.elements.amount;
    const {total, paid, due, monthly} = form.dataset, others = cents(paid - form.dataset.this);
    const show = () => {
        const amount = Number(field.value), room = cents(total - others);
        note.hidden = !field.value;
        if (amount > room) { note.innerHTML = fill(T.too_much, money(room)); return; }
        const left = cents(room - amount), gap = cents(others + amount - due);
        const status = !left ? T.paid_off : !monthly ? '' : !gap ? T.on_target : fill(gap > 0 ? T.ahead : T.behind, shortMoney(Math.abs(gap)));
        note.innerHTML = [status, left ? fill(T.left, money(left)) : '',
            left && monthly ? fill(T.payments_left, Math.ceil(+(left / monthly).toFixed(4))) : ''].filter(Boolean).join(' · ');
    };
    field.addEventListener('input', show);
    show();
}

function debtPreview(form) {
    const note = form.querySelector('[data-preview]'), {kind, icon: icons, amount, monthly_payment: monthly, already_paid: already} = form.elements;
    // The first icons are the kinds' own, in the same order
    const own = () => icons[kind.selectedIndex].value;
    let picked = icons.value !== own();
    form.addEventListener('input', event => {
        if (event.target.name === 'icon') picked = true;
        if (event.target === kind && !picked) icons.value = own();
        show();
    });
    function show() {
        const left = amount.value - (already ? already.value : form.dataset.paid);
        const count = Math.ceil(+(left / monthly.value).toFixed(4));
        note.hidden = !(amount.value > 0 && monthly.value > 0 && left >= 0);
        note.textContent = fill(T.payments_left, count);
    }
    show();
}

prepareForms(document);
const invalid = document.querySelector('[aria-invalid="true"]');
if (invalid) invalid.focus();

// A double tap must not record the same money twice
document.addEventListener('submit', event => {
    const form = event.target;
    if (form.method !== 'post') return;
    if (form.dataset.sent) { event.preventDefault(); return; }
    form.dataset.sent = '1';
});
window.addEventListener('pageshow', () => document.querySelectorAll('form[data-sent]').forEach(form => { delete form.dataset.sent; }));
document.querySelectorAll('[data-submit]').forEach(select => select.addEventListener('change', () => select.form.submit()));

/* ---------- Hiding debt amounts, for when someone is looking ---------- */

const hideButton = document.querySelector('[data-hide-debts]');
const nameHideButton = () => { hideButton.textContent = document.documentElement.classList.contains('hide-debts') ? T.show_debts : T.hide_debts; };
hideButton.addEventListener('click', () => {
    const hidden = document.documentElement.classList.toggle('hide-debts');
    try { hidden ? localStorage.setItem('hide-debts', '1') : localStorage.removeItem('hide-debts'); } catch (error) { /* private window */ }
    nameHideButton();
});
nameHideButton();
