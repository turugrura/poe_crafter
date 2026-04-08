import threading
import time
import random
import keyboard
import pyautogui
import pyperclip
from .parser import ItemParser

class CrafterAutomator:
    def __init__(self):
        self.is_running = False
        self.thread = None
        self.parser = ItemParser()
        
        # Coordinates
        self.currency_pos = None
        self.item_pos = None
        
        # Rules and Mode
        self.rules = []
        self.mode = "Normal Spam"
        self.match_mode = 'all'
        
        # Callbacks to update UI
        self.on_started = None
        self.on_stopped = None
        self.on_error = None
        self.on_success = None
        self.on_item_read = None
        self.on_attempt = None
        self.attempts = 0
        self.scour_delay = 200.0
        self.delay_min = 0.05
        self.delay_max = 0.10

    def start(self, currency_pos, item_pos, rules, callbacks=None, mode="Normal Spam", scour_delay=200.0, 
              match_mode='all', delay_min=0.05, delay_max=0.10):
        if self.is_running:
            return
            
        if not currency_pos or not item_pos:
            if callbacks and 'error' in callbacks:
                callbacks['error']("Currency and Item positions must be set first!")
            return
            
        if not rules:
            if callbacks and 'error' in callbacks:
                callbacks['error']("Please define at least one modifier rule.")
            return

        self.currency_pos = currency_pos
        self.item_pos = item_pos
        self.rules = rules  # Now expected to be a list of group dicts
        self.mode = mode
        self.scour_delay = scour_delay
        self.match_mode = match_mode  # Legacy, but kept for compatibility
        self.delay_min = delay_min
        self.delay_max = delay_max
        self.attempts = 0
        
        if callbacks:
            self.on_started = callbacks.get('started')
            self.on_stopped = callbacks.get('stopped')
            self.on_error = callbacks.get('error')
            self.on_success = callbacks.get('success')
            self.on_item_read = callbacks.get('item_read')
            self.on_attempt = callbacks.get('attempt')

        self.is_running = True
        
        if self.on_started:
            self.on_started()
            
        # Clear log file at start
        try:
            with open("raw_items.txt", "w", encoding="utf-8") as f:
                f.write("--- NEW CRAFTING SESSION ---\n\n")
        except Exception:
            pass

        self.thread = threading.Thread(target=self._crafting_loop)
        self.thread.daemon = True
        self.thread.start()

    def stop(self):
        self.is_running = False
        if self.on_stopped:
            self.on_stopped()

    def toggle(self, currency_pos=None, item_pos=None, rules=None, callbacks=None, mode="Normal Spam", scour_delay=200.0):
        if self.is_running:
            self.stop()
        else:
            self.start(currency_pos, item_pos, rules, callbacks, mode, scour_delay)

    def _crafting_loop(self):
        try:
            if self.mode == "Alch + Scour":
                self._crafting_loop_alch_scour()
            else:
                self._crafting_loop_normal()
        except Exception as e:
            self.stop()
            if self.on_error:
                self.on_error(f"Error in automation loop: {str(e)}")
        finally:
            # Crucial: Release keys preventing them from getting stuck
            keyboard.release('shift')
            keyboard.release('alt')

    def _crafting_loop_normal(self):
        def r_sleep():
            time.sleep(random.uniform(self.delay_min, self.delay_max))

        while self.is_running:
            # 1. Right click currency
            pyautogui.moveTo(self.currency_pos[0], self.currency_pos[1])
            r_sleep()
            pyautogui.click(button='right')
            r_sleep()
            
            # 2. Move to item and Left click
            pyautogui.moveTo(self.item_pos[0], self.item_pos[1])
            r_sleep()
            pyautogui.click(button='left')
            
            # Wait for game to server tick and update UI
            r_sleep()
            
            # 3. Copy item data (Ctrl+C)
            # Ensure the hover displays the item
            pyautogui.move(1, 1) # Slight jiggle
            pyautogui.move(-1, -1)
            r_sleep()
            
            # Clear clipboard first to avoid reading stale data
            pyperclip.copy('')
            
            keyboard.send('ctrl+c')
            r_sleep()  # allow clipboard to populate
            
            # 4. Read clipboard
            item_text = pyperclip.paste()
            
            self.attempts += 1
            if self.on_attempt:
                self.on_attempt(self.attempts)

            # Save refined modifiers & dispatch event
            if item_text and item_text.strip():
                mods = self.parser.extract_modifiers(item_text)
                if mods:
                    with open("raw_items.txt", "a", encoding="utf-8") as f:
                        f.write("\n".join(mods) + "\n\n---ITEM_DELIMITER---\n\n")
                
                if self.on_item_read:
                    self.on_item_read(item_text)
            
            # 5. Check if it matches rules
            is_match = self.parser.parse_item_text(item_text, self.rules)
            
            if is_match:
                self.stop()
                if self.on_success:
                    self.on_success("Success! Found desired modifiers.")
                break
                
            # Small delay to prevent crazy fast loops that might lock up UI or game
            r_sleep()

    def _crafting_loop_alch_scour(self):
        def r_sleep():
            time.sleep(random.uniform(self.delay_min, self.delay_max))

        while self.is_running:
            # 1. Hover on item
            pyautogui.moveTo(self.item_pos[0], self.item_pos[1])
            pyautogui.move(1, 1) # Slight jiggle
            pyautogui.move(-1, -1)
            r_sleep()

            # Ctrl+C to copy item info to clipboard
            pyperclip.copy('')
            keyboard.send('ctrl+c')
            r_sleep()

            item_text = pyperclip.paste()

            self.attempts += 1
            if self.on_attempt:
                self.on_attempt(self.attempts)

            # Save refined modifiers & dispatch event
            if item_text and item_text.strip():
                mods = self.parser.extract_modifiers(item_text)
                if mods:
                    with open("raw_items.txt", "a", encoding="utf-8") as f:
                        f.write("\n".join(mods) + "\n\n---ITEM_DELIMITER---\n\n")
                if self.on_item_read:
                    self.on_item_read(item_text)

            # Check if it matches rules
            is_match = self.parser.parse_item_text(item_text, self.rules)
            
            if is_match:
                self.stop()
                if self.on_success:
                    self.on_success("Success! Found desired modifiers.")
                break
            else:
                # 2. If not match, right click on alchemy
                pyautogui.moveTo(self.currency_pos[0], self.currency_pos[1])
                r_sleep()
                pyautogui.click(button='right')
                r_sleep()
                
                # Move back to item
                pyautogui.moveTo(self.item_pos[0], self.item_pos[1])
                r_sleep()
                
                # Hold shift and hold ALT to change it to scouring
                keyboard.press('shift')
                keyboard.press('alt')
                time.sleep(self.scour_delay / 1000.0) # Wait for game to register scouring mode
                
                # Then LEFT click to apply scour on item
                pyautogui.click(button='left')
                r_sleep()
                
                # 3. Release ALT to back to alchemy
                keyboard.release('alt')
                r_sleep()
                
                # Then LEFT click on item to apply alchemy
                pyautogui.click(button='left')
                r_sleep()
                
                # Release shift so the next iteration starts fresh
                keyboard.release('shift')
                r_sleep()
