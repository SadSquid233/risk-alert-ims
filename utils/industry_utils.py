from config.settings import INDUSTRIES, INDUSTRY_ALIASES


def normalize_industry(input_text):
    if not input_text:
        return None
    
    input_text = input_text.strip()
    
    if input_text in INDUSTRIES:
        return input_text
    
    if input_text in INDUSTRY_ALIASES:
        return INDUSTRY_ALIASES[input_text]
    
    for alias, code in INDUSTRY_ALIASES.items():
        if alias in input_text or input_text in alias:
            return code
    
    for code, name in INDUSTRIES.items():
        if name == input_text or input_text in name or name in input_text:
            return code
    
    return 'other'


def get_industry_name(code):
    return INDUSTRIES.get(code, '其他')


def is_valid_industry(code):
    return code in INDUSTRIES


def get_all_industries():
    return INDUSTRIES


def get_industry_options():
    return [(code, name) for code, name in INDUSTRIES.items()]


def suggest_industry(input_text):
    if not input_text:
        return []
    
    input_text = input_text.strip().lower()
    suggestions = []
    
    for code, name in INDUSTRIES.items():
        if input_text in name.lower() or input_text in code.lower():
            suggestions.append({'code': code, 'name': name})
    
    for alias, code in INDUSTRY_ALIASES.items():
        if input_text in alias.lower():
            suggestions.append({'code': code, 'name': INDUSTRIES[code]})
    
    return list({s['code']: s for s in suggestions}.values())


def truncate_text(text, max_length=50):
    if not text:
        return ''
    if len(text) <= max_length:
        return text
    return text[:max_length] + '...'