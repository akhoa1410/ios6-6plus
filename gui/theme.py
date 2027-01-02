"""gui/theme.py — Clean dark/slate native GTK3 CSS stylesheet for ios6-6plus GUI."""

APP_CSS = b"""
window, .background {
    background-color: #12151c;
    color: #e6edf3;
}

headerbar {
    background: linear-gradient(to bottom, #1b202b, #161a23);
    border-bottom: 1px solid #2b3344;
    color: #f0f6fc;
    min-height: 46px;
}

headerbar .title {
    font-weight: 700;
    font-size: 14px;
    color: #f0f6fc;
}

headerbar .subtitle {
    font-size: 11px;
    color: #8b949e;
}

.nav-sidebar {
    background-color: #161a23;
    border-right: 1px solid #262e3d;
    padding: 8px 6px;
}

.nav-sidebar row {
    border-radius: 8px;
    padding: 9px 10px;
    margin: 2px 4px;
    color: #c9d1d9;
}

.nav-sidebar row:selected {
    background-color: #1f6feb;
    color: #ffffff;
    font-weight: 700;
}

.nav-sidebar row:hover:not(:selected) {
    background-color: #212836;
}

.page-container {
    padding: 16px 20px;
    background-color: #12151c;
}

.page-title {
    font-size: 19px;
    font-weight: 700;
    color: #f0f6fc;
}

.page-subtitle {
    font-size: 12px;
    color: #8b949e;
}

.card {
    background-color: #181d27;
    border: 1px solid #283142;
    border-radius: 10px;
    padding: 14px 16px;
}

.card-warn {
    background-color: #241b12;
    border: 1px solid #6e461b;
    border-radius: 10px;
    padding: 14px 16px;
}

.card-danger {
    background-color: #261417;
    border: 1px solid #7a2630;
    border-radius: 10px;
    padding: 14px 16px;
}

.card-title {
    font-size: 14px;
    font-weight: 700;
    color: #f0f6fc;
}

.card-desc {
    font-size: 12px;
    color: #9aa5b4;
}

.badge-ok {
    background-color: #133926;
    color: #3fb950;
    border: 1px solid #238636;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}

.badge-warn {
    background-color: #3b2a10;
    color: #e3b341;
    border: 1px solid #9e6a03;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}

.badge-err {
    background-color: #3d181e;
    color: #ff7b72;
    border: 1px solid #da3633;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}

.badge-info {
    background-color: #122844;
    color: #58a6ff;
    border: 1px solid #1f6feb;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}

button.action-btn {
    background-image: none;
    background-color: #212836;
    color: #e6edf3;
    border: 1px solid #344056;
    border-radius: 7px;
    padding: 7px 13px;
    font-weight: 600;
    font-size: 12px;
}

button.action-btn:hover {
    background-color: #2b3447;
    border-color: #4d5d7a;
}

button.btn-primary {
    background-image: none;
    background-color: #1f6feb;
    color: #ffffff;
    border: 1px solid #388bfd;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 700;
    font-size: 12px;
}

button.btn-primary:hover {
    background-color: #388bfd;
}

button.btn-success {
    background-image: none;
    background-color: #238636;
    color: #ffffff;
    border: 1px solid #2ea043;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 700;
    font-size: 12px;
}

button.btn-success:hover {
    background-color: #2ea043;
}

button.btn-danger {
    background-image: none;
    background-color: #b62324;
    color: #ffffff;
    border: 1px solid #da3633;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 700;
    font-size: 12px;
}

button.btn-danger:hover {
    background-color: #da3633;
}

button.btn-subtle {
    background-image: none;
    background-color: #181d27;
    color: #c9d1d9;
    border: 1px solid #2c3547;
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 11px;
}

button.btn-subtle:hover {
    background-color: #252d3d;
}

entry, combobox button {
    background-color: #0e1117;
    color: #e6edf3;
    border: 1px solid #303a4d;
    border-radius: 6px;
    padding: 5px 8px;
}

.terminal-dock {
    background-color: #0d1016;
    border-top: 1px solid #2b3344;
}

.terminal-toolbar {
    background-color: #151922;
    border-bottom: 1px solid #252d3d;
    padding: 4px 8px;
}

notebook > header {
    background-color: #151922;
    border-bottom: 1px solid #252d3d;
}

notebook > header tab {
    padding: 6px 12px;
    color: #8b949e;
    font-size: 12px;
    font-weight: 600;
}

notebook > header tab:checked {
    color: #58a6ff;
    border-bottom: 2px solid #58a6ff;
}

.dfu-timer-big {
    font-size: 24px;
    font-weight: 800;
    color: #58a6ff;
}

.mono {
    font-family: monospace;
    font-size: 11px;
    color: #9aa5b4;
}
"""
