import os
import subprocess

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _detect_branch():
    """检测当前 git 分支，用于隔离不同分支的数据库文件（两分支表结构不同，数据库需独立）"""
    try:
        branch = subprocess.check_output(
            ['git', 'rev-parse', '--abbrev-ref', 'HEAD'],
            cwd=BASE_DIR, stderr=subprocess.DEVNULL
        ).decode().strip()
        return branch or 'default'
    except Exception:
        return 'default'


DATABASE_PATH = os.path.join(BASE_DIR, 'data', 'risk_alert_{}.db'.format(_detect_branch()))

FILE_STORAGE_PATH = os.path.join(BASE_DIR, 'storage', 'evidence')

DEFAULT_BASELINE = 'china'

LOG_LEVEL = 'INFO'

MAX_FILE_SIZE = 10 * 1024 * 1024

SUPPORTED_FILE_TYPES = [
    'image/jpeg', 'image/png', 'image/gif', 'image/bmp',
    'application/pdf', 'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'text/plain', 'text/html',
    'audio/mpeg', 'audio/wav',
    'video/mp4', 'video/avi', 'video/mov'
]

USER_ROLES = {
    'admin': '管理员',
    'editor': '编辑员',
    'viewer': '查看员'
}

THREAT_LEVELS = {
    'unrated': '未评级',
    'low': '低风险',
    'medium': '中风险',
    'high': '高风险',
    'critical': '极高风险'
}

SEVERITY_LEVELS = {
    'minor': '轻微',
    'moderate': '中等',
    'severe': '严重',
    'critical': '极严重'
}

ENTITY_TYPES = {
    'individual': '个人',
    'organization': '组织',
    'group': '团体',
    'region': '地域',
    'thing': '事物'
}

EVIDENCE_STATUS = {
    'pending': '待审核',
    'approved': '正常',
    'archived': '已归档'
}

INDUSTRIES = {
    'film': '影视业',
    'music': '音乐',
    'entertainment': '文娱',
    'sports': '体育',
    'tech': '科技',
    'finance': '金融',
    'education': '教育',
    'healthcare': '医疗健康',
    'tourism': '旅游业',
    'retail': '零售业',
    'real_estate': '房地产',
    'food': '餐饮',
    'automobile': '汽车',
    'energy': '能源',
    'media': '媒体',
    'government': '政府机构',
    'law': '法律',
    'art': '艺术文化',
    'agriculture': '农业',
    'manufacturing': '制造业',
    'other': '其他'
}

INDUSTRY_ALIASES = {
    '影视': 'film',
    '电影': 'film',
    '电影业': 'film',
    '影视业': 'film',
    '演艺圈': 'film',
    '娱乐圈': 'film',
    '音乐': 'music',
    '娱乐': 'entertainment',
    '文娱': 'entertainment',
    '演艺': 'music',
    '体育': 'sports',
    '科技': 'tech',
    '互联网': 'tech',
    'IT': 'tech',
    '金融': 'finance',
    '银行': 'finance',
    '投资': 'finance',
    '教育': 'education',
    '学校': 'education',
    '培训': 'education',
    '医疗': 'healthcare',
    '医院': 'healthcare',
    '旅游': 'tourism',
    '旅行': 'tourism',
    '零售': 'retail',
    '电商': 'retail',
    '房地产': 'real_estate',
    '房产': 'real_estate',
    '餐饮': 'food',
    '食品': 'food',
    '汽车': 'automobile',
    '能源': 'energy',
    '电力': 'energy',
    '媒体': 'media',
    '新闻': 'media',
    '政府': 'government',
    '法律': 'law',
    '律师': 'law',
    '艺术': 'art',
    '文化': 'art',
    '农业': 'agriculture',
    '制造': 'manufacturing',
    '工业': 'manufacturing'
}