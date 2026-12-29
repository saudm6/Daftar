"""Line icons drawn on a 24 by 24 grid, by name: pages, actions, spending categories and debts."""

ICONS = {
    # Pages
    'overview': 'M3 4h7v7H3z M14 4h7v4h-7z M3 15h7v5H3z M14 12h7v8h-7z',
    'expenses': 'M5 3h14v18l-3-2-4 2-4-2-3 2z M9 8h6 M9 12h4',
    'insights': 'M4 20V11M12 20V4M20 20V8',
    'debts': 'M3 10l9-6 9 6H3z M5 13v5 M12 13v5 M19 13v5 M3 21h18',
    'savings': 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0 M7 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0 M12 12l9-9M17 3v4h4',
    # Actions
    'add': 'M5 12h14M12 5v14',
    'go': 'M4 12h16 M14 6l6 6-6 6',
    'close': 'M6 6l12 12M6 18L18 6',
    'swap': 'M3 7h17l-4-4M21 17H4l4 4',
    'grip': 'M9 6v.1M15 6v.1M9 12v.1M15 12v.1M9 18v.1M15 18v.1',
    'down': 'M6 9l6 6 6-6',
    'tick': 'M5 12l5 5 9-10',
    # Spending categories
    'food': 'M3 4h3l3 12h10l2-9H7 M10 19v1 M18 19v1',
    'transport': 'M3 17v-5l3-6h12l3 6v5H3z M3 12h18 M7 15h1 M16 15h1 M5 17v2 M19 17v2',
    'car_repairs': 'M14.5 6a4.5 4.5 0 0 1 6-2l-3 3 .5 2.5 2.5.5 3-3a4.5 4.5 0 0 1-6 5.5L9 21l-4-4 8.5-8.5a4.5 4.5 0 0 1 1-2.5z',
    'housing': 'M3 10l9-7 9 7v11h-7v-7h-4v7H3z',
    'bills': 'M14 2L4 14h7l-1 8 10-13h-7z',
    'shopping': 'M5 8h14l2 13H3z M9 10V6a3 3 0 0 1 6 0v4',
    'health': 'M12 20C5 15 3 12 3 8.5a4.5 4.5 0 0 1 9-1 4.5 4.5 0 0 1 9 1c0 3.5-2 6.5-9 11.5z',
    'education': 'M2 9l10-5 10 5-10 5zM6 11v5c3 3 9 3 12 0v-5',
    'entertainment': 'M3 5h18v14H3zM10 9l5 3-5 3z',
    'travel': 'M21 3L3 10l7 3 3 8zM21 3L10 13',
    'debt_repayment': 'M3 6h18v12H3zM3 10h18M7 15h3',
    'other': 'M5 12v.1M12 12v.1M19 12v.1',
    # Debts
    'person': 'M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8M4 21c0-5 3-7 8-7s8 2 8 7',
    'money': 'M3 6h18v12H3zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M6 9v.1M18 15v.1',
    'phone': 'M7 2h10v20H7zM11 18.5h2',
    'laptop': 'M5 5h14v10H5zM2 19h20l-3-4H5z',
    'motorbike': 'M5 13a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7M19 13a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7M5 16.5l4-6h6l4 6M9 10.5l3 6h3M13 6h3l3 10.5',
    'boat': 'M3 15h18l-3 5H6zM12 15V3l7 9h-7M12 6l-6 6h6',
    'ring': 'M12 9a6 6 0 1 0 0 12 6 6 0 0 0 0-12M9 3h6l2 3-5 3-5-3z',
    'sofa': 'M5 11V7q0-2 2-2h10q2 0 2 2v4M3 11h3v4h12v-4h3v8H3zM5 19v2M19 19v2',
    'briefcase': 'M3 8h18v12H3zM9 8V4h6v4M3 13h18',
    'gift': 'M4 11h16v10H4zM3 7h18v4H3zM12 7v14M12 7C8 7 7 3 9.5 3S12 7 12 7s0-4 2.5-4S16 7 12 7',
}
ICONS.update({'car': ICONS['transport'], 'house': ICONS['housing'], 'study': ICONS['education'],
              'card': ICONS['debt_repayment'], 'bank': ICONS['debts'], 'plane': ICONS['travel'],
              'heart': ICONS['health'], 'wrench': ICONS['car_repairs']})

# One family of greens, dark for what usually costs most. Every chart also names its parts.
CATEGORY_COLORS = {
    'housing': '#0d4a43', 'food': '#17695c', 'shopping': '#2f8975', 'transport': '#56a690',
    'bills': '#82c0ad', 'health': '#3f7f86', 'debt_repayment': '#5b7f73', 'car_repairs': '#7aa7ad',
    'education': '#94b8a8', 'entertainment': '#a9d4c5', 'travel': '#b9cf9f', 'other': '#b9c4bf',
}
