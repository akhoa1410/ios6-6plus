"""gui/theme.py — Clean, minimalist Light-only native GTK3 stylesheet for ios6-6plus."""

APP_CSS = b"""
window, .background {
    background-color: #f6f8fa;
    color: #1f2328;
}

headerbar {
    background-color: #ffffff;
    background-image: none;
    border-bottom: 1px solid #d0d7de;
    color: #1f2328;
    min-height: 38px;
    box-shadow: none;
}

headerbar .title {
    font-weight: 700;
    font-size: 12.5px;
    color: #1f2328;
}

headerbar .subtitle {
    font-size: 10.5px;
    color: #57606a;
}

.nav-sidebar {
    background-color: #ffffff;
    border-right: 1px solid #d0d7de;
    padding: 6px 6px;
}

.nav-sidebar list {
    background-color: #ffffff;
}

.nav-sidebar row {
    border-radius: 5px;
    padding: 6px 9px;
    margin: 1px 0px;
    color: #24292f;
    background-color: transparent;
    font-size: 12px;
    font-weight: 500;
}

.nav-sidebar row:selected {
    background-color: #eaf2ff;
    color: #0969da;
    font-weight: 700;
}

.nav-sidebar row:selected label {
    color: #0969da;
}

.nav-sidebar row:hover:not(:selected) {
    background-color: #f3f4f6;
}

.page-container {
    padding: 14px 18px;
    background-color: #f6f8fa;
}

.page-title {
    font-size: 16px;
    font-weight: 700;
    color: #1f2328;
}

.page-subtitle {
    font-size: 11.5px;
    color: #57606a;
    margin-bottom: 2px;
}

.card {
    background-color: #ffffff;
    border: 1px solid #d0d7de;
    border-radius: 7px;
    padding: 11px 14px;
}

.card-warn {
    background-color: #fffdf5;
    border: 1px solid #e2c574;
    border-radius: 7px;
    padding: 11px 14px;
}

.card-danger {
    background-color: #fff8f8;
    border: 1px solid #f0b5b8;
    border-radius: 7px;
    padding: 11px 14px;
}

.card-info {
    background-color: #f4f9ff;
    border: 1px solid #b6e3ff;
    border-radius: 7px;
    padding: 11px 14px;
}

.card-title {
    font-size: 12.5px;
    font-weight: 700;
    color: #1f2328;
}

.card-desc {
    font-size: 11.5px;
    color: #57606a;
}

.hw-footer {
    background-color: #f6f8fa;
    border: 1px solid #d8dee4;
    border-radius: 5px;
    padding: 6px 8px;
}

.hw-footer-title {
    font-size: 11px;
    font-weight: 700;
    color: #1f2328;
}

.hw-footer-sub {
    font-family: monospace;
    font-size: 10px;
    color: #57606a;
}

.badge-ok {
    background-color: #dafbe1;
    color: #116329;
    border: 1px solid #aceebb;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

.badge-warn {
    background-color: #fff8c5;
    color: #7d4e00;
    border: 1px solid #eac54f;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

.badge-err {
    background-color: #ffebe9;
    color: #a40e26;
    border: 1px solid #ffcecb;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

.badge-info {
    background-color: #ddf4ff;
    color: #0969da;
    border: 1px solid #b6e3ff;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

button.action-btn {
    background-image: none;
    background-color: #ffffff;
    color: #24292f;
    border: 1px solid #d0d7de;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    box-shadow: none;
}

button.action-btn:hover {
    background-color: #f3f4f6;
    border-color: #afb8c1;
}

button.btn-primary {
    background-image: none;
    background-color: #0969da;
    color: #ffffff;
    border: 1px solid #0969da;
    border-radius: 6px;
    padding: 6px 13px;
    font-weight: 600;
    font-size: 12px;
    box-shadow: none;
}

button.btn-primary:hover {
    background-color: #0860ca;
}

button.btn-success {
    background-image: none;
    background-color: #1f883d;
    color: #ffffff;
    border: 1px solid #1f883d;
    border-radius: 6px;
    padding: 6px 13px;
    font-weight: 600;
    font-size: 12px;
    box-shadow: none;
}

button.btn-success:hover {
    background-color: #1a7f37;
}

button.btn-danger {
    background-image: none;
    background-color: #cf222e;
    color: #ffffff;
    border: 1px solid #cf222e;
    border-radius: 6px;
    padding: 6px 13px;
    font-weight: 600;
    font-size: 12px;
    box-shadow: none;
}

button.btn-danger:hover {
    background-color: #a40e26;
}

button.btn-subtle {
    background-image: none;
    background-color: #f6f8fa;
    color: #24292f;
    border: 1px solid #d0d7de;
    border-radius: 5px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 500;
    box-shadow: none;
}

button.btn-subtle:hover {
    background-color: #eaeef2;
}

button.btn-guide {
    background-image: none;
    background-color: #eaf2ff;
    color: #0969da;
    border: 1px solid #b6e3ff;
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 11.5px;
    font-weight: 700;
    box-shadow: none;
}

button.btn-guide:hover {
    background-color: #ddf0ff;
    border-color: #0969da;
}

button.lang-btn {
    background-image: none;
    background-color: #f6f8fa;
    color: #57606a;
    border: 1px solid #d0d7de;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
    box-shadow: none;
    min-height: 24px;
}

button.lang-btn:hover {
    background-color: #eaeef2;
    color: #1f2328;
}

button.lang-btn:checked {
    background-color: #0969da;
    color: #ffffff;
    border-color: #0969da;
}

entry, combobox button {
    background-color: #ffffff;
    color: #1f2328;
    border: 1px solid #d0d7de;
    border-radius: 6px;
    padding: 5px 8px;
}

.terminal-dock {
    background-color: #ffffff;
    border-top: 1px solid #d0d7de;
}

.terminal-toolbar {
    background-color: #f6f8fa;
    border-bottom: 1px solid #d0d7de;
    padding: 3px 8px;
}

notebook > header {
    background-color: #f6f8fa;
    border-bottom: 1px solid #d0d7de;
}

notebook > header tab {
    padding: 3px 10px;
    color: #57606a;
    font-size: 11px;
    font-weight: 600;
}

notebook > header tab:checked {
    color: #0969da;
    background-color: #ffffff;
    border-bottom: 2px solid #0969da;
}

.guide-sidebar {
    background-color: #ffffff;
    border-right: 1px solid #d0d7de;
    padding: 8px 6px;
}

.guide-sidebar list {
    background-color: #ffffff;
}

.guide-sidebar row {
    border-radius: 5px;
    padding: 7px 9px;
    margin: 1px 0px;
    color: #24292f;
    font-size: 11.5px;
}

.guide-sidebar row:selected {
    background-color: #eaf2ff;
    color: #0969da;
    font-weight: 700;
}

.guide-sidebar row:selected label {
    color: #0969da;
}

.guide-sidebar row:hover:not(:selected) {
    background-color: #f3f4f6;
}

.guide-body {
    font-size: 12.5px;
    color: #1f2328;
}

.guide-code {
    background-color: #f6f8fa;
    border: 1px solid #d0d7de;
    border-radius: 6px;
    padding: 9px 11px;
    font-family: monospace;
    font-size: 11px;
    color: #24292f;
}

.guide-footer {
    background-color: #ffffff;
    border-top: 1px solid #d0d7de;
    padding: 8px 14px;
}

.dfu-timer-big {
    font-size: 20px;
    font-weight: 700;
    color: #0969da;
}

.mono {
    font-family: monospace;
    font-size: 11px;
    color: #57606a;
}

progressbar trough {
    background-color: #eaeef2;
    border-radius: 4px;
    min-height: 8px;
}

progressbar progress {
    background-color: #0969da;
    border-radius: 4px;
    min-height: 8px;
}
"""
