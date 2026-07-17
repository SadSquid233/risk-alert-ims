import os
import shutil
import zipfile
from datetime import datetime
from services.entity_service import EntityService
from services.evidence_service import EvidenceService
from services.risk_calculator import RiskCalculator
from repositories.file_storage_repo import FileStorageRepository
from config.settings import THREAT_LEVELS, SEVERITY_LEVELS, ENTITY_TYPES, EVIDENCE_STATUS


def _format_table_row(label, value):
    label_str = str(label)
    value_str = str(value)
    max_label_width = 10
    label_padded = label_str.ljust(max_label_width)
    if len(value_str) > 45:
        value_str = value_str[:45] + '...'
    return f'{label_padded}│ {value_str}'


class ReportService:
    def __init__(self):
        self.entity_service = EntityService()
        self.evidence_service = EvidenceService()
        self.risk_calculator = RiskCalculator()

    def generate_entity_report(self, entity_id):
        entity = self.entity_service.get_entity(entity_id)
        if not entity:
            return None, '对象不存在'

        evidences = self.evidence_service.get_evidences_by_entity(entity_id)
        report = self._build_entity_report(entity, evidences)

        return report, '报告生成成功'

    def _build_entity_report(self, entity, evidences):
        total_score = sum(e.calculate_comprehensive_score() for e in evidences)

        severity_stats = {key: 0 for key in SEVERITY_LEVELS}
        severity_weight_sum = {key: 0 for key in SEVERITY_LEVELS}
        for e in evidences:
            severity_stats[e.severity] += 1
            severity_weight_sum[e.severity] += e.calculate_comprehensive_score()

        legal_scores = [e.legal_score for e in evidences if e.legal_score is not None]
        moral_scores = [e.moral_score for e in evidences if e.moral_score is not None]

        report_data = {
            'title': '风险警示信息分析报告',
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'entity': {
                'nickname': entity.nickname,
                'real_name': entity.real_name or '未提供',
                'entity_type': ENTITY_TYPES.get(entity.entity_type, entity.entity_type),
                'scope': entity.scope,
                'scope_detail': entity.scope_detail or '无',
                'threat_level': THREAT_LEVELS.get(entity.threat_level, entity.threat_level),
                'created_at': entity.created_at,
                'updated_at': entity.updated_at,
                'description': entity.description or '无'
            },
            'statistics': {
                'total_evidences': len(evidences),
                'total_score': round(total_score, 2),
                'avg_legal_score': round(sum(legal_scores)/len(legal_scores), 2) if legal_scores else '无',
                'avg_moral_score': round(sum(moral_scores)/len(moral_scores), 2) if moral_scores else '无',
                'severity_distribution': {
                    SEVERITY_LEVELS.get(k, k): {'count': v, 'score': round(severity_weight_sum[k], 2)}
                    for k, v in severity_stats.items()
                },
                'status_distribution': {
                    EVIDENCE_STATUS.get(k, k): sum(1 for e in evidences if e.status == k)
                    for k in EVIDENCE_STATUS
                }
            },
            'evidences': [],
            'timeline': []
        }

        for evidence in evidences:
            report_data['evidences'].append({
                'id': evidence.id,
                'severity': SEVERITY_LEVELS.get(evidence.severity, evidence.severity),
                'legal_score': evidence.legal_score if evidence.legal_score is not None else 'null',
                'moral_score': evidence.moral_score if evidence.moral_score is not None else 'null',
                'reviewer_scores': evidence.reviewer_scores,
                'source': evidence.source,
                'tags': evidence.tags,
                'related_entity_id': evidence.related_entity_id,
                'file_metadata': evidence.file_metadata,
                'description': evidence.description or '未提供',
                'status': EVIDENCE_STATUS.get(evidence.status, evidence.status),
                'baseline': evidence.baseline,
                'collected_at': evidence.collected_at,
                'comprehensive_score': round(evidence.calculate_comprehensive_score(), 2)
            })

        sorted_evidences = sorted(evidences, key=lambda e: e.collected_at)
        for i, evidence in enumerate(sorted_evidences, 1):
            report_data['timeline'].append({
                'index': i,
                'date': evidence.collected_at[:10],
                'action': f'录入证据 #{i}',
                'severity': SEVERITY_LEVELS.get(evidence.severity, evidence.severity)
            })

        return report_data

    def export_report_to_text(self, report_data, output_path=None):
        lines = []
        lines.append('=' * 70)
        lines.append('                    ' + report_data["title"])
        lines.append('=' * 70)
        lines.append('')

        entity = report_data['entity']
        lines.append('【对象基本信息】')
        lines.append('-' * 70)
        lines.append(f'昵称        : {entity["nickname"]}')
        lines.append(f'真名        : {entity["real_name"]}')
        lines.append(f'对象类型    : {entity["entity_type"]}')
        lines.append(f'涉及范围    : {entity["scope"]}')
        lines.append(f'领域细分    : {entity["scope_detail"]}')
        lines.append(f'警示级别    : {entity["threat_level"]}')
        lines.append(f'创建时间    : {entity["created_at"][:19].replace("T", " ")}')
        lines.append(f'更新时间    : {entity["updated_at"][:19].replace("T", " ")}')
        lines.append('')

        stats = report_data['statistics']
        lines.append('【证据统计分析】')
        lines.append(f'- 证据总数：{stats["total_evidences"]}条')
        lines.append(f'- 综合得分：{stats["total_score"]}分')
        lines.append(f'- 平均法律评分：{stats["avg_legal_score"]}')
        lines.append(f'- 平均道德评分：{stats["avg_moral_score"]}')
        lines.append('')

        lines.append('【严重程度分布】')
        for severity, data in stats['severity_distribution'].items():
            if data['count'] > 0:
                lines.append(f'- {severity}：{data["count"]}条（累计得分：{data["score"]}）')
        lines.append('')

        lines.append('【证据状态分布】')
        for status, count in stats['status_distribution'].items():
            if count > 0:
                lines.append(f'- {status}：{count}条')
        lines.append('')

        lines.append('【证据详细清单】')
        lines.append('-' * 70)
        for i, evidence in enumerate(report_data['evidences'], 1):
            lines.append(f'证据 #{i}')
            lines.append(f'  - 严重程度：{evidence["severity"]}')
            lines.append(f'  - 法律评分：{evidence["legal_score"]}')
            lines.append(f'  - 道德评分：{evidence["moral_score"]}')
            lines.append(f'  - 评审人评分：{evidence["reviewer_scores"]}')
            lines.append(f'  - 综合得分：{evidence["comprehensive_score"]}')
            lines.append(f'  - 来源：{evidence["source"]}')
            lines.append(f'  - 标签：{", ".join(evidence["tags"]) if evidence["tags"] else "无"}')
            lines.append(f'  - 状态：{evidence["status"]}')
            lines.append(f'  - 基准：{evidence["baseline"]}')
            lines.append(f'  - 收录时间：{evidence["collected_at"][:19].replace("T", " ")}')
            lines.append(f'  - 描述：{evidence["description"]}')
            if evidence['file_metadata']:
                lines.append(f'  - 文件：{evidence["file_metadata"].get("original_filename", "无")}')
            lines.append('')

        lines.append('【时间线】')
        for item in report_data['timeline']:
            lines.append(f'  - {item["date"]}：{item["action"]}（{item["severity"]}）')
        lines.append('')

        lines.append('=' * 70)
        lines.append('                    报告生成时间：' + report_data["generated_at"])
        lines.append('=' * 70)

        text_content = '\n'.join(lines)

        if output_path:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text_content)

        return text_content

    def export_evidence_to_text(self, evidence_id, output_path=None):
        evidence = self.evidence_service.get_evidence(evidence_id)
        if not evidence:
            return None, '证据不存在'

        lines = []
        lines.append('=' * 70)
        lines.append('                    证据详情报告')
        lines.append('=' * 70)
        lines.append('')
        lines.append(f'证据ID      : {evidence.id}')
        lines.append(f'关联对象ID  : {evidence.entity_id}')
        lines.append(f'严重程度    : {SEVERITY_LEVELS.get(evidence.severity, evidence.severity)}')
        lines.append(f'法律评分    : {evidence.legal_score if evidence.legal_score is not None else "null"}')
        lines.append(f'道德评分    : {evidence.moral_score if evidence.moral_score is not None else "null"}')
        lines.append(f'评审人评分  : {evidence.reviewer_scores}')
        lines.append(f'综合得分    : {round(evidence.calculate_comprehensive_score(), 2)}')
        lines.append(f'来源        : {evidence.source}')
        lines.append(f'标签        : {", ".join(evidence.tags) if evidence.tags else "无"}')
        lines.append(f'关联对象    : {evidence.related_entity_id or "无"}')
        lines.append(f'状态        : {EVIDENCE_STATUS.get(evidence.status, evidence.status)}')
        lines.append(f'基准体系    : {evidence.baseline}')
        lines.append(f'收录时间    : {evidence.collected_at[:19].replace("T", " ")}')
        lines.append('')
        lines.append('【证据描述】')
        lines.append('-' * 70)
        lines.append(evidence.description or '未提供')
        lines.append('')

        if evidence.file_metadata:
            lines.append('【文件信息】')
            lines.append('-' * 70)
            lines.append(f'原始文件名  : {evidence.file_metadata.get("original_filename")}')
            lines.append(f'文件大小    : {evidence.file_metadata.get("size")} bytes')
            lines.append(f'文件哈希    : {evidence.file_metadata.get("hash")}')
            lines.append('')

        lines.append('=' * 70)
        lines.append('                    报告生成时间：' + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        lines.append('=' * 70)

        text_content = '\n'.join(lines)

        if output_path:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text_content)

        return text_content, '报告导出成功'

    def export_entity_report_to_zip(self, entity_id, zip_path):
        entity = self.entity_service.get_entity(entity_id)
        if not entity:
            return None, '对象不存在'

        evidences = self.evidence_service.get_evidences_by_entity(entity_id)
        report_data = self._build_entity_report(entity, evidences)

        temp_dir = os.path.join(os.path.dirname(zip_path), f'temp_report_{entity_id[:8]}')
        try:
            os.makedirs(temp_dir, exist_ok=True)

            report_filename = f'风险报告_{entity.nickname}.txt'
            report_path = os.path.join(temp_dir, report_filename)
            self.export_report_to_text(report_data, report_path)

            evidence_files_dir = os.path.join(temp_dir, '证据文件')
            os.makedirs(evidence_files_dir, exist_ok=True)

            file_storage = FileStorageRepository()
            for evidence in evidences:
                if evidence.file_path:
                    original_name = evidence.file_metadata.get('original_filename', evidence.file_path) if evidence.file_metadata else evidence.file_path
                    source_path = file_storage.get_file(entity_id, evidence.file_path)
                    if source_path:
                        dest_path = os.path.join(evidence_files_dir, original_name)
                        shutil.copy2(source_path, dest_path)

            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                zipf.write(report_path, arcname=report_filename)
                if os.path.exists(evidence_files_dir):
                    for root, dirs, files in os.walk(evidence_files_dir):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arcname = os.path.relpath(file_path, temp_dir)
                            zipf.write(file_path, arcname=arcname)

            return zip_path, '报告已导出为压缩包'

        finally:
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
