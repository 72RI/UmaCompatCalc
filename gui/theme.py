"""Theme palette and QSS stylesheet generator (Python 3.15+)."""

from functools import lru_cache

THEME_PALETTE: frozendict[str, frozendict[str, str]] = frozendict({
    "light": frozendict({
        "bg_main": "#FFE97F",
        "bg_base": "#f5f5f5",
        "text_main": "#000000",
        "bg_box": "#ffffff",
        "border_box": "#cccccc",
        "bg_box_hover": "#f0f0f0",
        "border_box_hover": "#999999",
        "bg_input": "#ffffff",
        "bg_input_hover": "#f0f0f0",
        "bg_input_disabled": "#e0e0e0",
        "text_input_disabled": "#888888",
        "bg_error": "#ffcccc",
        "bg_grid_cell": "#fafafa",
        "border_grid_cell": "#dddddd",
        "bg_toast": "#333333",
        "text_toast": "#ffffff",
        "border_toast": "#555555",
        "bg_toast_btn": "#555555",
        "border_toast_btn": "#777777",
        "bg_toast_btn_hover": "#666666",
        "bg_toggle_checked": "#b2ebf2",
        "border_toggle_checked": "#0097a7",
        "bg_toggle_checked_hover": "#a3dce3",
        "bg_popup_btn": "#eeeeee",
    }),
    "dark": frozendict({
        "bg_main": "#2b2b2b",
        "bg_base": "#121212",
        "text_main": "#e0e0e0",
        "bg_box": "#1e1e1e",
        "border_box": "#444444",
        "bg_box_hover": "#2a2a2a",
        "border_box_hover": "#666666",
        "bg_input": "#2c2c2c",
        "bg_input_hover": "#3c3c3c",
        "bg_input_disabled": "#222222",
        "text_input_disabled": "#777777",
        "bg_error": "#660000",
        "bg_grid_cell": "#252525",
        "border_grid_cell": "#444444",
        "bg_toast": "#e0e0e0",
        "text_toast": "#111111",
        "border_toast": "#aaaaaa",
        "bg_toast_btn": "#cccccc",
        "border_toast_btn": "#999999",
        "bg_toast_btn_hover": "#bbbbbb",
        "bg_toggle_checked": "#005662",
        "border_toggle_checked": "#00838f",
        "bg_toggle_checked_hover": "#006064",
        "bg_popup_btn": "#333333",
    }),
})


@lru_cache(maxsize=2)
def get_global_stylesheet(is_dark: bool) -> str:
    """get_global_stylesheet function"""
    p = THEME_PALETTE["dark" if is_dark else "light"]
    return f"""
        QWidget {{
            color: {p["text_main"]};
            font-family: sans-serif;
        }}
        QMainWindow {{
            background-color: {p["bg_base"]};
        }}
        QMenuBar {{
            background-color: {p["bg_base"]};
            color: {p["text_main"]};
        }}
        QMenuBar::item {{
            background-color: transparent;
            padding: 4px 8px;
        }}
        QMenuBar::item:selected {{
            background-color: {p["bg_box_hover"]};
            border-radius: 4px;
        }}
        QMenuBar::item:disabled {{
            color: {p["text_input_disabled"]};
        }}
        QMenu {{
            background-color: {p["bg_box"]};
            color: {p["text_main"]};
            border: 1px solid {p["border_box"]};
            padding: 4px 0px;
        }}
        QMenu::item {{
            background-color: transparent;
            padding: 6px 24px;
        }}
        QMenu::item:selected {{
            background-color: {p["bg_box_hover"]};
        }}
        QMenu::item:disabled {{
            color: {p["text_input_disabled"]};
            background-color: {p["bg_input_disabled"]};
        }}
        QMenu::separator {{
            height: 1px;
            background-color: {p["border_box"]};
            margin: 4px 0px;
        }}
        #CentralWidget {{
            background-color: {p["bg_main"]};
        }}
        #ClickableBox {{
            background-color: {p["bg_box"]};
            border: 1px solid {p["border_box"]};
            border-radius: 8px;
        }}
        #ClickableBox:hover {{
            background-color: {p["bg_box_hover"]};
            border: 1px solid {p["border_box_hover"]};
        }}
        ResultGridWidget[is_thumbnail="true"] QLabel[is_grid_cell="true"] {{
            font-size: 10px; font-weight: bold; border: 1px solid {p["border_grid_cell"]};
            background-color: {p["bg_grid_cell"]}; border-radius: 3px;
        }}
        ResultGridWidget[is_thumbnail="false"] QLabel[is_grid_cell="true"] {{
            font-size: 16px; font-weight: bold; border: 1px solid {p["border_grid_cell"]};
            background-color: {p["bg_grid_cell"]}; border-radius: 3px;
        }}
        QLabel[is_grid_cell_empty="true"] {{
            background: transparent;
            border: none;
        }}
        #LightboxPopup {{
            background-color: {p["bg_box"]};
            border-radius: 12px;
            border: 1px solid {p["border_box"]};
        }}
        #PopupTitle {{
            font-size: 24px;
            font-weight: bold;
            border: none;
        }}
        #PopupCloseBtn {{
            background-color: {p["bg_popup_btn"]};
            border-radius: 5px;
            font-weight: bold;
            padding: 4px;
        }}
        QComboBox, QSpinBox, QPushButton {{
            background-color: {p["bg_input"]};
            border: 1px solid {p["border_box"]};
            border-radius: 4px;
            padding: 4px;
        }}
        QCheckBox {{
            background-color: {p["bg_box"]};
            border: 1px solid {p["border_box"]};
            border-radius: 4px;
            padding: 4px;
        }}
        QComboBox:hover, QSpinBox:hover, QPushButton:hover, QCheckBox:hover {{
            background-color: {p["bg_input_hover"]};
        }}
        QPushButton:pressed {{
            padding-top: 5px;
            padding-left: 5px;
            padding-bottom: 3px;
            padding-right: 3px;
        }}
        QPushButton:disabled,
        QComboBox:disabled,
        QSpinBox:disabled,
        QCheckBox:disabled {{
            background-color: {p["bg_input_disabled"]};
            color: {p["text_input_disabled"]};
        }}
        QComboBox[error="true"] {{
            background-color: {p["bg_error"]};
        }}
        QPushButton#ToggleBtn:checked {{
            background-color: {p["bg_toggle_checked"]};
            border: 1px solid {p["border_toggle_checked"]};
            font-weight: bold;
        }}
        QPushButton#ToggleBtn:checked:hover {{
            background-color: {p["bg_toggle_checked_hover"]};
        }}
        QScrollArea, #FlowContainer {{
            background-color: transparent;
            border: none;
        }}
        #ToastNotification {{
            background-color: {p["bg_toast"]};
            border-radius: 8px;
            border: 1px solid {p["border_toast"]};
        }}
        #ToastNotification QLabel {{
            color: {p["text_toast"]};
            font-weight: bold;
            border: none;
            background: transparent;
        }}
        #ToastNotification QPushButton {{
            background-color: {p["bg_toast_btn"]};
            color: {p["text_toast"]};
            border: 1px solid {p["border_toast_btn"]};
            border-radius: 4px;
            padding: 4px 12px;
            font-weight: bold;
        }}
        #ToastNotification QPushButton:hover {{
            background-color: {p["bg_toast_btn_hover"]};
        }}
        QLabel#BoxTitle {{
            font-weight: bold;
            font-size: 12px;
            border: none;
            background: transparent;
        }}
        QComboBox QAbstractItemView {{
            background-color: {p["bg_input"]};
            color: {p["text_main"]};
            selection-background-color: {p["bg_box_hover"]};
            border: 1px solid {p["border_box"]};
        }}
        QLineEdit, QListWidget, QTextEdit {{
            background-color: {p["bg_input"]};
            color: {p["text_main"]};
            border: 1px solid {p["border_box"]};
            border-radius: 4px;
            padding: 4px;
        }}
        QLineEdit:hover, QListWidget:hover {{
            background-color: {p["bg_input_hover"]};
        }}
        #HeaderCard, #FooterCard {{
            background-color: {p["bg_box"]};
            border: 1px solid {p["border_box"]};
            border-radius: 8px;
        }}
        #PeriodRaceCard, #CharaGroupCard {{
            background-color: {p["bg_box"]};
            border: 1px solid {p["border_box"]};
            border-radius: 6px;
        }}
        #PeriodTitle, #CharaGroupTitle {{
            color: {p["text_main"]};
            font-weight: bold;
            font-size: 13px;
        }}
        #ProgressBadge {{
            background-color: {p["bg_box_hover"]};
            color: {p["text_main"]};
            border: 1px solid {p["border_box"]};
            padding: 4px 8px;
            border-radius: 4px;
            font-weight: bold;
            font-size: 11px;
        }}
        QTabWidget::pane {{
            border: 1px solid {p["border_box"]};
            border-radius: 6px;
            background-color: {p["bg_box"]};
        }}
        QTabBar::tab {{
            background-color: {p["bg_input"]};
            color: {p["text_main"]};
            border: 1px solid {p["border_box"]};
            border-bottom: none;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            padding: 7px 22px;
            margin-right: 4px;
            font-weight: bold;
        }}
        QTabBar::tab:selected {{
            background-color: {p["bg_box"]};
            border-bottom: 2px solid #0097a7;
        }}
        QTabBar::tab:hover {{
            background-color: {p["bg_input_hover"]};
        }}
    """
