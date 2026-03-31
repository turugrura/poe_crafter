import re
from typing import List, Dict, Union

class ItemParser:
    def __init__(self):
        pass

    def parse_item_text(self, item_text: str, rules: List[Dict[str, Union[str, int]]], match_mode: str = 'all') -> bool:
        """
        Parses the item text from clipboard and checks modifier rules.
        
        rules format:
        [
            {'text': 'to maximum Life', 'min_value': 70},
            {'text': 'to Fire Resistance', 'min_value': None}
        ]
        
        match_mode:
            'all' - ALL rules must match (AND logic, default)
            'any' - AT LEAST ONE rule must match (OR logic, "one of")
        """
        if not item_text or "Rarity:" not in item_text:
            return False

        lines = [line.strip() for line in item_text.split('\n') if line.strip()]

        active_rules = [r for r in rules if r.get('text', '').strip()]
        if not active_rules:
            return False

        def check_rule(rule):
            target_text = rule.get('text', '').lower()
            min_value = rule.get('min_value')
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
                                if abs(extract_val) >= int(min_value):
                                    return True
                            except ValueError:
                                pass
            return False

        if match_mode == 'any':
            return any(check_rule(r) for r in active_rules)
        else:
            return all(check_rule(r) for r in active_rules)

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
    
    # Should pass
    rules1 = [
        {'text': 'to maximum life', 'min_value': 70},
        {'text': 'fire resistance', 'min_value': 40}
    ]
    assert parser.parse_item_text(sample_text, rules1) == True
    
    # Should fail (Life < 80)
    rules2 = [
        {'text': 'to maximum life', 'min_value': 80}
    ]
    assert parser.parse_item_text(sample_text, rules2) == False
    
    # Should fail (missing mod)
    rules3 = [
        {'text': 'cold resistance', 'min_value': None}
    ]
    assert parser.parse_item_text(sample_text, rules3) == False

if __name__ == "__main__":
    test_parser()
    print("Parser tests passed!")
