from ..core.config import HOME

CSS = """
window, window .view, window textview text {
  background-color: @bg; color: @fg; }
window { font-family: "Plus Jakarta Sans", "Inter", "Cantarell", "Noto Sans", sans-serif; font-size: 13px; }
headerbar.minifm-header { background: @card; border: none; border-bottom: 1px solid @line;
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
treeview.view { padding: 9px 8px; }
treeview.view:hover { background-color: @hover; }
treeview.view:selected, textview text selection {
  background-color: @soft; color: @fg; }
treeview header button { border-radius: 0; border-bottom: 1px solid @line;
  color: @muted; font-size: 11px; font-weight: 700; padding: 8px 10px; background-color: @bg; }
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
menubar, menubar > menuitem { background: transparent; background-image: none; color: @fg; border: none; box-shadow: none; }
menubar > menuitem { padding: 6px 10px; border-radius: 8px; }
menu { background-color: @card; color: @fg; border: 1px solid @line; }
menubar > menuitem:hover, menu menuitem:hover { background-color: @soft; color: @fg; }
progressbar trough { background-color: @line; border: none; min-height: 6px; border-radius: 3px; }
progressbar progress { background-color: @accent; border: none; min-height: 6px; border-radius: 3px; }
.brandbar { background-color: @card; border-bottom: 1px solid @line; }
.wordmark { font-size: 21px; font-weight: 800; }
.userchip { background-color: @soft; color: @accent; font-weight: 700; border-radius: 999px; padding: 6px 14px; }
.card { background-color: @card; border: 1px solid @line; border-radius: 16px; box-shadow: 0 2px 8px alpha(black, 0.07); transition: border-color 160ms ease-out; }
.card:hover { border-color: alpha(@accent, 0.55); }
.card-title { font-size: 15px; font-weight: 700; }
.section-title { font-size: 17px; font-weight: 800; }
.row-title { font-weight: 600; }
.card-big { font-size: 28px; font-weight: 800; }
.page-title { font-size: 26px; font-weight: 800; }
.tile { background-color: @soft; color: @accent; border-radius: 11px; }
.tile image { color: @accent; }
.badge { background-color: @soft; color: @accent; border-radius: 999px; padding: 2px 10px; font-size: 11px; font-weight: 600; }
.badge-ok { background-color: alpha(#1f9d5b, 0.16); color: #1f9d5b; border-radius: 6px; padding: 1px 8px; font-size: 11px; font-weight: 700; }
button.row { border: 1px solid @line; border-radius: 12px; padding: 7px 10px; background-color: transparent; }
button.row:hover { background-color: @hover; border-color: alpha(@accent, 0.45); }
.card button.primary, .card button.chip { border-radius: 10px; padding: 8px 14px; }
button.primary { background-image: linear-gradient(to bottom right, shade(@accent, 1.18), @accent); border: none; box-shadow: 0 3px 9px alpha(@accent, 0.30); }
.card progressbar trough, .card progressbar progress { min-height: 9px; border-radius: 5px; }
.actionbar { background-color: @card; border: 1px solid @line; border-radius: 14px; margin: 8px 10px; padding: 7px 10px; }
.actionbar button.primary, .actionbar button.chip, .actionbar button { border-radius: 9px; }
button.nav { padding: 7px 10px; border-radius: 9px; }
button.nav image { color: @accent; }
.sidebar-pane .view:selected { border-radius: 9px; }
.inspector-pane { background-color: @card; }
.inspector-pane notebook, .inspector-pane notebook stack, .inspector-pane notebook header { background-color: @card; }
.card progressbar progress { background-image: linear-gradient(to right, @accent, shade(@accent, 1.45)); }
"""

THEME_FILE = HOME / ".minifm_theme"
PALETTES = {  # bg, side, fg, muted, line, hover, accent, soft, card, on_accent, danger
    False: "#faf7f6 #f4eeec #1c1417 #6f5f63 #ece3e1 #f6f0ef #a90f32 #fbe4e8 #ffffff #ffffff #b3261e",
    True: "#14060a #1a090e #f7eef0 #bca6ab #43202a #2a111a #c51f41 #3a111d #1f0b11 #ffffff #ff7a68",
}
