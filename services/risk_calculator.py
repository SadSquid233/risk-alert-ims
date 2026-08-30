from config.settings import THREAT_LEVELS


def infer_severity(legal_score, moral_score):
    """根据法律/道德评分均分自动推断严重程度。

    均分 = (法律评分 + 道德评分) / 2；无评分时按 None 处理（均分 0 → 轻微）。
    区间：均分 < 3 轻微；3~6 中等；6~8 严重；>= 8 极严重。
    返回 severity key（minor/moderate/severe/critical）。
    """
    scores = [s for s in (legal_score, moral_score) if s is not None]
    if not scores:
        avg = 0.0
    else:
        avg = sum(scores) / len(scores)

    if avg < 3.0:
        return 'minor'
    if avg < 6.0:
        return 'moderate'
    if avg < 8.0:
        return 'severe'
    return 'critical'


class RiskCalculator:
    def __init__(self):
        self.thresholds = {
            'unrated': 0,
            'low': 3,
            'medium': 10,
            'high': 25,
            'critical': float('inf')
        }

    # 严重程度 → 威胁等级映射（最高证据保底）
    _SEVERITY_LEVEL_MAP = {
        'minor': 'low',
        'moderate': 'medium',
        'severe': 'high',
        'critical': 'critical'
    }
    _LEVEL_RANK = {'unrated': 0, 'low': 1, 'medium': 2, 'high': 3, 'critical': 4}

    def calculate_entity_threat_level(self, evidences):
        if not evidences:
            return 'unrated'

        total_score = sum(evidence.calculate_comprehensive_score() for evidence in evidences)

        # 总分区间评级
        if total_score <= self.thresholds['low']:
            score_level = 'low'
        elif total_score <= self.thresholds['medium']:
            score_level = 'medium'
        elif total_score <= self.thresholds['high']:
            score_level = 'high'
        else:
            score_level = 'critical'

        # 最高证据保底：评级不低于最严重证据对应的等级，
        # 避免高分证据被多条低严重度证据拉平
        worst_level = max(
            (self._SEVERITY_LEVEL_MAP.get(e.severity, 'low') for e in evidences),
            key=lambda level: self._LEVEL_RANK[level]
        )

        if self._LEVEL_RANK[worst_level] > self._LEVEL_RANK[score_level]:
            return worst_level
        return score_level

    def get_threat_level_label(self, level):
        return THREAT_LEVELS.get(level, '未知')

    def calculate_evidence_score(self, evidence):
        return evidence.calculate_comprehensive_score()
