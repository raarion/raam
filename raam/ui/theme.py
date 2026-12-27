from ..core.config import HOME

CSS = """
window, window .view, window textview text {
  background-color: @bg; color: @fg; }
window { font-family: "Plus Jakarta Sans", "Inter", "Cantarell", "Noto Sans", sans-serif; font-size: 13px; }
headerbar.minifm-header { background: @side; border: none; border-bottom: 1px solid @line;
  box-shadow: none; min-height: 54px; padding: 0 10px; color: @fg; }
button { background: transparent; background-image: none; border: 1px solid transparent;
  border-radius: 8px; box-shadow: none; text-shadow: none; color: @fg; padding: 5px 10px; }
button:hover { background-color: @hover; }
button:checked, button:active { background-color: @soft; color: @accent; }
button:focus { border-color: @accent; }
button:disabled { opacity: 0.35; }
button.primary { background-color: @accent; color: @on_accent; font-weight: 600; border-radius: 999px; padding: 6px 16px; }
button.primary:hover { background-color: shade(@accent, 1.12); }
button.primary label { color: @on_accent; }
button.chip { border: 1px solid @line; border-radius: 999px; background-color: @card; padding: 4px 14px; }
button.chip:hover { border-color: @accent; }
button.destructive-action, button.destructive-action label { color: @danger; }
button.destructive-action { border: 1px solid @danger; }
entry { background: @bg; background-image: none; color: @fg; border: 1px solid @line;
  border-radius: 9px; box-shadow: none; min-height: 32px; }
entry:focus { border-color: @accent; }
.sidebar-pane, .sidebar-pane .view { background-color: @side; }
.sidebar-pane .view { padding: 7px 6px; }
.inspector-pane { border-left: 1px solid @line; }
.section-label { font-size: 12px; font-weight: 600; color: @muted; }
treeview.view { padding: 7px 8px; }
treeview.view:hover { background-color: @hover; }
treeview.view:selected, textview text selection {
  background-color: @soft; color: @fg; }
treeview header button { border-radius: 0; border-bottom: 1px solid @line;
  color: @muted; font-size: 12px; font-weight: 600; padding: 9px 10px; }
notebook, notebook stack { background: @bg; border: none; }
notebook header { background: @bg; border: none; border-bottom: 1px solid @line; padding: 0 8px; }
notebook tab { padding: 8px 14px; color: @muted; border: none; box-shadow: none; }
notebook tab:checked { color: @fg; box-shadow: inset 0 -2px @accent; }
.mono-view, .mono-view text { font-family: "JetBrains Mono", "Fira Code", monospace; font-size: 12px; }
.meta-caption { font-size: 12px; color: @muted; }
.statusbar-bar { background-color: @side; border-top: 1px solid @line; padding: 5px 12px; font-size: 12px; color: @muted; }
spinner { color: @accent; }
paned > separator { background: @line; min-width: 1px; }
.empty-state { font-size: 15px; color: @muted; }
dialog, dialog box, messagedialog, .raam-float { background-color: @bg; color: @fg; }
menubar { background-color: @side; color: @fg; border-bottom: 1px solid @line; }
menu { background-color: @card; color: @fg; border: 1px solid @line; }
menubar > menuitem:hover, menu menuitem:hover { background-color: @soft; color: @fg; }
progressbar trough { background-color: @line; border: none; min-height: 6px; border-radius: 3px; }
progressbar progress { background-color: @accent; border: none; min-height: 6px; border-radius: 3px; }
.card { background-color: @card; border: 1px solid @line; border-radius: 15px; transition: border-color 160ms ease-out; }
.card:hover { border-color: alpha(@accent, 0.55); }
.card-title { font-size: 15px; font-weight: 700; }
.card-big { font-size: 26px; font-weight: 800; color: @accent; }
.badge { background-color: @soft; color: @accent; border-radius: 999px; padding: 1px 9px; font-size: 11px; font-weight: 600; }
.page-title { font-size: 28px; font-weight: 800; color: @accent; }
"""

THEME_FILE = HOME / ".minifm_theme"
PALETTES = {  # bg, side, fg, muted, line, hover, accent, soft, card, on_accent, danger
    False: "#faf7f5 #f3ede9 #2a161c #765e66 #e8ddd7 #f1e9e4 #7a1c35 #f3dfe3 #ffffff #ffffff #b3261e",
    True: "#12070b #180b10 #f4e9ec #b59ca4 #3b1e28 #261219 #e8899b #44202c #1c0c12 #2a0a12 #ff7a68",
}
