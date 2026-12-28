"""工程库：SQLite 保存工程索引，支持分类、检索、标签、备注、导入日期。

SQL 纪律：所有 execute 的 SQL 文本一律**字面量**（模块常量或语句内字面量），
数据值一律参数绑定；可选过滤写成"空参数时恒真"的中性子句，检索词表与
FTS 候选集经 JSON 数组参数由 json_each 展开——动态拼 SQL 的写法在本层不存在。
"""

from __future__ import annotations

import functools
import json
import os
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from .. import DEFAULT_CATEGORIES, FALLBACK_CATEGORY, diagnostics
from .model import CompInfo, FootageInfo, ProjectInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    path          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL DEFAULT '',
    ext           TEXT NOT NULL DEFAULT '',
    container     TEXT NOT NULL DEFAULT '',
    size          INTEGER NOT NULL DEFAULT 0,
    mtime         REAL NOT NULL DEFAULT 0,
    ctime         REAL NOT NULL DEFAULT 0,
    ae_version    TEXT NOT NULL DEFAULT '',
    created       TEXT NOT NULL DEFAULT '',
    modified      TEXT NOT NULL DEFAULT '',
    item_count    INTEGER NOT NULL DEFAULT 0,
    folder_count  INTEGER NOT NULL DEFAULT 0,
    solid_count   INTEGER NOT NULL DEFAULT 0,
    layer_count   INTEGER NOT NULL DEFAULT 0,
    missing_count INTEGER NOT NULL DEFAULT 0,
    effects       TEXT NOT NULL DEFAULT '[]',
    tags          TEXT NOT NULL DEFAULT '[]',
    note          TEXT NOT NULL DEFAULT '',
    warnings      TEXT NOT NULL DEFAULT '[]',
    scanned_at    REAL NOT NULL DEFAULT 0,
    source        TEXT NOT NULL DEFAULT 'scan',
    category      TEXT NOT NULL DEFAULT '工程文件',
    added_at      REAL NOT NULL DEFAULT 0,
    rating        INTEGER NOT NULL DEFAULT 0,
    liked         INTEGER NOT NULL DEFAULT 0,
    search_extra  TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS categories (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    color      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS comps (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name       TEXT NOT NULL DEFAULT '',
    layer_count INTEGER NOT NULL DEFAULT 0,
    width      INTEGER,
    height     INTEGER,
    duration   REAL,
    frame_rate REAL,
    effects    TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS footages (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name          TEXT NOT NULL DEFAULT '',
    source_path   TEXT NOT NULL DEFAULT '',
    resolved_path TEXT NOT NULL DEFAULT '',
    exists_flag   INTEGER NOT NULL DEFAULT 0,
    size          INTEGER NOT NULL DEFAULT 0,
    frames        INTEGER NOT NULL DEFAULT 0,
    kind          TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_comps_project ON comps(project_id);
CREATE INDEX IF NOT EXISTS idx_footages_project ON footages(project_id);

-- 合成里的图层（做「怎么剪的」分析用：入点 / 出点 / 时长 / 素材 / 效果）
CREATE TABLE IF NOT EXISTS layers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    comp_id     INTEGER NOT NULL REFERENCES comps(id) ON DELETE CASCADE,
    idx         INTEGER NOT NULL DEFAULT 0,
    name        TEXT NOT NULL DEFAULT '',
    in_point    REAL NOT NULL DEFAULT 0,
    out_point   REAL NOT NULL DEFAULT 0,
    start_time  REAL NOT NULL DEFAULT 0,
    stretch     REAL NOT NULL DEFAULT 1,
    source      TEXT NOT NULL DEFAULT '',
    parent      TEXT NOT NULL DEFAULT '',
    adjustment  INTEGER NOT NULL DEFAULT 0,
    enabled     INTEGER NOT NULL DEFAULT 1,
    three_d     INTEGER NOT NULL DEFAULT 0,
    font        TEXT NOT NULL DEFAULT '',
    effects     TEXT NOT NULL DEFAULT '[]',
    anim        TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_layers_comp ON layers(comp_id);

CREATE TABLE IF NOT EXISTS groups (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    note         TEXT NOT NULL DEFAULT '',
    project_path TEXT NOT NULL DEFAULT '',
    added_at     REAL NOT NULL DEFAULT 0,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    -- 归档：0=正常（在「最近」「全部」里），1=已归档（只在「归档」组里）
    archived     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS assets (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    bucket   TEXT NOT NULL DEFAULT '视频',
    name     TEXT NOT NULL DEFAULT '',
    path     TEXT NOT NULL DEFAULT '',
    size     INTEGER NOT NULL DEFAULT 0,
    mtime    REAL NOT NULL DEFAULT 0,
    added_at REAL NOT NULL DEFAULT 0,
    note     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_assets_group ON assets(group_id);

-- 合集：虚拟分类，跨工程收集，不动磁盘位置
CREATE TABLE IF NOT EXISTS collections (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    note       TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    added_at   REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS collection_items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    added_at      REAL NOT NULL DEFAULT 0,
    UNIQUE (collection_id, project_id)
);
CREATE INDEX IF NOT EXISTS idx_collection_items ON collection_items(collection_id);
"""

# 全文检索：FTS5（trigram 支持中文子串）。老 SQLite 建不起来时自动回落到 LIKE，
# 所以单独放一份，建不上也不影响主库。
SCHEMA_FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS project_search USING fts5(
    name, path, tags, note, extra, tokenize='trigram'
);
CREATE TRIGGER IF NOT EXISTS project_search_ai AFTER INSERT ON projects BEGIN
    INSERT INTO project_search(rowid, name, path, tags, note, extra)
    VALUES (new.id, new.name, new.path, new.tags, new.note,
            COALESCE(new.search_extra, '') || ' ' || COALESCE(new.effects, '') ||
            ' ' || COALESCE(new.ae_version, ''));
END;
CREATE TRIGGER IF NOT EXISTS project_search_ad AFTER DELETE ON projects BEGIN
    DELETE FROM project_search WHERE rowid = old.id;
END;
CREATE TRIGGER IF NOT EXISTS project_search_au AFTER UPDATE ON projects BEGIN
    DELETE FROM project_search WHERE rowid = old.id;
    INSERT INTO project_search(rowid, name, path, tags, note, extra)
    VALUES (new.id, new.name, new.path, new.tags, new.note,
            COALESCE(new.search_extra, '') || ' ' || COALESCE(new.effects, '') ||
            ' ' || COALESCE(new.ae_version, ''));
END;
"""

# 文件树的分组（左：工程名，右：按类型分组）
BUCKETS = ["视频", "音频", "图片", "工程文件", "插件", "导出视频"]

# 树上的三大组：素材（视频/照片/音频）· 插件 · 结果（工程文件/成片）
BUCKET_GROUPS = {
    "视频": "素材",
    "音频": "素材",
    "图片": "素材",
    "插件": "插件",
    "工程文件": "结果",
    "导出视频": "结果",
}
GROUP_ORDER = ["素材", "插件", "结果"]
# 显示名：内部还是用 图片 / 导出视频 当键（老数据不用迁移），界面上叫 照片 / 成片
BUCKET_LABELS = {
    "视频": "视频",
    "音频": "音频",
    "图片": "照片",
    "插件": "插件",
    "工程文件": "工程文件",
    "导出视频": "成片",
}

BUCKET_BY_KIND = {"视频": "视频", "音频": "音频", "图片": "图片", "序列": "视频", "其他": "工程文件"}

# 老库需要补的列（ADR-0003：数据库只加不改）。ALTER 语句在 _migrate_columns
# 里逐条写成字面量；这个表是"迁移后必须存在的列"的验收清单（测试用它复核）。
PROJECT_COLUMNS = (
    ("category", "TEXT NOT NULL DEFAULT '工程文件'"),
    ("added_at", "REAL NOT NULL DEFAULT 0"),
    ("rating", "INTEGER NOT NULL DEFAULT 0"),      # 0-5 星
    ("liked", "INTEGER NOT NULL DEFAULT 0"),       # 0/1 喜欢
    ("search_extra", "TEXT NOT NULL DEFAULT ''"),  # 喂给全文索引的补充文本
)
FOOTAGE_COLUMNS = (("frames", "INTEGER NOT NULL DEFAULT 0"),)
GROUP_COLUMNS = (("archived", "INTEGER NOT NULL DEFAULT 0"),)

# 老库一次性回填的 schema 版本（bug 台账 #5）：以前每次启动都全表回填一遍，
# 现在记在 settings.schema_version 里，只在版本前进时跑一次，启动与库大小解耦。
SCHEMA_VERSION = 1
SCHEMA_VERSION_KEY = "schema_version"

# 检索主查询（全字面量）。所有可选过滤都写成"空参数时恒真"的中性子句：
#   :terms      检索词 JSON 数组（每个词至少命中一列；空数组 = 不过滤）
#   :fts_ids    FTS 候选 id 的 JSON 数组（纯优化，空数组 = 不缩小候选）
#   其余        标签 / 分类 / 只看缺失 / 最少合成数，空值时恒真
# 模糊通配符在 SQL 文本里用 '%' || t.value || '%' 连接，用户输入不进 SQL 文本。
SEARCH_SQL = """
SELECT p.*,
 (SELECT COUNT(*) FROM comps c WHERE c.project_id = p.id) AS comp_count,
 (SELECT COUNT(*) FROM footages f WHERE f.project_id = p.id) AS footage_count
FROM projects p
WHERE NOT EXISTS (
        SELECT 1 FROM json_each(:terms) AS t
        WHERE NOT (
            p.name LIKE ('%' || t.value || '%')
         OR p.path LIKE ('%' || t.value || '%')
         OR p.tags LIKE ('%' || t.value || '%')
         OR p.note LIKE ('%' || t.value || '%')
         OR p.ae_version LIKE ('%' || t.value || '%')
         OR p.effects LIKE ('%' || t.value || '%')
         OR EXISTS (SELECT 1 FROM comps c WHERE c.project_id = p.id
                    AND c.name LIKE ('%' || t.value || '%'))
         OR EXISTS (SELECT 1 FROM footages f WHERE f.project_id = p.id
                    AND (f.name LIKE ('%' || t.value || '%')
                         OR f.source_path LIKE ('%' || t.value || '%')))
        )
      )
  AND (:tag = '' OR p.tags LIKE ('%"' || :tag || '"%'))
  AND (:category = '' OR p.category = :category)
  AND (:only_missing = 0 OR p.missing_count > 0)
  AND (:min_comps = 0 OR (SELECT COUNT(*) FROM comps c WHERE c.project_id = p.id) >= :min_comps)
  AND (:fts_has = 0 OR p.id IN (SELECT CAST(value AS INTEGER) FROM json_each(:fts_ids)))
"""

# FTS 可用的词：≥3 字符（trigram 下限）、纯字母数字/汉字（不带点号等 FTS5
# 查询语法字符，"背景.mp4" 这类词自动走 LIKE 兜底，结果不受影响）
_FTS_KEYWORDS = {"AND", "OR", "NOT", "NEAR"}


def path_in_folder(path: str, folder: str) -> bool:
    """path 是不是在 folder 这个目录里（含子目录）——"检索指定文件夹"用它。"""
    if not path or not folder:
        return False
    try:
        base = os.path.normcase(os.path.abspath(str(folder))).rstrip("\\/")
        target = os.path.normcase(os.path.abspath(str(path)))
    except (OSError, ValueError):
        return False
    if not base:
        return False
    return target == base or target.startswith(base + os.sep)


def program_dir() -> Path:
    """程序所在目录（打包后是 exe 的目录，源码运行是项目根目录）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def portable_marker_path() -> Path:
    """便携模式标记文件：「程序目录\\便携模式.txt」在，就是便携模式。"""
    return program_dir() / "便携模式.txt"


def portable_mode_enabled() -> bool:
    try:
        return portable_marker_path().is_file()
    except OSError:
        return False


def set_portable_mode(on: bool) -> str:
    """开 / 关便携模式，返回标记文件路径；不可写时抛 OSError。"""
    marker = portable_marker_path()
    if on:
        marker.write_text(
            "这是 Project Organization（ みく） 的便携模式标记：\r\n"
            "有这个文件时，设置 / 工程库 / 头像 / 日志 / 备份都放在「程序目录\\data」。\r\n"
            "想让设置跟着程序走（比如拷到 U 盘），把整个文件夹一起拷走即可。\r\n",
            encoding="utf-8",
        )
    elif marker.is_file():
        marker.unlink()
    return str(marker)


def default_library_path() -> str:
    """数据放哪：① 环境变量 ② 便携模式（程序目录）③ 程序目录 ④ 用户目录。

    便携模式 = 程序目录里有一个 `便携模式.txt` 标记（设置里可以开关），
    这样 data\（工程库、头像、日志、备份）会跟着程序走，拷 U 盘换机器不用重新配置。
    """
    candidates: list[Path] = []
    env = os.environ.get("AETIDY_HOME")
    if env:
        candidates.append(Path(env) / "library.db")
    exe_dir = program_dir()
    if portable_mode_enabled():
        candidates.append(exe_dir / "data" / "library.db")
    else:
        # 不是便携模式：默认还是放程序目录（老习惯）、不可写再退用户目录
        candidates.append(exe_dir / "data" / "library.db")
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "AETidy" / "library.db")
    candidates.append(Path.home() / ".aetidy" / "library.db")
    for candidate in candidates:
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            probe = candidate.parent / ".write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return str(candidate)
        except OSError:
            continue
    return str(Path(os.environ.get("TEMP", ".")) / "aetidy-library.db")


class Library:
    def __init__(self, db_path: str | None = None) -> None:
        self.path = db_path or default_library_path()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # 每条线程各用一条 sqlite 连接：界面里的扫描 / 打包是后台线程在跑，
        # 共用一条连接会报 "SQLite objects created in a thread can only be used in that same thread"。
        self._owner = threading.current_thread()
        self._local = threading.local()
        # 写操作串行化：扫描 / 打包 / 自动备份可能同时跑，多个后台线程一起写
        # 容易撞上 "database is locked"，所有写方法统一排这一把可重入锁。
        self._write_lock = threading.RLock()
        self._main_conn = self._open_connection()
        self._main_conn.executescript(SCHEMA)
        self._migrate_columns()              # 先把老库缺的列补齐（幂等、便宜）
        self._fts = False
        try:
            self._main_conn.executescript(SCHEMA_FTS)
            self._fts = True
        except sqlite3.OperationalError:
            self._fts = False        # 老 SQLite 没编 FTS5：退回 LIKE 搜索
        self._seed_categories()
        self._main_conn.commit()
        if self._schema_version() < SCHEMA_VERSION:
            self._run_legacy_backfill()      # 老库一次性回填（bug 台账 #5：只跑一次）
            self._set_schema_version(SCHEMA_VERSION)
            self._main_conn.commit()

    # ---------- 迁移 ----------

    def _migrate_columns(self) -> None:
        """老版本数据库补列（只加不改，ADR-0003）。逐条字面量 ALTER，幂等。"""
        existing = {row["name"] for row in self.conn.execute("PRAGMA table_info(projects)")}
        if "category" not in existing:
            self.conn.execute("ALTER TABLE projects ADD COLUMN category TEXT NOT NULL DEFAULT '工程文件'")
        if "added_at" not in existing:
            self.conn.execute("ALTER TABLE projects ADD COLUMN added_at REAL NOT NULL DEFAULT 0")
        if "rating" not in existing:
            self.conn.execute("ALTER TABLE projects ADD COLUMN rating INTEGER NOT NULL DEFAULT 0")
        if "liked" not in existing:
            self.conn.execute("ALTER TABLE projects ADD COLUMN liked INTEGER NOT NULL DEFAULT 0")
        if "search_extra" not in existing:
            self.conn.execute("ALTER TABLE projects ADD COLUMN search_extra TEXT NOT NULL DEFAULT ''")
        group_cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(groups)")}
        if "archived" not in group_cols:
            self.conn.execute("ALTER TABLE groups ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
        footage_cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(footages)")}
        if "frames" not in footage_cols:
            self.conn.execute("ALTER TABLE footages ADD COLUMN frames INTEGER NOT NULL DEFAULT 0")
        # v2.52 之后加的 layers 表：老库补 anim / font 列（关键帧与字体提示用）
        layer_cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(layers)")}
        if layer_cols and "anim" not in layer_cols:
            self.conn.execute("ALTER TABLE layers ADD COLUMN anim TEXT NOT NULL DEFAULT '[]'")
        if layer_cols and "font" not in layer_cols:
            self.conn.execute("ALTER TABLE layers ADD COLUMN font TEXT NOT NULL DEFAULT ''")

    def _schema_version(self) -> int:
        try:
            row = self.conn.execute(
                "SELECT value FROM settings WHERE key = ?", (SCHEMA_VERSION_KEY,)
            ).fetchone()
            return int(row["value"]) if row else 0
        except (sqlite3.Error, ValueError):
            return 0

    def _set_schema_version(self, version: int) -> None:
        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (SCHEMA_VERSION_KEY, str(int(version))),
        )

    def _run_legacy_backfill(self) -> None:
        """老库一次性回填（bug 台账 #5）。

        v4 把这两条全表 UPDATE 和补挂分组放在每次启动都跑；v5 记 schema
        版本，只在版本前进时跑一次——启动时间与库大小解耦。
        """
        self.conn.execute(
            "UPDATE projects SET added_at = CASE WHEN added_at > 0 THEN added_at"
            " WHEN scanned_at > 0 THEN scanned_at ELSE strftime('%s','now') END"
        )
        self.conn.execute(
            "UPDATE projects SET category = ? WHERE category IS NULL OR category = ''",
            (FALLBACK_CATEGORY,),
        )
        # 老版本升级：把工程库里的工程补成左侧"工程"树节点
        if self.conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0] == 0:
            for row in self.conn.execute("SELECT name, path FROM projects").fetchall():
                self.ensure_group(str(row["name"] or ""), str(row["path"] or ""))
        self._backfill_search()

    def _backfill_search(self) -> None:
        """老库补齐全文索引（只挑缺的行补，已在里面的不动）。"""
        if not self._fts:
            return
        try:
            rows = self.conn.execute(
                "SELECT p.id, p.name, p.path, p.tags, p.note, p.effects, p.ae_version,"
                " p.search_extra FROM projects p"
                " WHERE p.id NOT IN (SELECT rowid FROM project_search)"
            ).fetchall()
            for row in rows:
                extra = " ".join(filter(None, [
                    str(row["search_extra"] or ""),
                    str(row["effects"] or ""),
                    str(row["ae_version"] or ""),
                ]))
                self.conn.execute(
                    "INSERT INTO project_search(rowid, name, path, tags, note, extra)"
                    " VALUES (?,?,?,?,?,?)",
                    (row["id"], row["name"], row["path"], row["tags"], row["note"], extra),
                )
            self.conn.commit()
        except sqlite3.Error as exc:
            # bug 台账 #14：补建失败必须留诊断，不能静默——否则用户只会觉得"搜不到"
            diagnostics.note("library.backfill_search", exc)

    def _open_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @property
    def conn(self) -> sqlite3.Connection:
        """当前线程的连接（主线程复用建库那条，别的线程各开一条）。"""
        if threading.current_thread() is self._owner:
            return self._main_conn
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._open_connection()
            self._local.conn = conn
        return conn

    def _seed_categories(self) -> None:
        count = self.conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        if count:
            return
        for index, name in enumerate(DEFAULT_CATEGORIES):
            self.conn.execute(
                "INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (name, index)
            )

    # ---------- 工程（左侧树）/ 文件（树状分类） ----------

    def groups(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT g.*, (SELECT COUNT(*) FROM assets a WHERE a.group_id = g.id) AS asset_count
               FROM groups g ORDER BY g.sort_order, g.name COLLATE NOCASE"""
        ).fetchall()
        return [dict(row) for row in rows]

    def group(self, group_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
        return dict(row) if row else None

    def watch_targets(self) -> list[tuple[str, float, int]]:
        """自动跟随用：[(工程路径, 库里记的修改时间, 库里记的大小), ...]。"""
        rows = self.conn.execute("SELECT path, mtime, size FROM projects").fetchall()
        return [
            (str(row["path"]), float(row["mtime"] or 0), int(row["size"] or 0))
            for row in rows
        ]

    def group_by_name(self, name: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM groups WHERE name = ?", (name,)).fetchone()
        return dict(row) if row else None

    def ensure_group(self, name: str, project_path: str = "") -> int:
        """按工程名（或工程文件路径）找到/新建一个"工程"节点，返回 id。"""
        name = (name or "").strip() or "未命名工程"
        project_path = str(project_path or "")
        if project_path:
            row = self.conn.execute(
                "SELECT id FROM groups WHERE project_path = ?", (project_path,)
            ).fetchone()
            if row:
                return int(row["id"])
        row = self.conn.execute(
            "SELECT id, project_path FROM groups WHERE name = ?", (name,)
        ).fetchone()
        if row is not None:
            if project_path and not row["project_path"]:
                self.conn.execute(
                    "UPDATE groups SET project_path = ? WHERE id = ?", (project_path, row["id"])
                )
                self.conn.commit()
            return int(row["id"])
        return self.create_group(name, project_path=project_path)

    def create_group(self, name: str, *, project_path: str = "", note: str = "") -> int:
        base = (name or "").strip() or "新工程"
        unique = base
        counter = 2
        while self.conn.execute("SELECT 1 FROM groups WHERE name = ?", (unique,)).fetchone():
            unique = f"{base} ({counter})"
            counter += 1
        cursor = self.conn.execute(
            "INSERT INTO groups (name, project_path, note, added_at) VALUES (?, ?, ?, ?)",
            (unique, str(project_path or ""), note, time.time()),
        )
        self.conn.commit()
        return int(cursor.lastrowid or 0)

    def rename_group(self, group_id: int, name: str) -> bool:
        name = (name or "").strip()
        if not name:
            return False
        exists = self.conn.execute(
            "SELECT 1 FROM groups WHERE name = ? AND id <> ?", (name, group_id)
        ).fetchone()
        if exists:
            return False
        self.conn.execute("UPDATE groups SET name = ? WHERE id = ?", (name, group_id))
        self.conn.commit()
        return True

    def set_group_note(self, group_id: int, note: str) -> None:
        self.conn.execute("UPDATE groups SET note = ? WHERE id = ?", (note, group_id))
        self.conn.commit()

    def set_group_added_at(self, group_id: int, timestamp: float) -> None:
        self.conn.execute(
            "UPDATE groups SET added_at = ? WHERE id = ?", (float(timestamp), group_id)
        )
        self.conn.commit()

    def set_group_archived(self, group_id: int, archived: bool = True) -> None:
        """把一个工程标成"已归档"（或取消归档）。

        归档只是**换个地方放**：记录还在、素材还在、检索也照样能搜到，
        只是左栏默认收进「归档」组里，不再占「最近 / 全部」的位置。
        """
        self.conn.execute(
            "UPDATE groups SET archived = ? WHERE id = ?",
            (1 if archived else 0, int(group_id)),
        )
        self.conn.commit()

    def group_archived(self, group_id: int) -> bool:
        row = self.conn.execute(
            "SELECT archived FROM groups WHERE id = ?", (int(group_id),)
        ).fetchone()
        return bool(row["archived"]) if row else False

    def archived_group_ids(self) -> set[int]:
        """所有已归档的工程 id（左栏分组时用）。"""
        rows = self.conn.execute(
            "SELECT id FROM groups WHERE archived = 1"
        ).fetchall()
        return {int(row["id"]) for row in rows}

    def delete_group(self, group_id: int) -> None:
        self.conn.execute("DELETE FROM assets WHERE group_id = ?", (group_id,))
        self.conn.execute("DELETE FROM groups WHERE id = ?", (group_id,))
        self.conn.commit()

    def add_assets(self, group_id: int, bucket: str, paths: Iterable[str]) -> int:
        """把文件导入到某个工程的文件树分组里（重复路径自动跳过）。"""
        bucket = bucket if bucket in BUCKETS else "工程文件"
        added = 0
        for path in paths:
            source = Path(path)
            key = str(source)
            exists = self.conn.execute(
                "SELECT 1 FROM assets WHERE group_id = ? AND bucket = ? AND path = ?",
                (group_id, bucket, key),
            ).fetchone()
            if exists:
                continue
            try:
                stat = source.stat()
                size, mtime = stat.st_size, stat.st_mtime
            except OSError:
                size, mtime = 0, 0.0
            self.conn.execute(
                "INSERT INTO assets (group_id, bucket, name, path, size, mtime, added_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (group_id, bucket, source.name, key, size, mtime, time.time()),
            )
            added += 1
        self.conn.commit()
        return added

    def assets_of(self, group_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM assets WHERE group_id = ? ORDER BY bucket, name COLLATE NOCASE",
            (group_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    # ---------- 评分 / 喜欢 / 合集 ----------

    def set_rating(self, project_id: int, stars: int) -> None:
        """打星（0-5，0 表示清空）。"""
        value = max(0, min(5, int(stars)))
        self.conn.execute("UPDATE projects SET rating = ? WHERE id = ?", (value, int(project_id)))
        self.conn.commit()

    def set_liked(self, project_id: int, liked: bool) -> None:
        """喜欢 / 取消喜欢。"""
        self.conn.execute(
            "UPDATE projects SET liked = ? WHERE id = ?", (1 if liked else 0, int(project_id))
        )
        self.conn.commit()

    def toggle_liked(self, project_id: int) -> bool:
        row = self.conn.execute(
            "SELECT liked FROM projects WHERE id = ?", (int(project_id),)
        ).fetchone()
        now = not (row and int(row["liked"] or 0))
        self.set_liked(int(project_id), now)
        return now

    def collections(self) -> list[dict[str, Any]]:
        """所有合集（带里面有几个工程）。"""
        rows = self.conn.execute(
            """SELECT c.*, (SELECT COUNT(*) FROM collection_items i
                             WHERE i.collection_id = c.id) AS total
                 FROM collections c ORDER BY c.sort_order, c.name COLLATE NOCASE"""
        ).fetchall()
        return [dict(row) for row in rows]

    def create_collection(self, name: str, note: str = "") -> int:
        text = str(name or "").strip()
        if not text:
            raise ValueError("合集名字不能为空")
        existing = self.conn.execute(
            "SELECT id FROM collections WHERE name = ?", (text,)
        ).fetchone()
        if existing:
            return int(existing["id"])
        order = self.conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM collections"
        ).fetchone()[0]
        cursor = self.conn.execute(
            "INSERT INTO collections (name, note, sort_order, added_at) VALUES (?,?,?,?)",
            (text, str(note or ""), int(order), time.time()),
        )
        self.conn.commit()
        return int(cursor.lastrowid or 0)

    def delete_collection(self, collection_id: int) -> None:
        self.conn.execute("DELETE FROM collections WHERE id = ?", (int(collection_id),))
        self.conn.commit()

    def add_to_collection(self, collection_id: int, project_ids: Iterable[int]) -> int:
        added = 0
        for pid in project_ids:
            try:
                self.conn.execute(
                    "INSERT OR IGNORE INTO collection_items (collection_id, project_id, added_at)"
                    " VALUES (?,?,?)",
                    (int(collection_id), int(pid), time.time()),
                )
                added += 1
            except sqlite3.Error:
                continue
        self.conn.commit()
        return added

    def remove_from_collection(self, collection_id: int, project_ids: Iterable[int]) -> int:
        removed = 0
        for pid in project_ids:
            cursor = self.conn.execute(
                "DELETE FROM collection_items WHERE collection_id = ? AND project_id = ?",
                (int(collection_id), int(pid)),
            )
            removed += cursor.rowcount or 0
        self.conn.commit()
        return removed

    def projects_in_collection(self, collection_id: int) -> list[int]:
        rows = self.conn.execute(
            "SELECT project_id FROM collection_items WHERE collection_id = ? ORDER BY added_at",
            (int(collection_id),),
        ).fetchall()
        return [int(row["project_id"]) for row in rows]

    def collections_of(self, project_id: int) -> list[str]:
        rows = self.conn.execute(
            """SELECT c.name FROM collection_items i JOIN collections c ON c.id = i.collection_id
                WHERE i.project_id = ? ORDER BY c.sort_order, c.name""",
            (int(project_id),),
        ).fetchall()
        return [str(row["name"]) for row in rows]

    # ---------- 智能视图 ----------

    def smart_view(self, name: str) -> list[int]:
        """智能视图：最近导入 / 最近修改 / 缺素材 / 收藏 / 高分 / 只看视频。"""
        key = str(name or "").strip()
        if key == "最近导入":
            rows = self.conn.execute(
                "SELECT p.id FROM projects p ORDER BY p.added_at DESC LIMIT 50"
            ).fetchall()
        elif key == "最近修改":
            rows = self.conn.execute(
                "SELECT p.id FROM projects p ORDER BY p.mtime DESC LIMIT 50"
            ).fetchall()
        elif key == "缺素材":
            rows = self.conn.execute(
                "SELECT id FROM projects WHERE missing_count > 0 ORDER BY missing_count DESC"
            ).fetchall()
        elif key == "收藏":
            rows = self.conn.execute(
                "SELECT id FROM projects WHERE liked = 1 ORDER BY mtime DESC"
            ).fetchall()
        elif key == "高分":
            rows = self.conn.execute(
                "SELECT id FROM projects WHERE rating >= 4 ORDER BY rating DESC, mtime DESC"
            ).fetchall()
        elif key == "只看视频":
            rows = self.conn.execute(
                "SELECT id FROM projects WHERE category = '视频' ORDER BY mtime DESC"
            ).fetchall()
        else:
            return []
        return [int(row["id"]) for row in rows]

    def remove_assets(self, asset_ids: Iterable[int]) -> int:
        removed = 0
        for asset_id in asset_ids:
            cursor = self.conn.execute("DELETE FROM assets WHERE id = ?", (int(asset_id),))
            removed += cursor.rowcount or 0
        self.conn.commit()
        return removed

    def layers_of(self, project_id: int) -> dict[str, list[dict[str, Any]]]:
        """{合成名: [图层...]}：做「怎么剪的」分析要用的时间信息。"""
        try:
            rows = self.conn.execute(
                """SELECT c.name AS comp_name, c.duration AS comp_duration, c.frame_rate AS comp_fps,
                          l.idx, l.name, l.in_point, l.out_point, l.start_time, l.stretch,
                          l.source, l.parent, l.adjustment, l.enabled, l.three_d, l.font,
                          l.effects, l.anim
                     FROM layers l JOIN comps c ON c.id = l.comp_id
                    WHERE c.project_id = ?
                    ORDER BY c.id, l.idx""",
                (int(project_id),),
            ).fetchall()
        except sqlite3.Error:
            return {}
        out: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            item = dict(row)
            comp = str(item.pop("comp_name") or "")
            try:
                item["effects"] = json.loads(item.get("effects") or "[]")
            except (TypeError, ValueError):
                item["effects"] = []
            try:
                item["anim"] = json.loads(item.get("anim") or "[]")
            except (TypeError, ValueError):
                item["anim"] = []
            out.setdefault(comp, []).append(item)
        return out

    def remove_missing_assets(self) -> int:
        rows = self.conn.execute("SELECT id, path FROM assets").fetchall()
        gone = [int(r["id"]) for r in rows if r["path"] and not Path(r["path"]).exists()]
        return self.remove_assets(gone)

    # ---------- 基础 ----------

    def close(self) -> None:
        try:
            self._main_conn.close()
        except sqlite3.Error:
            pass
        self.close_thread_connection()

    def close_thread_connection(self) -> None:
        """关闭并清掉当前后台线程自己打开的连接；主线程连接由 close() 管理。"""
        if threading.current_thread() is self._owner:
            return
        worker_conn = getattr(self._local, "conn", None)
        if worker_conn is not None:
            try:
                worker_conn.close()
            except sqlite3.Error:
                pass
            self._local.conn = None

    def __enter__(self) -> "Library":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---------- 写入串行化 ----------

    @contextmanager
    def write(self):
        """所有写操作排队走这一把可重入锁（读不排队，读多写少不互相等）。"""
        with self._write_lock:
            yield self.conn

    # ---------- 写入 ----------

    def upsert(self, info: ProjectInfo, *, keep_user_fields: bool = True) -> int:
        path = str(info.path)
        existing = self.conn.execute(
            "SELECT id, tags, note FROM projects WHERE path = ?", (path,)
        ).fetchone()
        tags = json.dumps(info.tags, ensure_ascii=False)
        note = info.note
        if existing is not None and keep_user_fields:
            if not info.tags:
                tags = existing["tags"]
            if not note:
                note = existing["note"]
        values = (
            path,
            info.name,
            info.ext,
            info.container,
            int(info.size),
            float(info.mtime),
            float(info.ctime),
            info.ae_version,
            info.created,
            info.modified,
            int(info.item_count),
            int(info.folder_count),
            int(info.solid_count),
            int(info.layer_count),
            int(info.missing_count),
            json.dumps(info.effects, ensure_ascii=False),
            tags,
            note,
            json.dumps(info.warnings, ensure_ascii=False),
            time.time(),
            info.source,
            info.category or FALLBACK_CATEGORY,
            float(info.added_at) if info.added_at else time.time(),
        )
        # 全文索引的补充文本：合成名 / 素材名 / 素材路径（这样搜合成名、素材名也能命中）
        search_extra = " ".join(
            [str(one.name or "") for one in info.comps]
            + [str(one.name or "") for one in info.footages]
            + [str(one.source_path or "") for one in info.footages]
        ).strip()
        values = values + (search_extra,)
        if existing is None:
            cursor = self.conn.execute(
                """INSERT INTO projects (path, name, ext, container, size, mtime, ctime,
                        ae_version, created, modified, item_count, folder_count, solid_count,
                        layer_count, missing_count, effects, tags, note, warnings, scanned_at, source,
                        category, added_at, search_extra)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                values,
            )
            project_id = int(cursor.lastrowid or 0)
        else:
            project_id = int(existing["id"])
            self.conn.execute(
                """UPDATE projects SET name=?, ext=?, container=?, size=?, mtime=?, ctime=?,
                        ae_version=?, created=?, modified=?, item_count=?, folder_count=?,
                        solid_count=?, layer_count=?, missing_count=?, effects=?, tags=?,
                        note=?, warnings=?, scanned_at=?, source=?, search_extra=?
                   WHERE id=?""",
                values[1:21] + (search_extra, project_id),
            )
            self.conn.execute("DELETE FROM comps WHERE project_id = ?", (project_id,))
            self.conn.execute("DELETE FROM footages WHERE project_id = ?", (project_id,))
        for comp in info.comps:
            cursor = self.conn.execute(
                """INSERT INTO comps (project_id, name, layer_count, width, height, duration, frame_rate, effects)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    project_id,
                    comp.name,
                    comp.layer_count,
                    comp.width,
                    comp.height,
                    comp.duration,
                    comp.frame_rate,
                    json.dumps(comp.effects, ensure_ascii=False),
                ),
            )
            comp_id = int(cursor.lastrowid or 0)
            for layer in getattr(comp, "layers", []) or []:
                self.conn.execute(
                    """INSERT INTO layers (comp_id, idx, name, in_point, out_point, start_time,
                                           stretch, source, parent, adjustment, enabled, three_d,
                                           font, effects, anim)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        comp_id,
                        int(getattr(layer, "index", 0) or 0),
                        str(getattr(layer, "name", "") or ""),
                        float(getattr(layer, "in_point", 0) or 0),
                        float(getattr(layer, "out_point", 0) or 0),
                        float(getattr(layer, "start_time", 0) or 0),
                        float(getattr(layer, "stretch", 1) or 1),
                        str(getattr(layer, "source", "") or ""),
                        str(getattr(layer, "parent", "") or ""),
                        1 if getattr(layer, "adjustment", False) else 0,
                        1 if getattr(layer, "enabled", True) else 0,
                        1 if getattr(layer, "three_d", False) else 0,
                        str(getattr(layer, "font", "") or ""),
                        json.dumps(list(getattr(layer, "effects", []) or []), ensure_ascii=False),
                        json.dumps(list(getattr(layer, "anim", []) or []), ensure_ascii=False),
                    ),
                )
        for footage in info.footages:
            self.conn.execute(
                """INSERT INTO footages (project_id, name, source_path, resolved_path, exists_flag,
                                        size, frames, kind)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    project_id,
                    footage.name,
                    footage.source_path,
                    footage.resolved_path,
                    1 if footage.exists else 0,
                    int(footage.size),
                    int(getattr(footage, "frames", 0) or 0),
                    footage.kind,
                ),
            )
        self.conn.commit()
        # 扫描/添加工程时，左侧"工程"树里自动出现一个同名节点
        self.ensure_group(info.name, info.path)
        return project_id

    def rename_path(self, project_id: int, new_path: str) -> None:
        self.conn.execute(
            "UPDATE projects SET path = ?, name = ? WHERE id = ?",
            (new_path, Path(new_path).stem, project_id),
        )
        self.conn.commit()

    def set_tags(self, project_id: int, tags: Iterable[str]) -> None:
        clean = [t.strip() for t in tags if t and t.strip()]
        self.conn.execute(
            "UPDATE projects SET tags = ? WHERE id = ?",
            (json.dumps(clean, ensure_ascii=False), project_id),
        )
        self.conn.commit()

    def set_note(self, project_id: int, note: str) -> None:
        self.conn.execute("UPDATE projects SET note = ? WHERE id = ?", (note, project_id))
        self.conn.commit()

    # ---------- 分类 ----------

    def categories(self) -> list[dict[str, Any]]:
        """分类列表（含工程数量）。

        bug 台账 #4：这是**读方法**，不顺手写库——工程里出现未登记的分类时
        只在结果里带出来，落库由 ensure_category 负责。
        """
        rows = self.conn.execute(
            """SELECT c.name, c.sort_order, c.color,
                      (SELECT COUNT(*) FROM projects p WHERE p.category = c.name) AS total
               FROM categories c ORDER BY c.sort_order, c.id"""
        ).fetchall()
        result = [dict(row) for row in rows]
        known = {item["name"] for item in result}
        for row in self.conn.execute(
            "SELECT category, COUNT(*) AS total FROM projects GROUP BY category"
        ).fetchall():
            if row["category"] and row["category"] not in known:
                result.append(
                    {"name": row["category"], "sort_order": 90, "color": "", "total": row["total"]}
                )
        return result

    def ensure_category(self, name: str) -> None:
        """把一个分类名登记进 categories 表（幂等；bug 台账 #4 拆出的写入口）。"""
        name = (name or "").strip()
        if not name:
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, 90)", (name,)
        )
        self.conn.commit()

    def add_category(self, name: str, *, color: str = "") -> bool:
        name = (name or "").strip()
        if not name:
            return False
        if self.conn.execute("SELECT 1 FROM categories WHERE name = ?", (name,)).fetchone():
            return False
        order = self.conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM categories"
        ).fetchone()[0]
        self.conn.execute(
            "INSERT INTO categories (name, sort_order, color) VALUES (?, ?, ?)",
            (name, order, color),
        )
        self.conn.commit()
        return True

    def rename_category(self, old: str, new: str) -> bool:
        new = (new or "").strip()
        if not new or new == old:
            return False
        if self.conn.execute("SELECT 1 FROM categories WHERE name = ?", (new,)).fetchone():
            return False
        self.conn.execute("UPDATE categories SET name = ? WHERE name = ?", (new, old))
        self.conn.execute("UPDATE projects SET category = ? WHERE category = ?", (new, old))
        self.conn.commit()
        return True

    def delete_category(self, name: str, *, move_to: str = FALLBACK_CATEGORY) -> int:
        if name == move_to:
            return 0
        cursor = self.conn.execute(
            "UPDATE projects SET category = ? WHERE category = ?", (move_to, name)
        )
        moved = cursor.rowcount or 0
        self.conn.execute("DELETE FROM categories WHERE name = ?", (name,))
        self.conn.commit()
        return moved

    def move_category(self, name: str, delta: int) -> bool:
        rows = self.conn.execute(
            "SELECT name FROM categories ORDER BY sort_order, id"
        ).fetchall()
        names = [row["name"] for row in rows]
        if name not in names:
            return False
        index = names.index(name)
        target = index + delta
        if not 0 <= target < len(names):
            return False
        names.insert(target, names.pop(index))
        for order, item in enumerate(names):
            self.conn.execute(
                "UPDATE categories SET sort_order = ? WHERE name = ?", (order, item)
            )
        self.conn.commit()
        return True

    def set_category(self, project_ids: Iterable[int], category: str) -> int:
        category = (category or "").strip() or FALLBACK_CATEGORY
        affected = 0
        for pid in project_ids:
            cursor = self.conn.execute(
                "UPDATE projects SET category = ? WHERE id = ?", (category, int(pid))
            )
            affected += cursor.rowcount or 0
        if affected:
            self.conn.execute(
                "INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, 90)", (category,)
            )
        self.conn.commit()
        return affected

    def category_of(self, project_id: int) -> str:
        row = self.conn.execute(
            "SELECT category FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        return row["category"] if row else FALLBACK_CATEGORY

    def set_added_at(self, project_ids: Iterable[int], timestamp: float) -> int:
        affected = 0
        for pid in project_ids:
            cursor = self.conn.execute(
                "UPDATE projects SET added_at = ? WHERE id = ?", (float(timestamp), int(pid))
            )
            affected += cursor.rowcount or 0
        self.conn.commit()
        return affected

    # ---------- 设置 ----------

    def setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self.conn.commit()

    def remove(self, project_id: int) -> None:
        self.conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        self.conn.commit()

    def snapshot_project(self, project_id: int) -> dict[str, Any] | None:
        """取出一个工程及其级联记录；用于移出索引后在短窗口内原样恢复。"""
        row = self.conn.execute("SELECT * FROM projects WHERE id = ?", (int(project_id),)).fetchone()
        if row is None:
            return None
        return {
            "project": dict(row),
            "comps": [dict(r) for r in self.conn.execute(
                "SELECT * FROM comps WHERE project_id = ? ORDER BY id", (int(project_id),))],
            "footages": [dict(r) for r in self.conn.execute(
                "SELECT * FROM footages WHERE project_id = ? ORDER BY id", (int(project_id),))],
            "layers": [dict(r) for r in self.conn.execute(
                "SELECT l.* FROM layers l JOIN comps c ON c.id = l.comp_id"
                " WHERE c.project_id = ? ORDER BY l.id", (int(project_id),))],
            "collection_items": [dict(r) for r in self.conn.execute(
                "SELECT * FROM collection_items WHERE project_id = ? ORDER BY id", (int(project_id),))],
        }

    def detach_project(self, project_id: int) -> dict[str, Any] | None:
        """在同一写锁内取快照并移出索引；不会触碰工程与素材文件。"""
        snapshot = self.snapshot_project(project_id)
        if snapshot is None:
            return None
        try:
            self.conn.execute("DELETE FROM projects WHERE id = ?", (int(project_id),))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return snapshot

    def restore_project(self, snapshot: dict[str, Any]) -> int:
        """按快照恢复工程、合成、素材、图层与合集关系；冲突时整笔回滚。"""
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("project"), dict):
            raise ValueError("索引快照不完整，无法恢复")
        project = snapshot["project"]
        project_id = int(project["id"])
        conflict = self.conn.execute(
            "SELECT 1 FROM projects WHERE id = ? OR path = ?", (project_id, str(project.get("path") or "")),
        ).fetchone()
        if conflict is not None:
            raise ValueError("这个工程已经重新入库，无需恢复")

        insert_project = (
            "INSERT INTO projects (id, path, name, ext, container, size, mtime, ctime, ae_version, created,"
            " modified, item_count, folder_count, solid_count, layer_count, missing_count, effects, tags,"
            " note, warnings, scanned_at, source, category, added_at, rating, liked, search_extra)"
            " VALUES (:id, :path, :name, :ext, :container, :size, :mtime, :ctime, :ae_version, :created,"
            " :modified, :item_count, :folder_count, :solid_count, :layer_count, :missing_count, :effects,"
            " :tags, :note, :warnings, :scanned_at, :source, :category, :added_at, :rating, :liked,"
            " :search_extra)"
        )
        insert_comp = (
            "INSERT INTO comps (id, project_id, name, layer_count, width, height, duration, frame_rate, effects)"
            " VALUES (:id, :project_id, :name, :layer_count, :width, :height, :duration, :frame_rate, :effects)"
        )
        insert_footage = (
            "INSERT INTO footages (id, project_id, name, source_path, resolved_path, exists_flag, size,"
            " frames, kind) VALUES (:id, :project_id, :name, :source_path, :resolved_path, :exists_flag,"
            " :size, :frames, :kind)"
        )
        insert_layer = (
            "INSERT INTO layers (id, comp_id, idx, name, in_point, out_point, start_time, stretch, source,"
            " parent, adjustment, enabled, three_d, font, effects, anim) VALUES (:id, :comp_id, :idx,"
            " :name, :in_point, :out_point, :start_time, :stretch, :source, :parent, :adjustment,"
            " :enabled, :three_d, :font, :effects, :anim)"
        )
        insert_collection_item = (
            "INSERT INTO collection_items (id, collection_id, project_id, added_at)"
            " VALUES (:id, :collection_id, :project_id, :added_at)"
        )
        try:
            with self.conn:
                self.conn.execute(insert_project, project)
                for row in snapshot.get("comps") or []:
                    self.conn.execute(insert_comp, row)
                for row in snapshot.get("footages") or []:
                    self.conn.execute(insert_footage, row)
                for row in snapshot.get("layers") or []:
                    self.conn.execute(insert_layer, row)
                for row in snapshot.get("collection_items") or []:
                    self.conn.execute(insert_collection_item, row)
        except Exception:
            raise
        return project_id

    def remove_missing(self) -> int:
        rows = self.conn.execute("SELECT id, path FROM projects").fetchall()
        gone = [int(r["id"]) for r in rows if not Path(r["path"]).exists()]
        for project_id in gone:
            self.remove(project_id)
        return len(gone)

    def clear(self) -> None:
        self.conn.executescript("DELETE FROM comps; DELETE FROM footages; DELETE FROM projects;")
        self.conn.commit()

    def all_tags(self) -> list[str]:
        tags: set[str] = set()
        for row in self.conn.execute("SELECT tags FROM projects"):
            try:
                tags.update(json.loads(row["tags"] or "[]"))
            except json.JSONDecodeError:
                continue
        return sorted(tags)

    # ---------- 查询 ----------

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        for key in ("effects", "tags", "warnings"):
            try:
                data[key] = json.loads(data.get(key) or "[]")
            except json.JSONDecodeError:
                data[key] = []
        data["effect_count"] = len(data["effects"])
        return data

    def search(self, query: str = "", *, tag: str = "", only_missing: bool = False,
               min_comps: int = 0, order: str = "mtime",
               category: str | None = None, folder: str = "") -> list[dict[str, Any]]:
        """检索。一条全字面量静态 SQL（SEARCH_SQL）+ 全参数绑定：

        - 词表 / FTS 候选集经 JSON 数组参数由 json_each 展开（空数组 = 不过滤）
        - 可选过滤全部是"空参数时恒真"的中性子句
        - 排序在 Python 侧做（与 v4 的 SQL 排序语义一致，省去 7 份重复 SQL）
        """
        terms = [t for t in (query or "").replace("　", " ").split(" ") if t]
        # FTS 候选缩小（纯优化，结果与纯 LIKE 一致）：每个可用词都必须命中
        fts_ids = "[]"
        if terms and self._fts:
            usable = [
                t for t in terms
                if len(t) >= 3 and t.isalnum() and t.upper() not in _FTS_KEYWORDS
            ]
            if usable:
                hits: set[int] | None = None
                for term in usable:
                    found = {
                        int(row["rowid"])
                        for row in self.conn.execute(
                            "SELECT rowid FROM project_search WHERE project_search MATCH ?",
                            (term,),
                        ).fetchall()
                    }
                    hits = found if hits is None else (hits & found)
                    if not hits:
                        break
                if not hits:
                    return []
                fts_ids = json.dumps(sorted(hits))
        rows = [
            self._row_to_dict(row)
            for row in self.conn.execute(
                SEARCH_SQL,
                {
                    "terms": json.dumps(terms, ensure_ascii=False),
                    "tag": str(tag or ""),
                    "category": str(category or ""),
                    "only_missing": 1 if only_missing else 0,
                    "min_comps": int(min_comps or 0),
                    "fts_has": 1 if fts_ids != "[]" else 0,
                    "fts_ids": fts_ids,
                },
            )
        ]
        # 排序（与 v4 的 ORDER BY 语义一致；Python 排序稳定，键即 v4 的列）
        if order == "added":
            rows.sort(key=lambda row: -(row["added_at"] or 0))
        elif order == "name":
            rows.sort(key=lambda row: str(row["name"] or "").lower())
        elif order == "size":
            rows.sort(key=lambda row: -(row["size"] or 0))
        elif order == "comps":
            rows.sort(key=lambda row: -(row["comp_count"] or 0))
        elif order == "missing":
            rows.sort(key=lambda row: -(row["missing_count"] or 0))
        elif order == "category":
            rows.sort(key=lambda row: (str(row["category"] or ""), -(row["mtime"] or 0)))
        else:
            rows.sort(key=lambda row: -(row["mtime"] or 0))
        if folder:
            # 只保留这个文件夹（含子目录）里的工程
            rows = [row for row in rows if path_in_folder(str(row.get("path") or ""), folder)]
        return rows

    def get(self, project_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT p.*,"
            " (SELECT COUNT(*) FROM comps c WHERE c.project_id = p.id) AS comp_count,"
            " (SELECT COUNT(*) FROM footages f WHERE f.project_id = p.id) AS footage_count"
            " FROM projects p WHERE p.id = ?",
            (project_id,),
        ).fetchone()
        if row is None:
            return None
        data = self._row_to_dict(row)
        data["comps"] = [
            {
                **dict(r),
                "effects": json.loads(r["effects"] or "[]"),
            }
            for r in self.conn.execute(
                "SELECT name, layer_count, width, height, duration, frame_rate, effects"
                " FROM comps WHERE project_id = ? ORDER BY layer_count DESC, name",
                (project_id,),
            )
        ]
        data["footages"] = [
            dict(r)
            for r in self.conn.execute(
                "SELECT name, source_path, resolved_path, exists_flag, size, kind"
                " FROM footages WHERE project_id = ? ORDER BY exists_flag ASC, name",
                (project_id,),
            )
        ]
        return data

    def find_by_path(self, path: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM projects WHERE path = ?", (str(path),)).fetchone()
        return self._row_to_dict(row) if row else None

    def stats(self) -> dict[str, Any]:
        row = self.conn.execute(
            """SELECT COUNT(*) AS projects, COALESCE(SUM(size),0) AS size,
                      COALESCE(SUM(missing_count),0) AS missing,
                      COALESCE(SUM(layer_count),0) AS layers
               FROM projects"""
        ).fetchone()
        comps = self.conn.execute("SELECT COUNT(*) FROM comps").fetchone()[0]
        footages = self.conn.execute("SELECT COUNT(*) FROM footages").fetchone()[0]
        return {
            "projects": row["projects"],
            "size": row["size"],
            "missing": row["missing"],
            "layers": row["layers"],
            "comps": comps,
            "footages": footages,
            "categories": len(self.categories()),
        }

    def all_effects(self) -> list[str]:
        seen: dict[str, int] = {}
        for row in self.conn.execute("SELECT effects FROM projects"):
            try:
                for name in json.loads(row["effects"] or "[]"):
                    seen[name] = seen.get(name, 0) + 1
            except json.JSONDecodeError:
                continue
        return [f"{name}（{count}）" for name, count in sorted(seen.items(), key=lambda kv: -kv[1])]


def comps_of(data: dict[str, Any]) -> list[CompInfo]:
    return [CompInfo(**{k: v for k, v in c.items() if k in CompInfo.__dataclass_fields__}) for c in data.get("comps", [])]


# ---------------------------------------------------------------------------
# 写操作统一排队（单一写者）
#
# 界面里的"扫描 / 打包 / 自动备份 / 自动跟随"是后台线程在跑，它们可能同时写库。
# 这里把公认的"写方法"统一套上 Library._write_lock（可重入），保证同一时刻只有
# 一个写者在写，跑并发测试时不会出现 "database is locked"。
# 读方法（search / groups / get / stats …）不加锁：读多写少，读不用排队。
# ---------------------------------------------------------------------------
WRITE_METHODS: tuple[str, ...] = (
    "upsert",
    "rename_path",
    "set_tags",
    "set_note",
    "add_category",
    "rename_category",
    "delete_category",
    "move_category",
    "set_category",
    "set_added_at",
    "set_setting",
    "remove",
    "detach_project",
    "restore_project",
    "remove_missing",
    "clear",
    "ensure_group",
    "create_group",
    "rename_group",
    "set_group_note",
    "set_group_added_at",
    "set_group_archived",   # bug 台账 #3：归档切换也是写，必须走锁
    "ensure_category",      # bug 台账 #4：从 categories() 拆出的写入口
    "delete_group",
    "add_assets",
    "remove_assets",
    "remove_missing_assets",
    "set_rating",
    "set_liked",
    "toggle_liked",
    "create_collection",
    "delete_collection",
    "add_to_collection",
    "remove_from_collection",
)


def _write_guarded(method):
    """给写方法套上那把可重入的写锁（保留原签名与文档）。"""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._write_lock:
            return method(self, *args, **kwargs)

    wrapper.__write_guarded__ = True  # type: ignore[attr-defined]
    return wrapper


for _method_name in WRITE_METHODS:
    _original = getattr(Library, _method_name, None)
    if _original is not None and not getattr(_original, "__write_guarded__", False):
        setattr(Library, _method_name, _write_guarded(_original))
del _method_name


def footages_of(data: dict[str, Any]) -> list[FootageInfo]:
    result = []
    for raw in data.get("footages", []):
        item = FootageInfo(
            name=raw.get("name", ""),
            source_path=raw.get("source_path", ""),
            resolved_path=raw.get("resolved_path", ""),
            exists=bool(raw.get("exists_flag")),
            size=raw.get("size", 0) or 0,
            kind=raw.get("kind", ""),
        )
        result.append(item)
    return result
