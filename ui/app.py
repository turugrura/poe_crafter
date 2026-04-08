import re
import os
import sys
import threading
import tkinter as tk
import keyboard
import pyautogui
import customtkinter as ctk
import yaml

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

class ModifierGroup(ctk.CTkFrame):
    """A group of modifier rules with its own local AND/OR logic."""
    def __init__(self, parent, suggestions, on_delete=None):
        super().__init__(parent, border_width=1, border_color="#444")
        self.suggestions = suggestions
        self.on_delete = on_delete
        self.rows = []

        self.pack(fill="x", padx=10, pady=5)
        
        # Header: Name + Mode + Delete button
        header = ctk.CTkFrame(self, fg_color="#333", height=30)
        header.pack(fill="x", padx=2, pady=2)
        
        ctk.CTkLabel(header, text="Group", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=10)
        
        self.mode_var = ctk.StringVar(value="Match ALL")
        self.mode_btn = ctk.CTkSegmentedButton(
            header, values=["Match ALL", "Match ANY"], variable=self.mode_var,
            font=ctk.CTkFont(size=10), width=140
        )
        self.mode_btn.pack(side="left", padx=10, pady=2)
        
        if on_delete:
            del_btn = ctk.CTkButton(header, text="Delete Group", width=80, height=20, 
                                    fg_color="#800", hover_color="#a00", font=ctk.CTkFont(size=10),
                                    command=self.delete_me)
            del_btn.pack(side="right", padx=5)

        # Rows container
        self.rows_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.rows_frame.pack(fill="x", padx=5, pady=5)

        # Add initial row
        self.add_row()

        # Add mod row button
        add_btn = ctk.CTkButton(self, text="+ Add Modifier", width=120, height=24,
                                fg_color="transparent", border_width=1, font=ctk.CTkFont(size=11),
                                command=self.add_row)
        add_btn.pack(pady=(0, 5))

    def add_row(self):
        row = ctk.CTkFrame(self.rows_frame, fg_color="transparent")
        row.pack(fill="x", pady=2)

        cb = ctk.CTkComboBox(row, values=self.suggestions, width=150, font=ctk.CTkFont(size=11))
        cb.pack(side="left", padx=2)

        ev = ctk.CTkEntry(row, placeholder_text="Min", width=45, font=ctk.CTkFont(size=11))
        ev.pack(side="left", padx=2)

        db = ctk.CTkButton(row, text="X", width=24, height=24, fg_color="#600", hover_color="#800",
                           command=lambda r=row: self.remove_row(r))
        db.pack(side="right", padx=2)

        self.rows.append((cb, ev, row))

    def remove_row(self, row_obj):
        row_obj.destroy()
        self.rows = [r for r in self.rows if r[2] != row_obj]

    def delete_me(self):
        if self.on_delete:
            self.on_delete(self)
        self.destroy()

    def get_data(self):
        mods = []
        for cb, ev, _ in self.rows:
            text = cb.get().strip()
            val = ev.get().strip()
            if text:
                mods.append({'text': text, 'min_value': val if val else None})
        return {
            'mode': 'any' if self.mode_var.get() == "Match ANY" else 'all',
            'mods': mods
        }

    def update_suggestions(self, new_suggestions):
        self.suggestions = new_suggestions
        for cb, _, _ in self.rows:
            cb.configure(values=new_suggestions)


class PoEAutoCrafterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Path of Exile Auto-Crafter")
        self.geometry("700x750")
        self.resizable(False, False)

        self.automator = CrafterAutomator()

        self.hotkey_start_stop = 'f2'
        self.hotkey_currency = 'f3'
        self.hotkey_item = 'f4'

        self.currency_pos = None
        self.item_pos = None
        self.currency_name = "Unknown Currency"
        self.base_item_name = "Unknown Item"
        self.item_class = "Unknown"

        # Load modifier suggestions from files and templates
        self.template_suggestions = self._load_template_suggestions()
        self.modifier_suggestions = self._load_modifier_suggestions() # Global default

        self._build_ui()
        self._setup_hotkeys()

    # ------------------------------------------------------------------
    # Modifier suggestion loader
    # ------------------------------------------------------------------
    def _load_template_suggestions(self):
        """Loads modifiers from YAML files in item_class_templates directory."""
        templates = {}
        template_dir = resource_path('item_class_templates')
        if not os.path.exists(template_dir):
            return {}
            
        for filename in os.listdir(template_dir):
            if filename.endswith('.yaml') or filename.endswith('.yml'):
                filepath = os.path.join(template_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = yaml.safe_load(f)
                        if data and 'example' in data:
                            # Detect class from first example
                            first_example = data['example'][0]
                            match = re.search(r'Item Class: (.+)', first_example)
                            if match:
                                item_class = match.group(1).strip()
                                mods = set()
                                for example in data['example']:
                                    # Use parser logic to extract mods
                                    extracted = self.automator.parser.extract_modifiers(example)
                                    for m in extracted:
                                        key = self._extract_mod_key(m)
                                        if key: mods.add(key)
                                templates[item_class] = sorted(list(mods))
                except Exception as e:
                    print(f"Error loading template {filename}: {e}")
        return templates

    def _load_modifier_suggestions(self):
        suggestions = set()
        # Add all from templates as a base if no item selected
        for class_mods in self.template_suggestions.values():
            suggestions.update(class_mods)
            
        # Look in the same folder as the exe/script for the legacy example file
        filepath = resource_path('modifiers.example.txt')
        if not os.path.exists(filepath):
            filepath = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'modifiers.example.txt')
        
        if os.path.exists(filepath):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    for line in f:
                        key = self._extract_mod_key(line)
                        if key: suggestions.add(key)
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

        ctk.CTkLabel(mods_frame, text="2. Modifier Groups", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)
        ctk.CTkLabel(mods_frame, text="Bot stops if ANY group matches", font=ctk.CTkFont(size=10), text_color="gray").pack()

        # Scrollable groups list
        self.groups_list = ctk.CTkScrollableFrame(mods_frame, width=320, height=350)
        self.groups_list.pack(padx=10, pady=5, fill="both", expand=True)

        self.groups = []

        add_group_btn = ctk.CTkButton(mods_frame, text="+ Add New Group", command=self.add_group,
                                      fg_color="transparent", border_width=1)
        add_group_btn.pack(pady=(5, 10))

        # Add initial group
        self.add_group()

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
        scour_entry = ctk.CTkEntry(settings_frame, textvariable=self.scour_delay_var, width=50)
        scour_entry.pack(side="left")

        # Speed Row
        speed_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        speed_frame.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(speed_frame, text="Click Delay (ms):").pack(side="left", padx=(0, 5))
        
        self.delay_min_var = ctk.StringVar(value="50")
        ctk.CTkEntry(speed_frame, textvariable=self.delay_min_var, width=45).pack(side="left")
        
        ctk.CTkLabel(speed_frame, text="to").pack(side="left", padx=5)
        
        self.delay_max_var = ctk.StringVar(value="150")
        ctk.CTkEntry(speed_frame, textvariable=self.delay_max_var, width=45).pack(side="left")
        
        ctk.CTkLabel(speed_frame, text="(lower = faster)", font=ctk.CTkFont(size=10), text_color="gray").pack(side="left", padx=10)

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
    # Modifier groups
    # ------------------------------------------------------------------
    def add_group(self):
        new_group = ModifierGroup(self.groups_list, self.modifier_suggestions, on_delete=self.remove_group)
        self.groups.append(new_group)

    def remove_group(self, group_obj):
        if group_obj in self.groups:
            self.groups.remove(group_obj)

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
            
            # Auto-detect mode
            if "Orb of Alchemy" in name:
                self.mode_var.set("Alch + Scour")
                self.show_message(f"Alchemy detected -> Mode: Alch + Scour", "cyan")
            else:
                self.mode_var.set("Normal Spam")
                self.show_message(f"Currency detected -> Mode: Normal Spam", "cyan")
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
        
        # Detect Item Class
        match = re.search(r'Item Class: (.+)', text)
        if match:
            new_class = match.group(1).strip()
            if new_class != self.item_class:
                self.item_class = new_class
                # Update suggestions based on class
                if self.item_class in self.template_suggestions:
                    self.modifier_suggestions = self.template_suggestions[self.item_class]
                    self.show_message(f"Detected Class: {self.item_class} (Found {len(self.modifier_suggestions)} mods)", "cyan")
                else:
                    # Fallback to all suggestions if class unknown or empty
                    self.modifier_suggestions = self._load_modifier_suggestions()
                    self.show_message(f"Detected Class: {self.item_class} (Using global mods)", "yellow")
                
                # Refresh all UI combo boxes
                for group in self.groups:
                    group.update_suggestions(self.modifier_suggestions)

        if name != "Unknown":
            self.base_item_name = name
            self.lbl_item.configure(text=f"Item: {name} ({self.item_pos[0]}, {self.item_pos[1]})")
        else:
            self.lbl_item.configure(text=f"Item Pos: {self.item_pos[0]}, {self.item_pos[1]}")
        
        if not match:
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

        # --- Build rules from Groups ---
        group_data = []
        for g in self.groups:
            data = g.get_data()
            if data['mods']:
                group_data.append(data)

        if not group_data:
            self.show_error("Please define at least one modifier group with rules.")
            return

        # --- Get Settings ---
        try:
            scour_delay = float(self.scour_delay_var.get())
        except ValueError:
            scour_delay = 200.0

        try:
            d_min = float(self.delay_min_var.get()) / 1000.0
            d_max = float(self.delay_max_var.get()) / 1000.0
            # Sanity check
            if d_min > d_max: d_min = d_max
            if d_min < 0: d_min = 0
        except ValueError:
            d_min, d_max = 0.05, 0.15

        callbacks = {
            'started': lambda: self.after(0, self.on_start),
            'stopped': lambda: self.after(0, self.on_stop),
            'error': lambda msg: self.after(0, self.show_error, msg),
            'success': lambda msg: self.after(0, self.show_success, msg),
            'item_read': lambda txt: self.after(0, self.on_item_read, txt),
            'attempt': lambda count: self.after(0, self.on_attempt, count),
        }

        try:
            self.automator.start(
                self.currency_pos, self.item_pos, group_data, callbacks,
                mode=self.mode_var.get(), scour_delay=scour_delay,
                delay_min=d_min, delay_max=d_max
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
