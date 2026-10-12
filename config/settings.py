import os
import sys

# 产品标识：个人版/集体版使用独立的数据库文件（两产品表结构不同，数据库不可共用）
# 此值写死为产品名，与 git 分支无关，对外发布后无 git 环境依赖
PRODUCT_NAME = 'individual'

# 运行形态：PyCharm 源码运行 或 exe 打包运行
FROZEN = getattr(sys, 'frozen', False)

if FROZEN:
    # exe 打包运行：程序位于 RiskAlertIMS/Main/，数据统一放在同级 RiskAlertIMS/Internal/（升级永不触碰）
    PROGRAM_DIR = os.path.dirname(os.path.abspath(sys.executable))
    DATA_ROOT = os.path.join(os.path.dirname(PROGRAM_DIR), 'Internal')
else:
    # 源码运行（PyCharm 开发）：数据放在项目根目录，保持既有行为
    DATA_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 只读资源目录：源码运行即项目根目录；exe 运行即 PyInstaller 解包目录（Main/_internal）
RESOURCE_DIR = getattr(sys, '_MEIPASS', None) or DATA_ROOT

# 程序图标：窗口图标与 exe 图标同源，打包时随 --add-data 复制到资源目录
ICON_PATH = os.path.join(RESOURCE_DIR, 'assets', 'icon', 'app.ico')

# 多数据库：数据目录与证据存储根目录
DATA_DIR = os.path.join(DATA_ROOT, 'data')
STORAGE_DIR = os.path.join(DATA_ROOT, 'storage')

DATABASE_PATH = os.path.join(DATA_DIR, '{}_{}.db'.format(PRODUCT_NAME, 'default'))

# individual 方向数据库文件命名前缀：data/ 下以此前缀开头的 *.db 视为可切换的 individual 数据库
# （collective_default.db、accounts.db 等非 individual 库不会被列入管理列表）
INDIVIDUAL_DB_PREFIX = 'individual'

# 全局账户库：与风险数据库完全解耦的系统级账号存储
ACCOUNTS_DB_PATH = os.path.join(DATA_DIR, 'accounts.db')

# 多数据库配置持久化（记录上次使用的库）
DATABASE_CONFIG_PATH = os.path.join(DATA_DIR, 'database_config.json')

# 外观主题偏好持久化（跟随系统 / 浅色 / 深色）
THEME_CONFIG_PATH = os.path.join(DATA_DIR, 'theme_config.json')

# 删除数据库时的程序内回收站
RECYCLE_BIN_DIR = os.path.join(DATA_DIR, 'recycle_bin')

# 证据文件暂存区：从证据中摘下来但又不想删除的文件放这里（可随时取回）
STAGING_DIR = os.path.join(DATA_DIR, 'staging')

# 移除证据文件的处理方式（三种都会断开证据与文件的关联）
FILE_REMOVE_SOFT = 'soft'        # 软删除：移入程序内回收站，可恢复
FILE_REMOVE_HARD = 'hard'        # 硬删除：从磁盘彻底删除
FILE_REMOVE_STAGING = 'staging'  # 移入暂存区：移动并记录原证据关联信息，便于后续恢复

FILE_STORAGE_PATH = os.path.join(STORAGE_DIR, 'evidence')

LOG_LEVEL = 'INFO'

MAX_FILE_SIZE = 1024 * 1024 * 1024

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

# 严重程度「自动」选项：用户未选择时，按法律/道德评分均分自动推断
SEVERITY_AUTO = 'auto'
SEVERITY_AUTO_LABEL = '自动'

# 严重程度权重：单条证据综合评分 = (法律+道德)/2 × 对应权重
# 与威胁等级阈值匹配：一条极严重满分证据 → 30 分（极高风险）
SEVERITY_WEIGHTS = {
    'minor': 1.0,
    'moderate': 1.5,
    'severe': 2.0,
    'critical': 3.0
}

ENTITY_TYPES = {
    'individual': '个人',
    'company': '公司',
    'organization': '组织',
    'group': '团体',
    'region': '地域',
    'thing': '事物',
    'other': '其他'
}

# 实体类型释义（按登记形式判定，用于录入界面的帮助说明）
ENTITY_TYPE_HELP = {
    'individual': '个人：自然人。',
    'company': '公司：以企业法人/营业执照形式登记的单位，如国企、私企、外企、个体户、工作室。',
    'organization': '组织：非企业登记形式的正式单位/机构，如政府机关、事业单位、学校、医院、协会、NGO、民办非企业单位。',
    'group': '团体：无独立登记、由人群组成的集合，如乐队、组合、粉丝群、团伙、球队。',
    'region': '地域：地区、地点、场所。',
    'thing': '事物：物品、平台、作品、事件等非人非组织的对象。',
    'other': '其他：以上都不符合时使用；单位类拿不准登记性质时默认归「组织」。'
}

EVIDENCE_STATUS = {
    'pending': '待审核',
    'approved': '正常'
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
