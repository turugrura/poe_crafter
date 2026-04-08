import re
from typing import List, Dict, Union

class ItemParser:
    def __init__(self):
        pass

    def parse_item_text(self, item_text: str, groups: List[Dict]) -> bool:
        """
        groups format:
        [
            {
                'mode': 'all',  # or 'any'
                'mods': [
                    {'text': 'to maximum Life', 'min_value': 70},
                    ...
                ]
            },
            ...
        ]
        
        Returns True if AT LEAST ONE group matches its internal requirements.
        """
        if not item_text or "Rarity:" not in item_text:
            return False

        lines = [line.strip() for line in item_text.split('\n') if line.strip()]

        def check_rule(rule):
            target_text = rule.get('text', '').lower()
            min_value = rule.get('min_value')
            if not target_text:
                return False
                
            for line in lines:
                line_lower = line.lower()
                if target_text in line_lower:
                    if min_value is None or min_value == '':
                        return True
                    else:
                        numbers = re.findall(r'[+-]?\d+', line_lower)
                        if numbers:
                            try:
                                extract_val = int(numbers[0])
                                # Compare absolute value for negative ranges (e.g., -5% reduced)
                                if abs(extract_val) >= int(min_value):
                                    return True
                            except ValueError:
                                pass
            return False

        def check_group(group):
            mode = group.get('mode', 'all')
            mods = group.get('mods', [])
            if not mods:
                return False
            
            if mode == 'any':
                return any(check_rule(r) for r in mods)
            else:
                return all(check_rule(r) for r in mods)

        # Main logic: stop if ANY group matches
        return any(check_group(g) for g in groups if g.get('mods'))

    def extract_modifiers(self, item_text: str) -> List[str]:
        """
        Extracts only the modifier lines (Implicit/Explicit/Enchant) from raw POE item text.
        Skips headers (Rarity, Class), requirements, and level info.
        """
        if not item_text:
            return []
            
        lines = [line.strip() for line in item_text.split('\n') if line.strip()]
        modifiers = []
        
        skip_words = [
            "Item Class:", "Rarity:", "Requirements:", "Level:", "Item Level:", 
            "--------", "Quality:", "Sockets:", "Corrupted", "Mirrored", "Split", "Note:"
        ]
        
        # Heuristic: Modifiers are usually in blocks between --------
        # and they don't look like headers. 
        # For simplicity, we just filter out known non-modifier lines.
        for line in lines:
            if any(line.startswith(word) for word in skip_words):
                continue
            
            # Skip the first few lines (Item name and base type)
            # We can detect these because they usually don't have numbers
            # but some bases do. A better check:
            # Skip if it's the 3rd or 4th line and lacks numbers/+/%
            # But simpler: just check if it contains common modifier keywords
            mod_keywords = ["+", "-", "%", "increased", "reduced", "added", "maximum", "to", "regenerate", "gain"]
            if any(key in line.lower() for key in mod_keywords) or re.search(r'\d', line):
                # Also double check it's not a Requirement line (already handled by skip_words but just in case)
                if not any(sw in line for sw in ["Level", "Strength", "Dexterity", "Intelligence"]):
                    modifiers.append(line)
        
        return modifiers

def test_parser():
    sample_text = """
    Rarity: Rare
    Fate Grasp
    Amethyst Ring
    --------
    Requirements:
    Level: 65
    --------
    Item Level: 84
    --------
    +23% to Chaos Resistance (implicit)
    --------
    +75 to maximum Life
    +14% to all Elemental Resistances
    +43% to Fire Resistance
    """
    
    parser = ItemParser()
    
    # Should pass (Group 1 matches ALL)
    groups1 = [
        {
            'mode': 'all',
            'mods': [
                {'text': 'to maximum life', 'min_value': 70},
                {'text': 'fire resistance', 'min_value': 40}
            ]
        }
    ]
    assert parser.parse_item_text(sample_text, groups1) == True
    
    # Should pass (Group 2 matches ANY)
    groups2 = [
        {
            'mode': 'any',
            'mods': [
                {'text': 'lightning resistance', 'min_value': 50}, # False
                {'text': 'fire resistance', 'min_value': 40}     # True
            ]
        }
    ]
    assert parser.parse_item_text(sample_text, groups2) == True
    
    # Should fail (Life < 80)
    groups3 = [
        {
            'mode': 'all',
            'mods': [{'text': 'to maximum life', 'min_value': 80}]
        }
    ]
    assert parser.parse_item_text(sample_text, groups3) == False
    
    # Complex case: (A & B) or (C)
    # Group 1: Life > 80 AND Fire > 40 (Fail)
    # Group 2: Chaos > 20 (Pass)
    groups_complex = [
        {
            'mode': 'all',
            'mods': [
                {'text': 'life', 'min_value': 80},
                {'text': 'fire resistance', 'min_value': 40}
            ]
        },
        {
            'mode': 'any',
            'mods': [{'text': 'chaos resistance', 'min_value': 20}]
        }
    ]
    assert parser.parse_item_text(sample_text, groups_complex) == True
    print("All parser tests passed!")

if __name__ == "__main__":
    test_parser()
    
if __name__ == "__main__":
    test_parser()
