-- VeriCite 表结构
-- 目标数据库：SQLite（单机部署）
-- 全部时间字段为 TEXT，格式 'YYYY-MM-DD HH:MM:SS'，由服务端生成，前端不造时间戳。
-- 字符偏移字段（citations.char_start / char_end）统一为 **UTF-16 code unit**，
-- 与前端 JS 字符串下标对齐；若换 Postgres 需要显式转换，别直接当字节或码点用。

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- 一、账号与权限（方案说明 六·用户与权限模块）
-- ---------------------------------------------------------------------------

CREATE TABLE users (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  username      TEXT    NOT NULL UNIQUE,
  display_name  TEXT    NOT NULL,
  -- 带盐慢哈希：只存哈希与盐，任何情况下不落明文
  password_hash TEXT    NOT NULL,
  password_salt TEXT    NOT NULL,
  is_active     INTEGER NOT NULL DEFAULT 1,
  created_at    TEXT    NOT NULL
);

CREATE TABLE roles (
  code TEXT PRIMARY KEY,   -- author / reviewer / editor / admin
  name TEXT NOT NULL
);

-- 多对多：同一账号可同时具备核查与终审权限，适应小规模编辑部兼岗
CREATE TABLE user_roles (
  user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role_code TEXT    NOT NULL REFERENCES roles(code),
  PRIMARY KEY (user_id, role_code)
);

-- ---------------------------------------------------------------------------
-- 二、稿件与版本（六·稿件接入模块）
-- ---------------------------------------------------------------------------

CREATE TABLE manuscripts (
  id                 TEXT    PRIMARY KEY,          -- 稿件号，如 A-0142
  title              TEXT    NOT NULL,
  authors_json       TEXT    NOT NULL DEFAULT '[]',
  owner_id           INTEGER NOT NULL REFERENCES users(id),
  -- uploaded 待核验 / verifying 核验中 / reviewing 复核中 / reviewed 待签发 / issued 已签发
  status             TEXT    NOT NULL DEFAULT 'uploaded',
  -- manuscript 投稿稿件 / qa 读者提问生成的答案（两者共用同一套核验链路）
  kind               TEXT    NOT NULL DEFAULT 'manuscript',
  rule_version       TEXT    NOT NULL,
  current_version_no INTEGER NOT NULL DEFAULT 1,
  created_at         TEXT    NOT NULL,
  updated_at         TEXT    NOT NULL
);

CREATE INDEX idx_ms_owner  ON manuscripts(owner_id);
CREATE INDEX idx_ms_status ON manuscripts(status);
CREATE INDEX idx_ms_kind   ON manuscripts(kind);

-- 同一稿件允许多次提交，旧版本保留；报告标注核验所依据的版本
CREATE TABLE manuscript_versions (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  manuscript_id TEXT   NOT NULL REFERENCES manuscripts(id) ON DELETE CASCADE,
  version_no   INTEGER NOT NULL,
  file_name    TEXT,
  file_sha256  TEXT,                              -- 重复提交同一文件可识别
  entry_count  INTEGER NOT NULL DEFAULT 0,
  uploaded_at  TEXT    NOT NULL,
  uploaded_by  INTEGER REFERENCES users(id),
  UNIQUE (manuscript_id, version_no)
);

-- 正文段落。前端"点条目跳正文"依赖这里 + citations
CREATE TABLE manuscript_paragraphs (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  version_id INTEGER NOT NULL REFERENCES manuscript_versions(id) ON DELETE CASCADE,
  seq        INTEGER NOT NULL,
  heading    TEXT,
  text       TEXT    NOT NULL,
  UNIQUE (version_id, seq)
);

-- 参考文献条目。挂在版本下：换版本条目可能变
CREATE TABLE entries (
  id                    INTEGER PRIMARY KEY AUTOINCREMENT,
  version_id            INTEGER NOT NULL REFERENCES manuscript_versions(id) ON DELETE CASCADE,
  no                    INTEGER NOT NULL,          -- 正文中的引用序号
  raw_text              TEXT    NOT NULL,          -- 著录原文
  title                 TEXT,
  authors               TEXT,
  year                  TEXT,
  venue                 TEXT,
  doi                   TEXT,
  arxiv_id              TEXT,
  -- 文献摘要：复核工作台要"论断 / 条目 / 摘要"同屏对照，摘要必须落在条目上
  abstract              TEXT,
  -- ok / failed。failed 不静默丢弃，进待补录清单
  parse_status          TEXT    NOT NULL DEFAULT 'ok',
  parse_error           TEXT,
  -- 逐字段置信状态（JSON），缺项与歧义项要能单独呈现
  field_confidence_json TEXT,
  created_at            TEXT    NOT NULL,
  UNIQUE (version_id, no)
);

CREATE INDEX idx_entries_version ON entries(version_id);
CREATE INDEX idx_entries_title   ON entries(title);

-- 正文引用位置：条目与正文的对应关系，是双向定位与"归属错位"判断的物理依据
-- 偏移相对整段文本，零宽（char_start == char_end）表示"此处插入角标"。
-- 同一条目可以在正文多处被引，所以唯一键必须带上位置，不能只用 entry_no。
CREATE TABLE citations (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  version_id    INTEGER NOT NULL,
  entry_no      INTEGER NOT NULL,
  paragraph_seq INTEGER NOT NULL,
  char_start    INTEGER NOT NULL,                  -- UTF-16 code unit
  char_end      INTEGER NOT NULL,
  sentence      TEXT,                              -- 引用所在句，复核时同屏展示
  UNIQUE (version_id, entry_no, paragraph_seq, char_start),
  FOREIGN KEY (version_id) REFERENCES manuscript_versions(id) ON DELETE CASCADE,
  FOREIGN KEY (version_id, entry_no) REFERENCES entries(version_id, no) ON DELETE CASCADE
);

CREATE INDEX idx_citations_entry ON citations(version_id, entry_no);

-- ---------------------------------------------------------------------------
-- 二·补、问答会话（读者/研究者线）
-- 一次提问 = 一份 kind='qa' 的稿件 + 一个 version，核验链路完全复用
-- ---------------------------------------------------------------------------

CREATE TABLE qa_sessions (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id       INTEGER NOT NULL REFERENCES users(id),
  -- 原始问题全文；manuscripts.title 存截断版，用于列表展示
  question      TEXT    NOT NULL,
  -- 检索配置：与第 4.4 节消融维度对齐，事后能复现这一问用的是哪套参数
  granularity   TEXT    NOT NULL DEFAULT 'doc',   -- doc 摘要级 / chunk 全文级
  top_k         INTEGER NOT NULL DEFAULT 10,
  rerank        INTEGER NOT NULL DEFAULT 0,       -- 0 关 / 1 开
  index_tag     TEXT,                             -- 如 bge-m3-title_abstract
  -- 1:1 绑定虚拟稿件；将来做多轮要改成 session→turns 结构
  manuscript_id TEXT    NOT NULL UNIQUE REFERENCES manuscripts(id) ON DELETE CASCADE,
  created_at    TEXT    NOT NULL
);

CREATE INDEX idx_qa_user ON qa_sessions(user_id, created_at);

-- ---------------------------------------------------------------------------
-- 三、核验任务与三层结果（五·算法层、服务层）
-- ---------------------------------------------------------------------------

-- 批量核验以任务形式异步执行，前端轮询进度
CREATE TABLE verification_tasks (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  version_id   INTEGER NOT NULL REFERENCES manuscript_versions(id) ON DELETE CASCADE,
  state        TEXT    NOT NULL DEFAULT 'queued',  -- queued/running/done/failed/canceled
  total        INTEGER NOT NULL DEFAULT 0,
  done         INTEGER NOT NULL DEFAULT 0,
  degraded     INTEGER NOT NULL DEFAULT 0,         -- 降级为无法核验的条数
  rule_version TEXT    NOT NULL,
  started_at   TEXT,
  finished_at  TEXT,
  error        TEXT,
  created_at   TEXT    NOT NULL
);

-- 三层各存一条。verdict 用各层自己的子状态码，不直接存五态：
--   existence: confirmed / exists_variant / not_found / unverified
--   support:   support / partial / unsupported / unknown
--   trace:     aligned / misattributed / unknown
CREATE TABLE verifications (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_id        INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  layer           TEXT    NOT NULL,                -- existence / support / trace
  verdict         TEXT,
  confidence      REAL,                            -- 存在性层为 NULL（程序化判定，无置信度）
  reason          TEXT,
  sources_queried INTEGER,                         -- existence 专用：查了几个数据源
  rule_version    TEXT    NOT NULL,
  task_id         INTEGER REFERENCES verification_tasks(id),
  created_at      TEXT    NOT NULL,
  UNIQUE (entry_id, layer)                         -- 重跑覆盖；历史响应留在 evidence_snapshots
);

-- 证据快照：每条结论都必须能追溯到"查的什么、返回什么、什么时候"
-- 这也是"结论可重放"的物理基础
CREATE TABLE evidence_snapshots (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  verification_id INTEGER NOT NULL REFERENCES verifications(id) ON DELETE CASCADE,
  request_json    TEXT    NOT NULL,                -- 查询参数
  source          TEXT    NOT NULL,                -- arXiv / Crossref / 自建
  status_code     INTEGER,                         -- HTTP 状态；429 说明是限流降级
  response_text   TEXT,                            -- 响应原文（超长截断并标注）
  fetched_at      TEXT    NOT NULL,
  cache_key       TEXT                             -- sha256(归一化请求)，查缓存的键
);

CREATE INDEX idx_snapshot_cache ON evidence_snapshots(cache_key);
CREATE INDEX idx_snapshot_verif ON evidence_snapshots(verification_id);

-- ---------------------------------------------------------------------------
-- 四、人工复核与最终结论（六·复核工作台、八·关键设计）
-- ---------------------------------------------------------------------------

-- 人工复核流水：只追加，不覆盖。原判定单独记，供改判统计与复盘
CREATE TABLE reviews (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_id       INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  reviewer_id    INTEGER NOT NULL REFERENCES users(id),
  state          TEXT    NOT NULL,                 -- 五态
  original_state TEXT,                             -- 改判前的机器初判，无则 NULL
  reason         TEXT    NOT NULL,                 -- 必填，不允许空
  created_at     TEXT    NOT NULL
);

CREATE INDEX idx_reviews_entry ON reviews(entry_id);

-- 结论物化表：报告与列表要按"最终态 + 来源"查，每次都多层 join 太重。
-- machine_state 与 final_state 分列，就是"机器初判与人工结论物理分离"的落点。
-- 可由 verifications + reviews 重建，不是唯一事实来源。
CREATE TABLE conclusions (
  entry_id      INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
  machine_state TEXT,                              -- 机器初判；NULL = 机器给不出结论
  final_state   TEXT,                              -- 生效结论（五态）；NULL = 待人工确认
  origin        TEXT,                              -- machine / human / NULL
  decided_by    INTEGER REFERENCES users(id),
  decided_at    TEXT,
  reason        TEXT,
  changed       INTEGER NOT NULL DEFAULT 0,        -- 人判与机器初判不一致 = 1，计入改判
  rule_version  TEXT
);

CREATE INDEX idx_concl_state ON conclusions(final_state);

-- ---------------------------------------------------------------------------
-- 五、签发（四·用户角色中的终审编辑）
-- ---------------------------------------------------------------------------

-- 流水表：退回后可再提交再签发，每次都是新记录
CREATE TABLE issuances (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  manuscript_id TEXT   NOT NULL REFERENCES manuscripts(id) ON DELETE CASCADE,
  version_id   INTEGER REFERENCES manuscript_versions(id),
  action       TEXT    NOT NULL,                   -- pass 签发通过 / return 退回
  conclusion   TEXT,
  opinion      TEXT,
  signed_by    INTEGER NOT NULL REFERENCES users(id),
  rule_version TEXT    NOT NULL,                   -- 锁定签发时依据的规则版本
  created_at   TEXT    NOT NULL
);

CREATE INDEX idx_issue_ms ON issuances(manuscript_id, created_at);

-- ---------------------------------------------------------------------------
-- 六、规则版本与审计（六·统计与管理模块）
-- ---------------------------------------------------------------------------

-- 阈值配置版本化。已出具报告锁定当时的版本，事后调阈值不会改写历史结论
CREATE TABLE rule_versions (
  version     TEXT    PRIMARY KEY,                 -- v3
  config_json TEXT    NOT NULL,                    -- 各层阈值
  note        TEXT,
  created_by  INTEGER REFERENCES users(id),
  created_at  TEXT    NOT NULL,
  is_active   INTEGER NOT NULL DEFAULT 0
);

-- 只追加，不提供修改入口
CREATE TABLE audit_logs (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id      INTEGER REFERENCES users(id),
  action       TEXT    NOT NULL,                   -- login / upload / decide / refill / issue / rule_update
  target_type  TEXT,                               -- manuscript / entry / rule
  target_id    TEXT,
  payload_json TEXT,
  ip           TEXT,
  created_at   TEXT    NOT NULL
);

CREATE INDEX idx_audit_time ON audit_logs(created_at);
CREATE INDEX idx_audit_user ON audit_logs(user_id, created_at);
