from config.settings import THREAT_LEVELS


class RiskCalculator:
    def __init__(self):
        self.thresholds = {
            'unrated': 0,
            'low': 3,
            'medium': 10,
            'high': 25,
            'critical': float('inf')
        }

    def calculate_entity_threat_level(self, evidences):
        if not evidences:
            return 'unrated'
        
        total_score = sum(evidence.calculate_comprehensive_score() for evidence in evidences)
        
        if total_score <= self.thresholds['low']:
            return 'low'
        elif total_score <= self.thresholds['medium']:
            return 'medium'
        elif total_score <= self.thresholds['high']:
            return 'high'
        else:
            return 'critical'

    def get_threat_level_label(self, level):
        return THREAT_LEVELS.get(level, '未知')

    def calculate_evidence_score(self, evidence):
        return evidence.calculate_comprehensive_score()