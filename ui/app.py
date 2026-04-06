import re
import os
import sys
import threading
import tkinter as tk
import keyboard
import pyautogui
import customtkinter as ctk

from core.automator import CrafterAutomator

# App theme config
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# Valid currencies per mode
VALID_CURRENCIES = {
    "Normal Spam": ["Chaos Orb", "Orb of Alteration"],
    "Alch + Scour": ["Orb of Alchemy"],
}


class PoEAutoCrafterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Path of Exile Auto-Crafter")
        self.geometry("620x600")
        self.resizable(False, False)

        self.automator = CrafterAutomator()

        self.hotkey_start_stop = 'f2'
        self.hotkey_currency = 'f3'
        self.hotkey_item = 'f4'

        self.currency_pos = None
        self.item_pos = None
        self.currency_name = "Unknown Currency"
        self.base_item_name = "Unknown Item"

        # Load modifier suggestions from file
        self.modifier_suggestions = self._load_modifier_suggestions()

        self._build_ui()
        self._setup_hotkeys()

    # ------------------------------------------------------------------
    # Modifier suggestion loader
    # ------------------------------------------------------------------
    def _load_modifier_suggestions(self):
        suggestions = set()
        # Look in the same folder as the exe/script for the example file
        filepath = resource_path('modifiers.example.txt')
        if not os.path.exists(filepath):
            # Fallback for dev if not in root
            filepath = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'modifiers.example.txt')
            if not os.path.exists(filepath):
                return []
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                for line in f:
                    key = self._extract_mod_key(line)
                    if key:
                        suggestions.add(key)
        except Exception:
            pass
        return sorted(suggestions)

    def _extract_mod_key(self, line):
        """Strip numbers and common filler words to get a clean searchable mod name."""
        line = line.strip()
        if not line:
            return None
        # Strip values: +123, 12%, 12.5, Adds 10 to 20, etc.
        line = re.sub(r'^[+]?\d[\d,]*\.?\d*%? ', '', line)
        line = re.sub(r'^\d+\.?\d*% ', '', line)
        line = re.sub(r'^(Adds) \d+ to \d+ ', '', line)
        line = re.sub(r'^(Regenerate) \d+\.?\d* ', r'\1 ', line)
        line = re.sub(r'^(Gain) \d+ ', r'\1 ', line)

        # Strip common filler words at the start for better search experience
        line = re.sub(r'^(to|increased|reduced|more|less) ', '', line, flags=re.I)
        
        # Capitalize first letter for neatness
        if line:
            line = line[0].upper() + line[1:]
        return line if line else None

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # == HEADER ==
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(20, 10))

        title_lbl = ctk.CTkLabel(header_frame, text="Antigravity Crafter", font=ctk.CTkFont(size=24, weight="bold"))
        title_lbl.pack(side="left")

        self.status_lbl = ctk.CTkLabel(header_frame, text="Status: STOPPED", text_color="red",
                                       font=ctk.CTkFont(size=14, weight="bold"))
        self.status_lbl.pack(side="right", fill="y", pady=5)

        # == CALIBRATION ==
        calib_frame = ctk.CTkFrame(self)
        calib_frame.grid(row=1, column=0, padx=(20, 10), pady=10, sticky="nsew")

        ctk.CTkLabel(calib_frame, text="1. Calibration", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)

        self.lbl_curr = ctk.CTkLabel(calib_frame, text="Currency Pos: Not Set")
        self.lbl_curr.pack(pady=5)
        ctk.CTkLabel(calib_frame, text=f"(Hover currency & press {self.hotkey_currency.upper()})",
                     font=ctk.CTkFont(size=10), text_color="gray").pack()

        self.lbl_item = ctk.CTkLabel(calib_frame, text="Item Pos: Not Set")
        self.lbl_item.pack(pady=5)
        ctk.CTkLabel(calib_frame, text=f"(Hover item & press {self.hotkey_item.upper()})",
                     font=ctk.CTkFont(size=10), text_color="gray").pack()

        # == MODIFIERS ==
        mods_frame = ctk.CTkFrame(self)
        mods_frame.grid(row=1, column=1, padx=(10, 20), pady=10, sticky="nsew")

        ctk.CTkLabel(mods_frame, text="2. Desired Modifiers", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)

        # Match mode toggle row
        match_row = ctk.CTkFrame(mods_frame, fg_color="transparent")
        match_row.pack(fill="x", padx=10, pady=(0, 5))

        ctk.CTkLabel(match_row, text="Mode:", font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 6))

        self.match_mode_var = ctk.StringVar(value="Match ALL")
        match_toggle = ctk.CTkSegmentedButton(
            match_row,
            values=["Match ALL", "Match ANY"],
            variable=self.match_mode_var,
            font=ctk.CTkFont(size=12),
            width=180,
        )
        match_toggle.pack(side="left")

        # Scrollable modifiers list
        self.mods_list = ctk.CTkScrollableFrame(mods_frame, width=220, height=140)
        self.mods_list.pack(padx=10, pady=5, fill="both", expand=True)

        self.mod_widgets = []

        add_btn = ctk.CTkButton(mods_frame, text="+ Add Modifier Rule", command=self.add_mod_row,
                                fg_color="transparent", border_width=1)
        add_btn.pack(pady=(5, 10))

        # Add a default row
        self.add_mod_row()

        # == CONTROLS ==
        ctrl_frame = ctk.CTkFrame(self, fg_color="transparent")
        ctrl_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=20, pady=20)

        # Settings Row
        settings_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        settings_frame.pack(fill="x", pady=(0, 10))

        self.mode_var = ctk.StringVar(value="Normal Spam")
        mode_menu = ctk.CTkOptionMenu(settings_frame, values=["Normal Spam", "Alch + Scour"],
                                      variable=self.mode_var, width=150, font=ctk.CTkFont(size=14))
        mode_menu.pack(side="left", padx=(0, 10))

        scour_lbl = ctk.CTkLabel(settings_frame, text="Scour Delay (ms):")
        scour_lbl.pack(side="left", padx=5)

        self.scour_delay_var = ctk.StringVar(value="200")
        scour_entry = ctk.CTkEntry(settings_frame, textvariable=self.scour_delay_var, width=60)
        scour_entry.pack(side="left")

        # Info Row
        info_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        info_frame.pack(fill="x", pady=(0, 10))

        self.attempts_lbl = ctk.CTkLabel(info_frame, text="Attempts: 0", font=ctk.CTkFont(size=14, weight="bold"))
        self.attempts_lbl.pack(side="left", padx=(0, 20))

        self.active_item_lbl = ctk.CTkLabel(info_frame, text="Current Item: Waiting for bot...",
                                            text_color="gray", font=ctk.CTkFont(size=14, slant="italic"))
        self.active_item_lbl.pack(side="left")

        self.btn_toggle = ctk.CTkButton(ctrl_frame,
                                        text=f"START CRAFTING ({self.hotkey_start_stop.upper()})",
                                        height=50, font=ctk.CTkFont(size=16, weight="bold"),
                                        command=self.toggle_crafting)
        self.btn_toggle.pack(fill="x")

        self.msg_lbl = ctk.CTkLabel(ctrl_frame, text="", text_color="green")
        self.msg_lbl.pack(pady=(10, 0))

    # ------------------------------------------------------------------
    # Modifier rows
    # ------------------------------------------------------------------
    def add_mod_row(self):
        row_frame = ctk.CTkFrame(self.mods_list, fg_color="transparent")
        row_frame.pack(fill="x", pady=2)

        cb = ctk.CTkComboBox(row_frame, values=self.modifier_suggestions, width=155)
        cb.pack(side="left", padx=2)

        entry_val = ctk.CTkEntry(row_frame, placeholder_text="Min", width=45)
        entry_val.pack(side="left", padx=2)

        btn_del = ctk.CTkButton(row_frame, text="X", width=25, fg_color="red", hover_color="darkred",
                                command=lambda f=row_frame: self.remove_mod_row(f))
        btn_del.pack(side="right", padx=2)

        self.mod_widgets.append((cb, entry_val, row_frame))

    def remove_mod_row(self, frame):
        frame.destroy()
        self.mod_widgets = [w for w in self.mod_widgets if w[2] != frame]

    # ------------------------------------------------------------------
    # Hotkeys
    # ------------------------------------------------------------------
    def _setup_hotkeys(self):
        keyboard.on_release_key(self.hotkey_start_stop, lambda _: self.toggle_crafting())
        keyboard.on_release_key(self.hotkey_currency, lambda _: self.set_currency_pos())
        keyboard.on_release_key(self.hotkey_item, lambda _: self.set_item_pos())

    # ------------------------------------------------------------------
    # Clipboard helpers
    # ------------------------------------------------------------------
    def parse_poe_name(self, text):
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        rarity_idx = -1
        for i, line in enumerate(lines):
            if line.startswith("Rarity:"):
                rarity_idx = i
                break

        if rarity_idx != -1 and rarity_idx + 1 < len(lines):
            rarity = lines[rarity_idx].split(":")[1].strip()
            if rarity in ["Rare", "Unique"] and rarity_idx + 2 < len(lines):
                return lines[rarity_idx + 2]  # Base Type
            else:
                return lines[rarity_idx + 1]  # Normal/Magic/Currency
        return "Unknown"

    def set_currency_pos(self):
        pos = pyautogui.position()
        self.currency_pos = (pos.x, pos.y)

        import pyperclip
        pyperclip.copy('')
        keyboard.send('ctrl+c')
        self.after(150, self._finalize_currency_pos)

    def _finalize_currency_pos(self):
        import pyperclip
        text = pyperclip.paste()
        name = self.parse_poe_name(text)
        if name != "Unknown":
            self.currency_name = name
            self.lbl_curr.configure(text=f"Currency: {name} ({self.currency_pos[0]}, {self.currency_pos[1]})")
        else:
            self.lbl_curr.configure(text=f"Currency Pos: {self.currency_pos[0]}, {self.currency_pos[1]}")
        self.show_message("Currency position set!", "green")

    def set_item_pos(self):
        pos = pyautogui.position()
        self.item_pos = (pos.x, pos.y)

        import pyperclip
        pyperclip.copy('')
        keyboard.send('ctrl+c')
        self.after(150, self._finalize_item_pos)

    def _finalize_item_pos(self):
        import pyperclip
        text = pyperclip.paste()
        name = self.parse_poe_name(text)
        if name != "Unknown":
            self.base_item_name = name
            self.lbl_item.configure(text=f"Item: {name} ({self.item_pos[0]}, {self.item_pos[1]})")
        else:
            self.lbl_item.configure(text=f"Item Pos: {self.item_pos[0]}, {self.item_pos[1]}")
        self.show_message("Item position set!", "green")

    # ------------------------------------------------------------------
    # Crafting toggle + validation
    # ------------------------------------------------------------------
    def toggle_crafting(self):
        self.after(0, self._toggle_crafting_ui)

    def _validate_currency(self):
        """Returns None if valid, or an error string if invalid."""
        mode = self.mode_var.get()
        allowed = VALID_CURRENCIES.get(mode, [])
        if self.currency_name not in allowed:
            allowed_str = " or ".join(f'"{c}"' for c in allowed)
            return (
                f'"{self.currency_name}" is not valid for {mode} mode.\n'
                f'Please use {allowed_str}.'
            )
        return None

    def _toggle_crafting_ui(self):
        if self.automator.is_running:
            self.automator.stop()
            return

        # --- Currency validation ---
        err = self._validate_currency()
        if err:
            self.show_error(err)
            return

        # --- Build rules from UI ---
        rules = []
        for combo, entry_val, _ in self.mod_widgets:
            t = combo.get().strip()
            v = entry_val.get().strip()
            if t:
                rules.append({'text': t, 'min_value': v if v else None})

        # --- Match mode ---
        match_mode = 'any' if self.match_mode_var.get() == "Match ANY" else 'all'

        callbacks = {
            'started': lambda: self.after(0, self.on_start),
            'stopped': lambda: self.after(0, self.on_stop),
            'error': lambda msg: self.after(0, self.show_error, msg),
            'success': lambda msg: self.after(0, self.show_success, msg),
            'item_read': lambda txt: self.after(0, self.on_item_read, txt),
            'attempt': lambda count: self.after(0, self.on_attempt, count),
        }

        try:
            try:
                delay = float(self.scour_delay_var.get())
            except ValueError:
                delay = 200.0
            self.automator.start(
                self.currency_pos, self.item_pos, rules, callbacks,
                self.mode_var.get(), delay, match_mode
            )
        except Exception as e:
            self.show_error(str(e))

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------
    def on_start(self):
        self.status_lbl.configure(text="Status: RUNNING", text_color="green")
        self.btn_toggle.configure(text=f"STOP CRAFTING ({self.hotkey_start_stop.upper()})",
                                  fg_color="red", hover_color="darkred")
        self.msg_lbl.configure(text="")
        self.attempts_lbl.configure(text="Attempts: 0")
        self.active_item_lbl.configure(text=f"Using: {self.currency_name} on {self.base_item_name}",
                                       text_color="white")

    def on_item_read(self, text):
        name = self.parse_poe_name(text)
        if name != "Unknown":
            self.active_item_lbl.configure(text=f"Evaluating: {name}", text_color="white")

    def on_attempt(self, count):
        self.attempts_lbl.configure(text=f"Attempts: {count}")

    def on_stop(self):
        self.status_lbl.configure(text="Status: STOPPED", text_color="red")
        self.btn_toggle.configure(text=f"START CRAFTING ({self.hotkey_start_stop.upper()})",
                                  fg_color=["#3B8ED0", "#1F6AA5"])

    def show_message(self, msg, color="white"):
        self.msg_lbl.configure(text=msg, text_color=color)

    def show_error(self, msg):
        self.show_message(f"Error: {msg}", "orange")

    def show_success(self, msg):
        self.show_message(msg, "green")
