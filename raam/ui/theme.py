from ..core.config import HOME

CSS = """
window.minifm-window, window.minifm-window .view, window.minifm-window textview text {
  background-color: @bg; color: @fg; }
window.minifm-window { font-family: "Inter", "Cantarell", "Noto Sans", sans-serif; font-size: 13px; }
headerbar.minifm-header { background: @side; border: none; border-bottom: 1px solid @line;
  box-shadow: none; min-height: 54px; padding: 0 10px; color: @fg; }
.minifm-window button { background: transparent; background-image: none; border: 1px solid transparent;
  border-radius: 8px; box-shadow: none; text-shadow: none; color: @fg; padding: 5px 10px; }
.minifm-window button:hover { background-color: @hover; }
.minifm-window button:checked, .minifm-window button:active { background-color: @soft; color: @accent; }
.minifm-window button:focus { border-color: @accent; }
.minifm-window button:disabled { opacity: 0.35; }
.minifm-window button.primary { background-color: @accent; color: @bg; font-weight: 600; }
.minifm-window entry { background: @bg; background-image: none; color: @fg; border: 1px solid @line;
  border-radius: 9px; box-shadow: none; min-height: 32px; }
.minifm-window entry:focus { border-color: @accent; }
.sidebar-pane, .sidebar-pane .view { background-color: @side; }
.sidebar-pane .view { padding: 7px 6px; }
.inspector-pane { border-left: 1px solid @line; }
.section-label { font-size: 12px; font-weight: 600; color: @muted; }
.minifm-window treeview.view { padding: 7px 8px; }
.minifm-window treeview.view:hover { background-color: @hover; }
.minifm-window treeview.view:selected, .minifm-window textview text selection {
  background-color: @soft; color: @fg; }
.minifm-window treeview header button { border-radius: 0; border-bottom: 1px solid @line;
  color: @muted; font-size: 12px; font-weight: 600; padding: 9px 10px; }
.minifm-window notebook, .minifm-window notebook stack { background: @bg; border: none; }
.minifm-window notebook header { background: @bg; border: none; border-bottom: 1px solid @line; padding: 0 8px; }
.minifm-window notebook tab { padding: 8px 14px; color: @muted; border: none; box-shadow: none; }
.minifm-window notebook tab:checked { color: @fg; box-shadow: inset 0 -2px @accent; }
.mono-view, .mono-view text { font-family: "JetBrains Mono", "Fira Code", monospace; font-size: 12px; }
.meta-caption { font-size: 12px; color: @muted; }
.statusbar-bar { background-color: @side; border-top: 1px solid @line; padding: 5px 12px; font-size: 12px; color: @muted; }
.minifm-window spinner { color: @accent; }
.minifm-window paned > separator { background: @line; min-width: 1px; }
.empty-state { font-size: 15px; color: @muted; }
"""

THEME_FILE = HOME / ".minifm_theme"
PALETTES = {  # bg, side, fg, muted, line, hover, accent, soft
    False: "#ffffff #f3f6f7 #17252b #5f7178 #e2e9eb #eaf1f2 #0b7a75 #d5efec",
    True: "#172126 #111a1e #e4eef0 #8fa4ab #27363d #1f2d33 #4fd1c5 #1c4044",
}
