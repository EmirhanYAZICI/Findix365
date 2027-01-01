import contextlib
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time

from src.core.config import APP_SETTINGS
from src.core.logger import get_logger
from src.core.paths import get_data_path

logger = get_logger("db_core")
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")

_EMPTY_VALUES = frozenset({
  "", "-", "--", "nan", "none", "null", "n/a",
  "not found", "not found (checked)", "unavailable", "no website",
})


def _is_meaningful(val: object) -> bool:
  if val is None:
    return False
  s = str(val).strip()
  return bool(s) and s.lower() not in _EMPTY_VALUES


def _pick_non_empty(new_val: object, old_val: object, default: str = "") -> str:
  if _is_meaningful(new_val):
    return str(new_val).strip()
  if _is_meaningful(old_val):
    return str(old_val).strip()
  return default


def _valid_coord(val: object, min_v: float, max_v: float) -> float | None:
  if val is None or val == "":
    return None
  try:
    f = float(val)
    if min_v <= f <= max_v and f != 0.0:
      return f
  except (TypeError, ValueError):
    pass
  return None


class Database:
  def __init__(self, db_name: str | None = None, db_path: str | None = None):
    resolved_name = db_name or APP_SETTINGS.get("db_name", "crm_database.db")
    self.db_path = db_path or get_data_path(os.path.join("logs", resolved_name))
    parent = os.path.dirname(self.db_path)
    if parent:
      os.makedirs(parent, exist_ok=True)
    self._pool: list[sqlite3.Connection] = []
    self._pool_lock = threading.Lock()
    self._pool_max = 4
    self._closed = False
    self._create_tables()

  def _open_new_conn(self) -> sqlite3.Connection:
    conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=10000;")
    conn.execute("PRAGMA cache_size=-1024;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA mmap_size=16777216;")
    return conn

  def close_connections(self) -> None:
    """Close all pooled SQLite connections cleanly (required for Windows file unlock)."""
    with self._pool_lock:
      self._closed = True
      conns = list(self._pool)
      self._pool.clear()
    for conn in conns:
      try:
        conn.close()
      except Exception:
        pass

  def __del__(self) -> None:
    try:
      self.close_connections()
    except Exception:
      pass

  @contextlib.contextmanager
  def _get_connection(self):
    conn: sqlite3.Connection | None = None
    with self._pool_lock:
      if self._pool:
        conn = self._pool.pop()
    if conn is None:
      conn = self._open_new_conn()
    had_error = False
    try:
      yield conn
    except Exception:
      had_error = True
      try:
        conn.rollback()
      except Exception:
        pass
      raise
    finally:
      if had_error:
        try:
          conn.close()
        except Exception:
          pass
      else:
        if getattr(conn, "in_transaction", False):
          try:
            conn.rollback()
          except Exception:
            pass
        return_to_pool = False
        with self._pool_lock:
          if not self._closed and len(self._pool) < self._pool_max:
            self._pool.append(conn)
            return_to_pool = True
        if not return_to_pool:
          try:
            conn.close()
          except Exception:
            pass

  def _create_tables(self) -> None:
    try:
      with self._get_connection() as conn:
        conn.execute("PRAGMA auto_vacuum=INCREMENTAL;")
        conn.execute("PRAGMA journal_mode=WAL;")
        cursor = conn.cursor()

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_name TEXT UNIQUE NOT NULL,
            phone TEXT,
            email TEXT,
            website TEXT,
            rating REAL,
            address TEXT,
            score INTEGER DEFAULT 0,
            group_name TEXT,
            notes TEXT,
            stage TEXT DEFAULT 'New',
            company TEXT DEFAULT '',
            last_emailed_at TEXT,
            lat REAL,
            lng REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        existing_cols = {
          row["name"] for row in cursor.execute("PRAGMA table_info(leads)").fetchall()
        }
        if "last_emailed_at" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN last_emailed_at TEXT")
        if "company" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN company TEXT DEFAULT ''")
        if "lat" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN lat REAL")
        if "lng" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN lng REAL")
        if "updated_at" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN updated_at TEXT DEFAULT ''")
        if "owner_user" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN owner_user TEXT DEFAULT ''")
        if "source" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN source TEXT DEFAULT ''")
        if "tags" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN tags TEXT DEFAULT ''")
        if "estimated_value" not in existing_cols:
          cursor.execute("ALTER TABLE leads ADD COLUMN estimated_value REAL DEFAULT 0")

        cursor.execute(
          "UPDATE leads SET stage = TRIM(stage) "
          "WHERE stage IS NOT NULL AND stage != TRIM(stage)"
        )

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS campaign_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_name TEXT,
            target_address TEXT,
            action_type TEXT,
            status TEXT,
            sender_company TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS timeline_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_name TEXT NOT NULL,
            event_type TEXT,
            detail TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS mail_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_name TEXT NOT NULL,
            email TEXT NOT NULL,
            subject TEXT DEFAULT '',
            body_text TEXT DEFAULT '',
            mail_format TEXT DEFAULT 'clean_logo',
            attach_logo INTEGER DEFAULT 1,
            personalize INTEGER DEFAULT 1,
            company TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            scheduled_at REAL DEFAULT 0,
            sent_at TEXT DEFAULT '',
            error_msg TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT DEFAULT '',
            due_date TEXT DEFAULT '',
            priority TEXT DEFAULT 'Normal',
            status TEXT DEFAULT 'Pending',
            note TEXT DEFAULT '',
            owner_user TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')
        task_cols = {row["name"] for row in cursor.execute("PRAGMA table_info(tasks)").fetchall()}
        if "owner_user" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN owner_user TEXT DEFAULT ''")
        if "group_name" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN group_name TEXT DEFAULT ''")
        if "lead_name" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN lead_name TEXT DEFAULT ''")
        if "pos_x" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN pos_x REAL")
        if "pos_y" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN pos_y REAL")
        if "node_color" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN node_color TEXT DEFAULT ''")
        if "start_time" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN start_time TEXT DEFAULT ''")
        if "end_time" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN end_time TEXT DEFAULT ''")
        if "activity_type" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN activity_type TEXT DEFAULT 'task'")
        if "location" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN location TEXT DEFAULT ''")
        if "meeting_url" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN meeting_url TEXT DEFAULT ''")
        if "participants" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN participants TEXT DEFAULT ''")
        if "reminder_minutes" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN reminder_minutes INTEGER DEFAULT 0")
        if "reminder_fired" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN reminder_fired INTEGER DEFAULT 0")
        if "recurrence" not in task_cols:
          cursor.execute("ALTER TABLE tasks ADD COLUMN recurrence TEXT DEFAULT 'none'")

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS task_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_task_id INTEGER NOT NULL,
            to_task_id INTEGER NOT NULL,
            link_type TEXT DEFAULT 'next',
            label TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(from_task_id, to_task_id)
          )
        ''')
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_task_links_from ON task_links(from_task_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_task_links_to ON task_links(to_task_id)")

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS work_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            display_name TEXT DEFAULT '',
            date_key TEXT NOT NULL,
            shift_target_minutes INTEGER DEFAULT 480,
            status TEXT DEFAULT 'working',
            started_at REAL NOT NULL,
            ended_at REAL,
            last_state_at REAL NOT NULL,
            total_work_seconds INTEGER DEFAULT 0,
            total_break_seconds INTEGER DEFAULT 0,
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_sessions_user_date ON work_sessions(username, date_key)")

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS work_breaks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            reason TEXT DEFAULT '',
            started_at REAL NOT NULL,
            ended_at REAL,
            duration_seconds INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_breaks_session ON work_breaks(session_id)")

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            email TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            department TEXT DEFAULT 'General',
            role TEXT DEFAULT 'member',
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            last_login_at TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')
        user_cols = {row["name"] for row in cursor.execute("PRAGMA table_info(users)").fetchall()}
        if "phone" not in user_cols:
          cursor.execute("ALTER TABLE users ADD COLUMN phone TEXT DEFAULT ''")
        if "department" not in user_cols:
          cursor.execute("ALTER TABLE users ADD COLUMN department TEXT DEFAULT 'General'")
        if "email_verified" not in user_cols:
          cursor.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER DEFAULT 0")

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS authorized_emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            display_name TEXT DEFAULT '',
            department TEXT DEFAULT 'General',
            role TEXT DEFAULT 'member',
            status TEXT DEFAULT 'pending',
            invited_by TEXT DEFAULT '',
            verified_at TEXT DEFAULT '',
            last_login_at TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS email_verification_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            expires_at REAL NOT NULL,
            attempts INTEGER DEFAULT 0,
            used INTEGER DEFAULT 0,
            created_at REAL NOT NULL
          )
        ''')
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_email_otp_email ON email_verification_codes(email)")

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS user_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_hash TEXT UNIQUE NOT NULL,
            username TEXT NOT NULL,
            expires_at REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(username) REFERENCES users(username) ON DELETE CASCADE
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS workspace_settings (
            key TEXT PRIMARY KEY,
            value TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS team_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            kind TEXT DEFAULT 'group',
            description TEXT DEFAULT '',
            company TEXT DEFAULT '',
            department TEXT DEFAULT '',
            wa_group_link TEXT DEFAULT '',
            members TEXT DEFAULT '[]',
            auto_created INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS team_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_slug TEXT NOT NULL,
            sender_user TEXT NOT NULL,
            sender_name TEXT DEFAULT '',
            body TEXT NOT NULL,
            message_type TEXT DEFAULT 'chat',
            assignee TEXT DEFAULT '',
            task_id INTEGER,
            lead_name TEXT DEFAULT '',
            priority TEXT DEFAULT 'Normal',
            due_date TEXT DEFAULT '',
            wa_dispatch_text TEXT DEFAULT '',
            wa_dispatch_url TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS inventory_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            barcode TEXT DEFAULT '',
            name TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            warehouse TEXT DEFAULT 'Main Warehouse',
            quantity INTEGER DEFAULT 0,
            reserved_qty INTEGER DEFAULT 0,
            min_stock INTEGER DEFAULT 5,
            unit TEXT DEFAULT 'PCS',
            cost_price REAL DEFAULT 0.0,
            sale_price REAL DEFAULT 0.0,
            list_price REAL DEFAULT 0.0,
            logo_code TEXT DEFAULT '',
            logo_spec_code TEXT DEFAULT '',
            attributes_json TEXT DEFAULT '{}',
            updated_at TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS sales_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            channel_type TEXT DEFAULT 'website',
            base_url TEXT DEFAULT '',
            webhook_token TEXT DEFAULT '',
            seller_id TEXT DEFAULT '',
            warehouse TEXT DEFAULT 'Main Warehouse',
            sync_mode TEXT DEFAULT 'shared',
            safety_buffer INTEGER DEFAULT 0,
            auto_deduct INTEGER DEFAULT 1,
            is_active INTEGER DEFAULT 1,
            last_sync_at TEXT DEFAULT '',
            last_status TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS channel_stock_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT NOT NULL,
            channel_slug TEXT NOT NULL,
            remote_sku TEXT DEFAULT '',
            channel_qty INTEGER DEFAULT 0,
            channel_price REAL DEFAULT 0.0,
            last_pushed_qty INTEGER DEFAULT -1,
            sync_status TEXT DEFAULT 'pending',
            updated_at TEXT DEFAULT '',
            UNIQUE(sku, channel_slug)
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT NOT NULL,
            channel_slug TEXT DEFAULT '',
            movement_type TEXT NOT NULL,
            delta_qty INTEGER NOT NULL,
            balance_before INTEGER NOT NULL,
            balance_after INTEGER NOT NULL,
            order_ref TEXT DEFAULT '',
            operator TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')

        cursor.execute('''
          CREATE TABLE IF NOT EXISTS quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quote_no TEXT UNIQUE NOT NULL,
            company TEXT DEFAULT '',
            customer_name TEXT NOT NULL,
            customer_email TEXT DEFAULT '',
            customer_phone TEXT DEFAULT '',
            customer_tax_id TEXT DEFAULT '',
            customer_address TEXT DEFAULT '',
            currency TEXT DEFAULT 'TRY',
            status TEXT DEFAULT 'Taslak',
            valid_until TEXT DEFAULT '',
            items_json TEXT DEFAULT '[]',
            subtotal REAL DEFAULT 0,
            discount_total REAL DEFAULT 0,
            vat_total REAL DEFAULT 0,
            grand_total REAL DEFAULT 0,
            payment_terms TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_by TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        ''')
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_quotes_status ON quotes(status, id DESC)")

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, due_date)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_owner ON tasks(owner_user)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_score_id ON leads(score DESC, id DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_owner ON leads(owner_user)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_email ON leads(email)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_timeline_business ON timeline_logs(business_name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_campaign_business ON campaign_logs(business_name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_mail_queue_status ON mail_queue(status, scheduled_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_mail_queue_status_id ON mail_queue(status, id ASC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_token ON user_sessions(token_hash)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions(username)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_team_channels_slug ON team_channels(slug)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_team_messages_channel ON team_messages(channel_slug, id DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_team_messages_task ON team_messages(task_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_sku ON inventory_items(sku)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_barcode ON inventory_items(barcode)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_channel_stock_sku ON channel_stock_links(sku, channel_slug)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_sku ON stock_movements(sku, id DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_channel ON stock_movements(channel_slug, id DESC)")

        # Versioned local-first schema registry & FTS5 full-text search index
        cursor.execute(
          """
          CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
          """
        )
        cursor.execute(
          "INSERT OR IGNORE INTO schema_migrations (version, name) VALUES (365, 'findix365_wal_fts5_rolling_backups')"
        )
        cursor.execute("PRAGMA user_version = 365;")

        self._fts5_enabled = False
        try:
          cursor.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS leads_fts USING fts5(
              business_name, email, phone, website, address, group_name, notes, stage,
              content='leads', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
            )
            """
          )
          cursor.executescript(
            """
            CREATE TRIGGER IF NOT EXISTS leads_ai AFTER INSERT ON leads BEGIN
              INSERT INTO leads_fts(rowid, business_name, email, phone, website, address, group_name, notes, stage)
              VALUES (new.id, COALESCE(new.business_name,''), COALESCE(new.email,''), COALESCE(new.phone,''),
                      COALESCE(new.website,''), COALESCE(new.address,''), COALESCE(new.group_name,''),
                      COALESCE(new.notes,''), COALESCE(new.stage,''));
            END;
            CREATE TRIGGER IF NOT EXISTS leads_ad AFTER DELETE ON leads BEGIN
              INSERT INTO leads_fts(leads_fts, rowid, business_name, email, phone, website, address, group_name, notes, stage)
              VALUES ('delete', old.id, COALESCE(old.business_name,''), COALESCE(old.email,''), COALESCE(old.phone,''),
                      COALESCE(old.website,''), COALESCE(old.address,''), COALESCE(old.group_name,''),
                      COALESCE(old.notes,''), COALESCE(old.stage,''));
            END;
            CREATE TRIGGER IF NOT EXISTS leads_au AFTER UPDATE ON leads BEGIN
              INSERT INTO leads_fts(leads_fts, rowid, business_name, email, phone, website, address, group_name, notes, stage)
              VALUES ('delete', old.id, COALESCE(old.business_name,''), COALESCE(old.email,''), COALESCE(old.phone,''),
                      COALESCE(old.website,''), COALESCE(old.address,''), COALESCE(old.group_name,''),
                      COALESCE(old.notes,''), COALESCE(old.stage,''));
              INSERT INTO leads_fts(rowid, business_name, email, phone, website, address, group_name, notes, stage)
              VALUES (new.id, COALESCE(new.business_name,''), COALESCE(new.email,''), COALESCE(new.phone,''),
                      COALESCE(new.website,''), COALESCE(new.address,''), COALESCE(new.group_name,''),
                      COALESCE(new.notes,''), COALESCE(new.stage,''));
            END;
            """
          )
          fts_cnt = conn.execute("SELECT COUNT(*) FROM leads_fts").fetchone()[0]
          leads_cnt = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
          if leads_cnt > 0 and fts_cnt != leads_cnt:
            conn.execute("INSERT INTO leads_fts(leads_fts) VALUES ('rebuild')")
          self._fts5_enabled = True
        except Exception as fts_exc:
          logger.warning("FTS5 virtual table unavailable (falling back to indexed LIKE): %s", fts_exc)

        conn.commit()
        logger.info("Database tables, migrations, and FTS5 indexes verified.")
    except Exception as exc:
      logger.error("Database initialization error: %s", exc)

  def _upsert_lead_with_cursor(self, cursor: sqlite3.Cursor, data: dict, now_ts: str) -> bool:
    """Apply lead insert/merge rules within an existing transaction."""
    business_name = str(data.get("business_name", "")).strip()
    if not business_name:
      return False

    stage = str(data.get("stage", "New") or "New").strip() or "New"

    try:
      new_rating = float(data.get("rating", 0.0) or 0.0)
    except (TypeError, ValueError):
      new_rating = 0.0

    try:
      new_score = int(data.get("score", 0) or 0)
    except (TypeError, ValueError):
      new_score = 0

    new_lat = _valid_coord(data.get("lat"), -90.0, 90.0)
    new_lng = _valid_coord(data.get("lng"), -180.0, 180.0)
    try:
      new_val = float(data.get("estimated_value", 0.0) or 0.0)
    except (TypeError, ValueError):
      new_val = 0.0

    cursor.execute("SELECT * FROM leads WHERE business_name = ?", (business_name,))
    existing = cursor.fetchone()

    if existing:
      phone      = _pick_non_empty(data.get("phone"),      existing["phone"],      str(existing["phone"] or ""))
      email      = _pick_non_empty(data.get("email"),      existing["email"],      str(existing["email"] or ""))
      website    = _pick_non_empty(data.get("website"),    existing["website"],    str(existing["website"] or ""))
      address    = _pick_non_empty(data.get("address"),    existing["address"],    str(existing["address"] or ""))
      group_name = _pick_non_empty(data.get("group_name"), existing["group_name"], str(existing["group_name"] or ""))
      company    = _pick_non_empty(data.get("company"),    existing["company"],    str(existing["company"] or ""))
      owner_user = _pick_non_empty(data.get("owner_user"), existing["owner_user"] if "owner_user" in existing.keys() else "", "")
      source     = _pick_non_empty(data.get("source"),     existing["source"] if "source" in existing.keys() else "", "")
      tags       = _pick_non_empty(data.get("tags"),       existing["tags"] if "tags" in existing.keys() else "", "")
      rating     = new_rating if new_rating > 0 else float(existing["rating"] or 0.0)
      score      = max(new_score, int(existing["score"] or 0))
      est_val    = new_val if new_val > 0 else float((existing["estimated_value"] if "estimated_value" in existing.keys() else 0) or 0.0)
      lat_val    = new_lat if new_lat is not None else _valid_coord(existing["lat"], -90.0, 90.0)
      lng_val    = new_lng if new_lng is not None else _valid_coord(existing["lng"], -180.0, 180.0)

      cursor.execute('''
        UPDATE leads
        SET phone=?, email=?, website=?, rating=?, address=?, score=?, group_name=?, company=?, lat=?, lng=?,
            updated_at=?, owner_user=?, source=?, tags=?, estimated_value=?
        WHERE business_name=?
      ''', (phone, email, website, rating, address, score, group_name, company, lat_val, lng_val, now_ts, owner_user, source, tags, est_val, business_name))
    else:
      cursor.execute('''
        INSERT INTO leads (
          business_name, phone, email, website, rating, address, score, group_name, notes, stage, company, lat, lng,
          updated_at, owner_user, source, tags, estimated_value
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      ''', (
        business_name,
        str(data.get("phone", "") or "").strip(),
        str(data.get("email", "") or "").strip(),
        str(data.get("website", "") or "").strip(),
        new_rating,
        str(data.get("address", "") or "").strip(),
        new_score,
        str(data.get("group_name", "") or "").strip(),
        str(data.get("notes", "") or "").strip(),
        stage,
        str(data.get("company", "") or "").strip(),
        new_lat,
        new_lng,
        now_ts,
        str(data.get("owner_user", "") or "").strip(),
        str(data.get("source", "") or "").strip(),
        str(data.get("tags", "") or "").strip(),
        new_val,
      ))
    return True

  def upsert_lead(self, data: dict) -> None:
    """
    Insert or update a lead record.
    Never overwrites existing non-empty contact fields (email, phone, website,
    group_name, company) with empty or placeholder values; preserves notes and stage.
    """
    if not str(data.get("business_name", "")).strip():
      return
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        if self._upsert_lead_with_cursor(cursor, data, now_ts):
          conn.commit()
    except Exception as exc:
      logger.error("Lead upsert error: %s", exc)

  def upsert_leads_batch(self, items: list[dict]) -> int:
    """Insert or update multiple leads in a single SQLite transaction."""
    if not items:
      return 0
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    saved = 0
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        for item in items:
          if self._upsert_lead_with_cursor(cursor, item, now_ts):
            saved += 1
        conn.commit()
    except Exception as exc:
      logger.error("Batch lead upsert error: %s", exc)
      return 0
    return saved

  def update_coordinates(self, business_name: str, lat: float, lng: float) -> None:
    """Update geographic coordinates for an existing business."""
    lat_f = _valid_coord(lat, -90.0, 90.0)
    lng_f = _valid_coord(lng, -180.0, 180.0)
    if lat_f is None or lng_f is None:
      return
    try:
      with self._get_connection() as conn:
        conn.execute(
          "UPDATE leads SET lat=?, lng=? WHERE business_name=?",
          (lat_f, lng_f, business_name),
        )
        conn.commit()
    except Exception as exc:
      logger.error("Coordinate update error (%s): %s", business_name, exc)

  def delete_lead(self, business_name: str) -> None:
    """Remove a business and its associated campaign/timeline logs."""
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM timeline_logs WHERE business_name=?", (business_name,))
        cursor.execute("DELETE FROM campaign_logs WHERE business_name=?", (business_name,))
        cursor.execute("DELETE FROM leads WHERE business_name=?", (business_name,))
        conn.commit()
        logger.info("Deleted lead and associated logs: %s", business_name)
    except Exception as exc:
      logger.error("Lead delete error: %s", exc)

  def add_campaign_log(
    self,
    business_name: str,
    target_address: str,
    action_type: str,
    status: str,
    sender_company: str,
  ) -> None:
    try:
      with self._get_connection() as conn:
        conn.execute('''
          INSERT INTO campaign_logs (business_name, target_address, action_type, status, sender_company)
          VALUES (?, ?, ?, ?, ?)
        ''', (business_name, target_address, action_type, status, sender_company))
        conn.commit()
    except Exception as exc:
      logger.error("Campaign log insert error: %s", exc)

  def get_leads(self) -> list[dict]:
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads ORDER BY score DESC, id DESC")
        return [dict(row) for row in cursor.fetchall()]
    except Exception as exc:
      logger.error("Fetch leads error: %s", exc)
      return []

  def update_crm(self, business_name: str, stage: str, notes: str, company: str | None = None, owner_user: str | None = None) -> None:
    clean_stage = (stage or "New").strip() or "New"
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        fields = ["stage=?", "notes=?", "updated_at=?"]
        params: list[object] = [clean_stage, notes, now_ts]
        if company is not None:
          fields.append("company=?")
          params.append(company.strip())
        if owner_user is not None:
          fields.append("owner_user=?")
          params.append(owner_user.strip())
        params.append(business_name)
        conn.execute(f"UPDATE leads SET {', '.join(fields)} WHERE business_name=?", tuple(params))
        conn.commit()
    except Exception as exc:
      logger.error("CRM update error: %s", exc)

  def update_crm_stage(self, business_name: str, new_stage: str) -> None:
    """Update only the pipeline stage without altering notes or company assignment."""
    clean_stage = (new_stage or "New").strip() or "New"
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        conn.execute(
          "UPDATE leads SET stage=?, updated_at=? WHERE business_name=?",
          (clean_stage, now_ts, business_name),
        )
        conn.commit()
    except Exception as exc:
      logger.error("CRM stage update error: %s", exc)

  def log_timeline(self, business_name: str, event_type: str, detail: str) -> None:
    """Append an activity entry to the customer timeline."""
    try:
      with self._get_connection() as conn:
        conn.execute('''
          INSERT INTO timeline_logs (business_name, event_type, detail)
          VALUES (?, ?, ?)
        ''', (business_name, event_type, detail))
        conn.commit()
    except Exception as exc:
      logger.error("Timeline log error: %s", exc)

  def get_timeline(self, business_name: str) -> list[dict]:
    """Return chronological activity events for a business."""
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
          "SELECT * FROM timeline_logs WHERE business_name=? ORDER BY id DESC",
          (business_name,),
        )
        return [dict(row) for row in cursor.fetchall()]
    except Exception as exc:
      logger.error("Fetch timeline error: %s", exc)
      return []

  def mark_email_sent(self, business_name: str) -> None:
    """Record the latest outreach timestamp on the lead record."""
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
      with self._get_connection() as conn:
        conn.execute(
          "UPDATE leads SET last_emailed_at=? WHERE business_name=?",
          (ts, business_name),
        )
        conn.commit()
    except Exception as exc:
      logger.error("Update last_emailed_at error: %s", exc)

  def sent_today_count(self) -> int:
    """Return the count of emails sent today."""
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
          "SELECT COUNT(*) FROM leads WHERE last_emailed_at LIKE ?",
          (today + "%",),
        )
        lead_cnt = int(cursor.fetchone()[0])
        cursor.execute(
          "SELECT COUNT(*) FROM campaign_logs WHERE action_type='MAIL' AND status='SENT' "
          "AND date(created_at, 'localtime') = date('now', 'localtime')"
        )
        log_cnt = int(cursor.fetchone()[0])
        return max(lead_cnt, log_cnt)
    except Exception as exc:
      logger.error("Sent today count error: %s", exc)
      return 0

  def sent_last_hour_count(self) -> int:
    """Return the count of successful emails sent in the past 60 minutes."""
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
          "SELECT COUNT(*) FROM campaign_logs WHERE action_type='MAIL' AND status='SENT' "
          "AND created_at >= datetime('now', '-1 hour')"
        )
        return int(cursor.fetchone()[0])
    except Exception as exc:
      logger.error("Sent last hour count error: %s", exc)
      return 0

  # ── Persistent Anti-Spam Mail Queue ───────────────────────────────────────
  def enqueue_mail_batch(
    self,
    items: list[dict],
    subject: str = "",
    body_text: str = "",
    mail_format: str = "clean_logo",
    attach_logo: bool = True,
    personalize: bool = True,
    company: str = "",
    cooldown_days: int = 7,
    force: bool = False,
  ) -> dict:
    """Enqueue recipients with duplicate, bounce, and cooldown deduplication."""
    added = 0
    skipped_cooldown = 0
    skipped_duplicate = 0
    skipped_bounced = 0
    skipped_invalid = 0

    cutoff_dt = (datetime.datetime.now() - datetime.timedelta(days=max(0, cooldown_days))).strftime("%Y-%m-%d")

    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        pending_mails = {
          str(r["email"]).strip().lower()
          for r in cursor.execute("SELECT email FROM mail_queue WHERE status='pending'").fetchall()
        }
        bounced_mails = {
          str(r["target_address"]).strip().lower()
          for r in cursor.execute("SELECT target_address FROM campaign_logs WHERE status='BOUNCE'").fetchall()
          if r["target_address"]
        }
        bounced_mails.update(
          str(r["email"]).strip().lower()
          for r in cursor.execute("SELECT email FROM mail_queue WHERE status='bounced'").fetchall()
          if r["email"]
        )
        recent_mails: set[str] = set()
        if cooldown_days > 0 and not force:
          for r in cursor.execute(
            "SELECT email, last_emailed_at FROM leads WHERE last_emailed_at IS NOT NULL AND last_emailed_at != ''"
          ).fetchall():
            if str(r["last_emailed_at"])[:10] >= cutoff_dt and r["email"]:
              recent_mails.add(str(r["email"]).strip().lower())
          for r in cursor.execute(
            "SELECT target_address FROM campaign_logs WHERE action_type='MAIL' AND status='SENT' "
            "AND date(created_at, 'localtime') >= date(?)",
            (cutoff_dt,),
          ).fetchall():
            if r["target_address"]:
              recent_mails.add(str(r["target_address"]).strip().lower())

        for it in items:
          raw_mail = str(it.get("email") or "").strip()
          mail_low = raw_mail.lower()
          bname = str(it.get("business_name") or "").strip() or (raw_mail.split("@")[0] if "@" in raw_mail else "Contact")
          if not raw_mail or "@" not in raw_mail or "." not in raw_mail.split("@")[-1]:
            skipped_invalid += 1
            continue
          if mail_low in bounced_mails and not force:
            skipped_bounced += 1
            continue
          if mail_low in pending_mails:
            skipped_duplicate += 1
            continue
          if mail_low in recent_mails and not force:
            skipped_cooldown += 1
            continue

          cursor.execute(
            '''
            INSERT INTO mail_queue (
              business_name, email, subject, body_text, mail_format, attach_logo, personalize, company, status, scheduled_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0)
            ''',
            (
              bname,
              raw_mail,
              subject,
              body_text,
              mail_format or "clean_logo",
              1 if attach_logo else 0,
              1 if personalize else 0,
              company,
            ),
          )
          pending_mails.add(mail_low)
          added += 1
        conn.commit()
    except Exception as exc:
      logger.error("Queue batch enqueue error: %s", exc)

    return {
      "added": added,
      "skipped_cooldown": skipped_cooldown,
      "skipped_duplicate": skipped_duplicate,
      "skipped_bounced": skipped_bounced,
      "skipped_invalid": skipped_invalid,
    }

  def get_next_queued_mail(self, item_id: int | None = None) -> dict | None:
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        if item_id is not None:
          cursor.execute("SELECT * FROM mail_queue WHERE id=? AND status='pending'", (int(item_id),))
        else:
          cursor.execute(
            "SELECT * FROM mail_queue WHERE status='pending' ORDER BY scheduled_at ASC, id ASC LIMIT 1"
          )
        row = cursor.fetchone()
        return dict(row) if row else None
    except Exception as exc:
      logger.error("Fetch next queued mail error: %s", exc)
      return None

  def list_queued_mail(self, limit: int = 80) -> list[dict]:
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
          "SELECT * FROM mail_queue ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'failed' THEN 1 ELSE 2 END, id ASC LIMIT ?",
          (int(limit),),
        )
        return [dict(r) for r in cursor.fetchall()]
    except Exception as exc:
      logger.error("List queued mail error: %s", exc)
      return []

  def queue_summary(self) -> dict:
    counts = {"pending": 0, "sent": 0, "failed": 0, "bounced": 0, "skipped": 0}
    try:
      with self._get_connection() as conn:
        cursor = conn.cursor()
        for r in cursor.execute("SELECT status, COUNT(*) AS cnt FROM mail_queue GROUP BY status").fetchall():
          st = str(r["status"] or "pending")
          counts[st] = int(r["cnt"])
    except Exception as exc:
      logger.error("Queue summary error: %s", exc)
    counts["sent_today"] = self.sent_today_count()
    counts["sent_last_hour"] = self.sent_last_hour_count()
    return counts

  def update_queue_status(
    self, item_id: int, status: str, error_msg: str = "", sent_at: str = ""
  ) -> None:
    try:
      with self._get_connection() as conn:
        conn.execute(
          "UPDATE mail_queue SET status=?, error_msg=?, sent_at=? WHERE id=?",
          (status, error_msg[:400], sent_at, int(item_id)),
        )
        conn.commit()
    except Exception as exc:
      logger.error("Queue status update error: %s", exc)

  def mark_queue_bounced(self, email_addr: str, reason: str = "Bounce / Undeliverable") -> int:
    clean = (email_addr or "").strip().lower()
    if not clean:
      return 0
    try:
      with self._get_connection() as conn:
        cur = conn.execute(
          "UPDATE mail_queue SET status='bounced', error_msg=? WHERE lower(email)=? AND status='pending'",
          (reason[:300], clean),
        )
        conn.commit()
        return int(cur.rowcount or 0)
    except Exception as exc:
      logger.error("Queue bounce update error: %s", exc)
      return 0

  def clear_queue(self, only_completed: bool = False) -> int:
    try:
      with self._get_connection() as conn:
        if only_completed:
          cur = conn.execute("DELETE FROM mail_queue WHERE status IN ('sent', 'skipped', 'bounced')")
        else:
          cur = conn.execute("DELETE FROM mail_queue")
        conn.commit()
        return int(cur.rowcount or 0)
    except Exception as exc:
      logger.error("Queue clear error: %s", exc)
      return 0

  # ── Tasks, Visual Flow Links & Follow-Ups CRUD ────────────────────────────
  def add_task(
    self,
    title: str,
    company: str = "",
    due_date: str = "",
    priority: str = "Normal",
    note: str = "",
    owner_user: str = "",
    group_name: str = "",
    lead_name: str = "",
    pos_x: float | None = None,
    pos_y: float | None = None,
    node_color: str = "",
    start_time: str = "",
    end_time: str = "",
    activity_type: str = "task",
    location: str = "",
    meeting_url: str = "",
    participants: str = "",
    reminder_minutes: int = 0,
    recurrence: str = "none",
  ) -> int | None:
    clean_title = (title or "").strip()
    if not clean_title:
      return None
    prio = priority if priority in ("Low", "Normal", "High") else "Normal"
    act = activity_type if activity_type in ("task", "call", "meeting", "email", "visit", "whatsapp") else "task"
    rec = recurrence if recurrence in ("none", "daily", "weekly", "monthly") else "none"
    try:
      rem_min = max(0, min(10080, int(reminder_minutes or 0)))
    except (TypeError, ValueError):
      rem_min = 0
    px = float(pos_x) if pos_x is not None else None
    py = float(pos_y) if pos_y is not None else None
    try:
      with self._get_connection() as conn:
        cur = conn.execute(
          '''
          INSERT INTO tasks (
            title, company, due_date, priority, status, note, owner_user,
            group_name, lead_name, pos_x, pos_y, node_color,
            start_time, end_time, activity_type, location, meeting_url,
            participants, reminder_minutes, reminder_fired, recurrence
          )
          VALUES (?, ?, ?, ?, 'Pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
          ''',
          (
            clean_title,
            (company or "").strip(),
            (due_date or "").strip(),
            prio,
            (note or "").strip(),
            (owner_user or "").strip(),
            (group_name or "").strip(),
            (lead_name or "").strip(),
            px,
            py,
            (node_color or "").strip()[:24],
            (start_time or "").strip()[:8],
            (end_time or "").strip()[:8],
            act,
            (location or "").strip()[:240],
            (meeting_url or "").strip()[:360],
            (participants or "").strip()[:360],
            rem_min,
            rec,
          ),
        )
        conn.commit()
        return int(cur.lastrowid) if cur.lastrowid is not None else None
    except Exception as exc:
      logger.error("Task insert error: %s", exc)
      return None

  def update_task(self, task_id: int, **fields) -> bool:
    allowed = {
      "title",
      "company",
      "due_date",
      "priority",
      "status",
      "note",
      "owner_user",
      "group_name",
      "lead_name",
      "pos_x",
      "pos_y",
      "node_color",
      "start_time",
      "end_time",
      "activity_type",
      "location",
      "meeting_url",
      "participants",
      "reminder_minutes",
      "reminder_fired",
      "recurrence",
    }
    sets: list[str] = []
    params: list = []
    reset_alarm = False
    for k, v in fields.items():
      if k not in allowed or v is None:
        continue
      if k == "priority":
        val = str(v).strip()
        val = val if val in ("Low", "Normal", "High") else "Normal"
      elif k == "status":
        val = str(v).strip()
        val = val if val in ("Pending", "In Progress", "Completed") else "Pending"
      elif k == "activity_type":
        val = str(v).strip()
        val = val if val in ("task", "call", "meeting", "email", "visit", "whatsapp") else "task"
      elif k == "recurrence":
        val = str(v).strip()
        val = val if val in ("none", "daily", "weekly", "monthly") else "none"
      elif k == "reminder_minutes":
        try:
          val = max(0, min(10080, int(v)))
        except (TypeError, ValueError):
          continue
        reset_alarm = True
      elif k == "reminder_fired":
        val = 1 if int(bool(v)) else 0
      elif k in ("pos_x", "pos_y"):
        try:
          val = float(v)
        except (TypeError, ValueError):
          continue
      else:
        val = str(v).strip()
        if k == "title" and not val:
          continue
        if k == "node_color":
          val = val[:24]
        elif k in ("start_time", "end_time"):
          val = val[:8]
        elif k == "location":
          val = val[:240]
        elif k in ("meeting_url", "participants"):
          val = val[:360]
        if k in ("due_date", "start_time"):
          reset_alarm = True
      sets.append(f"{k}=?")
      params.append(val)
    if reset_alarm and "reminder_fired" not in fields:
      sets.append("reminder_fired=0")
    if not sets:
      return False
    params.append(int(task_id))
    try:
      with self._get_connection() as conn:
        cur = conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?", params)
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Task update error: %s", exc)
      return False

  def get_due_reminders(self, now_dt=None) -> list[dict]:
    """Return pending tasks whose scheduled alarm window has arrived (local time)."""
    import datetime as _dt
    now = now_dt or _dt.datetime.now()
    due_rows: list[dict] = []
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          "SELECT * FROM tasks WHERE status != 'Completed' AND reminder_minutes > 0 AND reminder_fired = 0 AND due_date != ''"
        ).fetchall()
      for r in rows:
        item = dict(r)
        raw_d = str(item.get("due_date") or "").strip()[:10]
        raw_t = str(item.get("start_time") or "").strip()[:5] or "09:00"
        try:
          event_dt = _dt.datetime.strptime(f"{raw_d} {raw_t}", "%Y-%m-%d %H:%M")
        except ValueError:
          continue
        rem_min = int(item.get("reminder_minutes") or 0)
        trigger_dt = event_dt - _dt.timedelta(minutes=rem_min)
        # Fire if trigger has arrived and event is not older than 7 days
        if trigger_dt <= now and (now - event_dt).days <= 7:
          item["trigger_at"] = trigger_dt.strftime("%Y-%m-%d %H:%M")
          due_rows.append(item)
      return due_rows
    except Exception as exc:
      logger.error("Get due reminders error: %s", exc)
      return []

  def mark_reminder_fired(self, task_id: int) -> bool:
    return self.update_task(int(task_id), reminder_fired=1)

  def advance_recurring_task(self, task_id: int) -> int | None:
    """When a recurring task is completed, schedule its next occurrence automatically."""
    import calendar as _cal
    import datetime as _dt
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (int(task_id),)).fetchone()
      if not row:
        return None
      t = dict(row)
      rec = str(t.get("recurrence") or "none").strip()
      raw_d = str(t.get("due_date") or "").strip()[:10]
      if rec not in ("daily", "weekly", "monthly") or not raw_d:
        return None
      try:
        base = _dt.date.fromisoformat(raw_d)
      except ValueError:
        return None
      if rec == "daily":
        nxt = base + _dt.timedelta(days=1)
      elif rec == "weekly":
        nxt = base + _dt.timedelta(days=7)
      else:
        y = base.year + (1 if base.month == 12 else 0)
        m = 1 if base.month == 12 else base.month + 1
        d = min(base.day, _cal.monthrange(y, m)[1])
        nxt = _dt.date(y, m, d)
      return self.add_task(
        title=t.get("title") or "",
        company=t.get("company") or "",
        due_date=nxt.isoformat(),
        priority=t.get("priority") or "Normal",
        note=t.get("note") or "",
        owner_user=t.get("owner_user") or "",
        group_name=t.get("group_name") or "",
        lead_name=t.get("lead_name") or "",
        start_time=t.get("start_time") or "",
        end_time=t.get("end_time") or "",
        activity_type=t.get("activity_type") or "task",
        location=t.get("location") or "",
        meeting_url=t.get("meeting_url") or "",
        participants=t.get("participants") or "",
        reminder_minutes=int(t.get("reminder_minutes") or 0),
        recurrence=rec,
      )
    except Exception as exc:
      logger.error("Advance recurring task error: %s", exc)
      return None

  def save_task_positions(self, positions: list[dict]) -> int:
    if not positions:
      return 0
    updated = 0
    try:
      with self._get_connection() as conn:
        for item in positions:
          if not isinstance(item, dict) or item.get("id") is None:
            continue
          try:
            tid = int(item["id"])
            px = max(0.0, min(8000.0, float(item.get("pos_x", 0))))
            py = max(0.0, min(8000.0, float(item.get("pos_y", 0))))
          except (TypeError, ValueError):
            continue
          cur = conn.execute("UPDATE tasks SET pos_x=?, pos_y=? WHERE id=?", (px, py, tid))
          updated += int(cur.rowcount or 0)
        conn.commit()
      return updated
    except Exception as exc:
      logger.error("Task positions save error: %s", exc)
      return 0

  def get_task_links(self) -> list[dict]:
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          '''
          SELECT l.* FROM task_links l
          INNER JOIN tasks t1 ON t1.id = l.from_task_id
          INNER JOIN tasks t2 ON t2.id = l.to_task_id
          ORDER BY l.id ASC
          '''
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.error("Task links list error: %s", exc)
      return []

  def add_task_link(
    self,
    from_task_id: int,
    to_task_id: int,
    link_type: str = "next",
    label: str = "",
  ) -> dict | None:
    try:
      src_id = int(from_task_id)
      dst_id = int(to_task_id)
    except (TypeError, ValueError):
      return None
    if src_id == dst_id:
      return None
    clean_type = (link_type or "next").strip().lower()
    if clean_type not in ("next", "blocks", "related", "handoff"):
      clean_type = "next"
    clean_label = (label or "").strip()[:60]
    try:
      with self._get_connection() as conn:
        exists_src = conn.execute("SELECT 1 FROM tasks WHERE id=?", (src_id,)).fetchone()
        exists_dst = conn.execute("SELECT 1 FROM tasks WHERE id=?", (dst_id,)).fetchone()
        if not exists_src or not exists_dst:
          return None
        dup = conn.execute(
          "SELECT * FROM task_links WHERE from_task_id=? AND to_task_id=?",
          (src_id, dst_id),
        ).fetchone()
        if dup:
          conn.execute(
            "UPDATE task_links SET link_type=?, label=? WHERE id=?",
            (clean_type, clean_label, int(dup["id"])),
          )
          conn.commit()
          row = conn.execute("SELECT * FROM task_links WHERE id=?", (int(dup["id"]),)).fetchone()
          return dict(row) if row else None
        cur = conn.execute(
          "INSERT INTO task_links (from_task_id, to_task_id, link_type, label) VALUES (?, ?, ?, ?)",
          (src_id, dst_id, clean_type, clean_label),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM task_links WHERE id=?", (int(cur.lastrowid),)).fetchone()
        return dict(row) if row else None
    except Exception as exc:
      logger.error("Task link insert error: %s", exc)
      return None

  def delete_task_link(self, link_id: int) -> bool:
    try:
      with self._get_connection() as conn:
        cur = conn.execute("DELETE FROM task_links WHERE id=?", (int(link_id),))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Task link delete error: %s", exc)
      return False

  def get_tasks(self, status_filter: str = "") -> list[dict]:
    try:
      with self._get_connection() as conn:
        if status_filter and status_filter != "All":
          rows = conn.execute(
            "SELECT * FROM tasks WHERE status=? ORDER BY CASE priority WHEN 'High' THEN 0 WHEN 'Normal' THEN 1 ELSE 2 END, due_date ASC, id DESC",
            (status_filter,),
          ).fetchall()
        else:
          rows = conn.execute(
            "SELECT * FROM tasks ORDER BY CASE status WHEN 'Completed' THEN 1 ELSE 0 END, CASE priority WHEN 'High' THEN 0 WHEN 'Normal' THEN 1 ELSE 2 END, id DESC"
          ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.error("Task list error: %s", exc)
      return []

  def update_task_status(self, task_id: int, status: str) -> bool:
    clean_st = status if status in ("Pending", "In Progress", "Completed") else "Pending"
    try:
      with self._get_connection() as conn:
        cur = conn.execute("UPDATE tasks SET status=? WHERE id=?", (clean_st, int(task_id)))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Task status update error: %s", exc)
      return False

  def delete_task(self, task_id: int) -> bool:
    try:
      tid = int(task_id)
      with self._get_connection() as conn:
        conn.execute("DELETE FROM task_links WHERE from_task_id=? OR to_task_id=?", (tid, tid))
        cur = conn.execute("DELETE FROM tasks WHERE id=?", (tid,))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Task delete error: %s", exc)
      return False

  def open_task_count(self) -> int:
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) FROM tasks WHERE status != 'Completed'").fetchone()
        return int(row[0]) if row else 0
    except Exception:
      return 0

  # ── Admin Email Allowlist & 6-Digit Email OTP Verification ────────────────
  def is_email_only_auth(self) -> bool:
    return (self.get_setting("auth_email_only_mode", "false") or "").strip().lower() in ("1", "true", "yes", "on")

  def set_email_only_auth(self, enabled: bool) -> bool:
    self.set_setting("auth_email_only_mode", "true" if enabled else "false")
    return self.is_email_only_auth()

  @staticmethod
  def _normalize_email(email: str) -> str:
    return str(email or "").strip().lower()

  @staticmethod
  def _valid_email_addr(email: str) -> bool:
    return bool(re.match(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$", email or ""))

  def list_authorized_emails(self) -> list[dict]:
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          "SELECT id, email, display_name, department, role, status, invited_by, verified_at, last_login_at, created_at FROM authorized_emails ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.error("List authorized emails error: %s", exc)
      return []

  def get_authorized_email(self, email: str) -> dict | None:
    clean = self._normalize_email(email)
    if not clean:
      return None
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM authorized_emails WHERE email=?", (clean,)).fetchone()
        return dict(row) if row else None
    except Exception:
      return None

  def add_authorized_email(
    self,
    email: str,
    display_name: str = "",
    department: str = "General",
    role: str = "member",
    invited_by: str = "",
  ) -> tuple[bool, str, dict | None]:
    clean_email = self._normalize_email(email)
    if not self._valid_email_addr(clean_email):
      return False, "Please enter a valid email address.", None
    clean_role = role if role in ("admin", "member") else "member"
    clean_disp = (display_name or clean_email.split("@", 1)[0]).strip()[:120]
    clean_dept = (department or "General").strip()[:80]
    try:
      with self._get_connection() as conn:
        existing = conn.execute("SELECT * FROM authorized_emails WHERE email=?", (clean_email,)).fetchone()
        if existing:
          conn.execute(
            "UPDATE authorized_emails SET display_name=?, department=?, role=?, status=CASE WHEN status='revoked' THEN 'pending' ELSE status END WHERE email=?",
            (clean_disp, clean_dept, clean_role, clean_email),
          )
          conn.commit()
          row = conn.execute("SELECT * FROM authorized_emails WHERE email=?", (clean_email,)).fetchone()
          return True, "Authorized email updated.", dict(row) if row else None
        plan = self.get_plan_state()
        cur_rows = conn.execute("SELECT COUNT(*) FROM authorized_emails WHERE status != 'revoked'").fetchone()
        active_allow = int(cur_rows[0]) if cur_rows else 0
        if active_allow >= int(plan.get("seat_limit") or 5):
          return False, f"SEAT_LIMIT_REACHED:{active_allow}/{plan.get('seat_limit', 5)}", None
        conn.execute(
          '''
          INSERT INTO authorized_emails (email, display_name, department, role, status, invited_by)
          VALUES (?, ?, ?, ?, 'pending', ?)
          ''',
          (clean_email, clean_disp, clean_dept, clean_role, (invited_by or "").strip()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM authorized_emails WHERE email=?", (clean_email,)).fetchone()
        return True, f"Email '{clean_email}' authorized for verified login.", dict(row) if row else None
    except Exception as exc:
      logger.error("Add authorized email error: %s", exc)
      return False, str(exc), None

  def set_authorized_email_status(self, email: str, status: str) -> tuple[bool, str, dict | None]:
    clean_email = self._normalize_email(email)
    clean_st = (status or "").strip().lower()
    if clean_st not in ("pending", "active", "revoked"):
      return False, "Invalid status.", None
    try:
      with self._get_connection() as conn:
        cur = conn.execute("UPDATE authorized_emails SET status=? WHERE email=?", (clean_st, clean_email))
        if not cur.rowcount:
          return False, "Authorized email not found.", None
        if clean_st == "revoked":
          u_rows = conn.execute("SELECT username FROM users WHERE LOWER(email)=?", (clean_email,)).fetchall()
          for ur in u_rows:
            conn.execute("DELETE FROM user_sessions WHERE username=?", (ur["username"],))
            conn.execute("UPDATE users SET is_active=0 WHERE username=?", (ur["username"],))
        conn.commit()
        row = conn.execute("SELECT * FROM authorized_emails WHERE email=?", (clean_email,)).fetchone()
        return True, f"Status updated to '{clean_st}'.", dict(row) if row else None
    except Exception as exc:
      logger.error("Update authorized email status error: %s", exc)
      return False, str(exc), None

  def delete_authorized_email(self, email: str) -> bool:
    clean_email = self._normalize_email(email)
    try:
      with self._get_connection() as conn:
        conn.execute("DELETE FROM email_verification_codes WHERE email=?", (clean_email,))
        cur = conn.execute("DELETE FROM authorized_emails WHERE email=?", (clean_email,))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Delete authorized email error: %s", exc)
      return False

  @staticmethod
  def _hash_otp(code: str, salt_hex: str) -> str:
    return hashlib.sha256(f"{salt_hex}:{code}".encode("utf-8")).hexdigest()

  def create_email_verification_code(
    self,
    email: str,
    ttl_seconds: int = 600,
    cooldown_seconds: int = 30,
  ) -> tuple[bool, str, str | None]:
    clean_email = self._normalize_email(email)
    if not self._valid_email_addr(clean_email):
      return False, "Please enter a valid email address.", None
    allow = self.get_authorized_email(clean_email)
    if not allow or allow.get("status") == "revoked":
      return False, "UNAUTHORIZED_EMAIL: This email address is not authorized by the main admin.", None
    now_ts = time.time()
    try:
      with self._get_connection() as conn:
        last = conn.execute(
          "SELECT created_at FROM email_verification_codes WHERE email=? ORDER BY id DESC LIMIT 1",
          (clean_email,),
        ).fetchone()
        if last and (now_ts - float(last["created_at"])) < float(cooldown_seconds):
          wait_s = max(1, int(cooldown_seconds - (now_ts - float(last["created_at"]))))
          return False, f"COOLDOWN: Please wait {wait_s} seconds before requesting a new code.", None
        # Invalidate previous unused codes for this email
        conn.execute("UPDATE email_verification_codes SET used=1 WHERE email=? AND used=0", (clean_email,))
        code = f"{secrets.randbelow(900000) + 100000:06d}"
        salt_hex = secrets.token_hex(12)
        c_hash = self._hash_otp(code, salt_hex)
        conn.execute(
          '''
          INSERT INTO email_verification_codes (email, code_hash, salt, expires_at, attempts, used, created_at)
          VALUES (?, ?, ?, ?, 0, 0, ?)
          ''',
          (clean_email, c_hash, salt_hex, now_ts + float(ttl_seconds), now_ts),
        )
        conn.commit()
        return True, "Verification code created.", code
    except Exception as exc:
      logger.error("Create OTP error: %s", exc)
      return False, str(exc), None

  def verify_email_code(
    self,
    email: str,
    code: str,
    new_password: str = "",
  ) -> tuple[bool, str, dict | None]:
    clean_email = self._normalize_email(email)
    clean_code = re.sub(r"\s+", "", str(code or ""))
    if not re.match(r"^\d{6}$", clean_code):
      return False, "Please enter the 6-digit numeric verification code.", None
    allow = self.get_authorized_email(clean_email)
    if not allow or allow.get("status") == "revoked":
      return False, "This email address is not authorized or has been revoked.", None
    now_ts = time.time()
    try:
      with self._get_connection() as conn:
        row = conn.execute(
          "SELECT * FROM email_verification_codes WHERE email=? AND used=0 ORDER BY id DESC LIMIT 1",
          (clean_email,),
        ).fetchone()
        if not row:
          return False, "No active verification code found. Please request a new code.", None
        if float(row["expires_at"]) < now_ts:
          conn.execute("UPDATE email_verification_codes SET used=1 WHERE id=?", (row["id"],))
          conn.commit()
          return False, "Verification code expired. Please request a new code.", None
        if int(row["attempts"]) >= 5:
          conn.execute("UPDATE email_verification_codes SET used=1 WHERE id=?", (row["id"],))
          conn.commit()
          return False, "Too many wrong attempts. Please request a new verification code.", None
        expected = self._hash_otp(clean_code, row["salt"])
        if not hmac.compare_digest(expected, row["code_hash"]):
          conn.execute("UPDATE email_verification_codes SET attempts=attempts+1 WHERE id=?", (row["id"],))
          conn.commit()
          return False, "Invalid verification code.", None

        # Valid single-use code: burn it and mark allowlist verified!
        conn.execute("UPDATE email_verification_codes SET used=1 WHERE id=?", (row["id"],))
        now_iso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
          "UPDATE authorized_emails SET status='active', verified_at=CASE WHEN verified_at='' THEN ? ELSE verified_at END, last_login_at=? WHERE email=?",
          (now_iso, now_iso, clean_email),
        )
        u_row = conn.execute("SELECT * FROM users WHERE LOWER(email)=?", (clean_email,)).fetchone()
        if u_row:
          uname = u_row["username"]
          conn.execute(
            "UPDATE users SET is_active=1, email_verified=1, last_login_at=?, role=?, department=? WHERE username=?",
            (now_iso, allow.get("role") or u_row["role"], allow.get("department") or u_row["department"], uname),
          )
          if new_password and len(new_password) >= 6:
            pw_h, s_h = self._hash_password(new_password)
            conn.execute("UPDATE users SET password_hash=?, salt=? WHERE username=?", (pw_h, s_h, uname))
          conn.commit()
          out_user = conn.execute(
            "SELECT id, username, display_name, email, phone, department, role, is_active, email_verified, last_login_at, created_at FROM users WHERE username=?",
            (uname,),
          ).fetchone()
          return True, "Email verified. Workspace unlocked.", dict(out_user) if out_user else None

        # Provision matching local operator account automatically on first verified email login
        base_u = re.sub(r"[^a-z0-9._-]+", "", clean_email.split("@", 1)[0].lower()) or "member"
        uname = base_u[:28]
        suffix = 1
        while conn.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone():
          suffix += 1
          uname = f"{base_u[:22]}_{suffix}"
        pw_raw = new_password if (new_password and len(new_password) >= 6) else secrets.token_urlsafe(18)
        pw_h, s_h = self._hash_password(pw_raw)
        conn.execute(
          '''
          INSERT INTO users (username, display_name, email, phone, department, role, password_hash, salt, is_active, email_verified, last_login_at)
          VALUES (?, ?, ?, '', ?, ?, ?, ?, 1, 1, ?)
          ''',
          (
            uname,
            allow.get("display_name") or base_u.title(),
            clean_email,
            allow.get("department") or "General",
            allow.get("role") or "member",
            pw_h,
            s_h,
            now_iso,
          ),
        )
        conn.commit()
        out_user = conn.execute(
          "SELECT id, username, display_name, email, phone, department, role, is_active, email_verified, last_login_at, created_at FROM users WHERE username=?",
          (uname,),
        ).fetchone()
        return True, "Email verified and operator account activated.", dict(out_user) if out_user else None
    except Exception as exc:
      logger.error("Verify OTP error: %s", exc)
      return False, str(exc), None

  # ── Local Operators & Salted PBKDF2 Authentication ────────────────────────
  @staticmethod
  def _hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt_str = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
      "sha256",
      password.encode("utf-8"),
      bytes.fromhex(salt_str),
      200_000,
    )
    return dk.hex(), salt_str

  @staticmethod
  def _hash_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()

  FREE_SEAT_LIMIT = 5

  def count_active_users(self) -> int:
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()
        return int(row[0]) if row else 0
    except Exception:
      return 0

  def get_plan_state(self) -> dict:
    """Return workspace plan tier and active seat usage (Free capped at 5 active employees)."""
    raw_tier = (self.get_setting("plan_tier", "free") or "free").strip().lower()
    tier = "pro" if raw_tier == "pro" else "free"
    try:
      stored_limit = int(self.get_setting("seat_limit", str(self.FREE_SEAT_LIMIT)) or self.FREE_SEAT_LIMIT)
    except (TypeError, ValueError):
      stored_limit = self.FREE_SEAT_LIMIT
    seat_limit = max(self.FREE_SEAT_LIMIT, stored_limit) if tier == "pro" else self.FREE_SEAT_LIMIT
    used = self.count_active_users()
    remaining = max(0, seat_limit - used)
    hint = self.get_setting("license_key_hint", "")
    return {
      "tier": tier,
      "plan_label": "Pro" if tier == "pro" else "Free",
      "free_limit": self.FREE_SEAT_LIMIT,
      "seat_limit": seat_limit,
      "seats_used": used,
      "seats_remaining": remaining,
      "can_add_seat": used < seat_limit,
      "license_key_hint": hint,
      "activated_at": self.get_setting("plan_activated_at", ""),
    }

  def activate_pro_plan(self, license_key: str) -> tuple[bool, str, dict]:
    """Validate and activate a Pro license key signed with FINDIX365_LICENSE_SECRET (or legacy FINDIX24_LICENSE_SECRET)."""
    clean_key = (license_key or "").strip().upper()
    if not clean_key:
      return False, "License key is required.", self.get_plan_state()
    signing_secret = (os.getenv("FINDIX365_LICENSE_SECRET") or os.getenv("FINDIX24_LICENSE_SECRET") or "").strip()
    if not signing_secret:
      return (
        False,
        "No license verification secret configured on this local server. Set FINDIX365_LICENSE_SECRET to verify Pro seat licenses.",
        self.get_plan_state(),
      )
    parts = clean_key.split("-")
    # Expected format: FINDIX365-PRO-<SEATS>-<HEX_SIG_12> (accepts legacy FINDIX24 prefix too)
    if len(parts) != 4 or parts[0] not in ("FINDIX365", "FINDIX24") or parts[1] != "PRO" or not parts[2].isdigit():
      return False, "Invalid license key format (expected FINDIX365-PRO-<SEATS>-<SIGNATURE>).", self.get_plan_state()
    try:
      licensed_seats = max(self.FREE_SEAT_LIMIT + 1, min(1000, int(parts[2])))
    except ValueError:
      return False, "Invalid seat count inside license key.", self.get_plan_state()
    payload = f"{parts[0]}-PRO-{parts[2]}".encode("utf-8")
    expected_sig = hmac.new(signing_secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()[:12].upper()
    if not hmac.compare_digest(parts[3], expected_sig):
      return False, "License key signature verification failed.", self.get_plan_state()

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    self.set_setting("plan_tier", "pro")
    self.set_setting("seat_limit", str(licensed_seats))
    self.set_setting("license_key_hint", f"{parts[0]}-PRO-{parts[2]}-••••")
    self.set_setting("plan_activated_at", now_str)
    return True, f"Pro plan activated ({licensed_seats} seats unlocked).", self.get_plan_state()

  def create_user(
    self,
    username: str,
    password: str,
    display_name: str = "",
    email: str = "",
    role: str = "member",
    phone: str = "",
    department: str = "General",
  ) -> tuple[bool, str, dict | None]:
    """Register a local workspace operator with PBKDF2-HMAC-SHA256 hash and atomic seat-limit check."""
    uname = (username or "").strip().lower()
    if not _USERNAME_RE.match(uname):
      return False, "Username must be 3-32 characters (letters, digits, '.', '_', '-').", None
    if not password or len(password) < 6:
      return False, "Password must be at least 6 characters.", None

    disp = (display_name or "").strip() or uname
    mail = (email or "").strip()
    tel = (phone or "").strip()
    dept = (department or "").strip() or "General"
    clean_role = role if role in ("admin", "member") else "member"

    try:
      plan = self.get_plan_state()
      seat_limit = int(plan["seat_limit"])
      with self._get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cnt_row = conn.execute("SELECT COUNT(*) FROM users").fetchone()
        active_row = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()
        total_users = int(cnt_row[0]) if cnt_row else 0
        active_users = int(active_row[0]) if active_row else 0
        if total_users == 0:
          clean_role = "admin"
        existing = conn.execute("SELECT id FROM users WHERE username=?", (uname,)).fetchone()
        if existing:
          conn.rollback()
          return False, f"Username '{uname}' is already registered.", None
        if active_users >= seat_limit:
          conn.rollback()
          return False, f"SEAT_LIMIT_REACHED:{active_users}/{seat_limit}", None

        pw_hash, salt_hex = self._hash_password(password)
        cur = conn.execute(
          '''
          INSERT INTO users (username, display_name, email, phone, department, role, password_hash, salt, is_active)
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
          ''',
          (uname, disp, mail, tel, dept, clean_role, pw_hash, salt_hex),
        )
        conn.commit()
        user_info = {
          "id": int(cur.lastrowid),
          "username": uname,
          "display_name": disp,
          "email": mail,
          "phone": tel,
          "department": dept,
          "role": clean_role,
          "is_active": 1,
        }
        return True, f"Operator account '{uname}' created.", user_info
    except Exception as exc:
      logger.error("Create user error: %s", exc)
      return False, str(exc), None

  def set_user_active(self, username: str, is_active: bool) -> tuple[bool, str, dict | None]:
    """Enable or disable an operator account while enforcing seat limit and protecting the last admin."""
    uname = (username or "").strip().lower()
    if not uname:
      return False, "Username is required.", None
    try:
      plan = self.get_plan_state()
      seat_limit = int(plan["seat_limit"])
      with self._get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id, username, role, is_active FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
          conn.rollback()
          return False, f"Operator '{uname}' not found.", None
        target_active = 1 if is_active else 0
        if target_active == 0 and row["role"] == "admin":
          other_admins = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1 AND username!=?",
            (uname,),
          ).fetchone()
          if not other_admins or int(other_admins[0]) == 0:
            conn.rollback()
            return False, "Cannot deactivate the last active admin account.", None
        if target_active == 1 and not int(row["is_active"] or 0):
          active_row = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()
          active_users = int(active_row[0]) if active_row else 0
          if active_users >= seat_limit:
            conn.rollback()
            return False, f"SEAT_LIMIT_REACHED:{active_users}/{seat_limit}", None
        conn.execute("UPDATE users SET is_active=? WHERE username=?", (target_active, uname))
        if target_active == 0:
          conn.execute("DELETE FROM user_sessions WHERE username=?", (uname,))
        conn.commit()
        updated = conn.execute(
          "SELECT id, username, display_name, email, phone, department, role, is_active, last_login_at, created_at FROM users WHERE username=?",
          (uname,),
        ).fetchone()
        return True, f"Operator '{uname}' {'activated' if target_active else 'deactivated'}.", dict(updated)
    except Exception as exc:
      logger.error("Set user active error: %s", exc)
      return False, str(exc), None

  def admin_reset_password(self, username: str, new_password: str) -> tuple[bool, str]:
    """Allow an admin to reset an operator's password without requiring the old password."""
    uname = (username or "").strip().lower()
    if not new_password or len(new_password) < 6:
      return False, "New password must be at least 6 characters."
    try:
      pw_hash, salt_hex = self._hash_password(new_password)
      with self._get_connection() as conn:
        cur = conn.execute(
          "UPDATE users SET password_hash=?, salt=? WHERE username=?",
          (pw_hash, salt_hex, uname),
        )
        if not cur.rowcount:
          return False, f"Operator '{uname}' not found."
        conn.execute("DELETE FROM user_sessions WHERE username=?", (uname,))
        conn.commit()
      return True, f"Password reset for '{uname}' and old sessions revoked."
    except Exception as exc:
      return False, str(exc)

  def set_user_role(self, username: str, role: str) -> tuple[bool, str, dict | None]:
    """Change an operator's role ('admin' | 'member') while protecting the last active admin."""
    uname = (username or "").strip().lower()
    clean_role = (role or "").strip().lower()
    if clean_role not in ("admin", "member"):
      return False, "Role must be 'admin' or 'member'.", None
    try:
      with self._get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id, username, role, is_active FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
          conn.rollback()
          return False, f"Operator '{uname}' not found.", None
        if row["role"] == "admin" and clean_role == "member":
          other_admins = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1 AND username!=?",
            (uname,),
          ).fetchone()
          if not other_admins or int(other_admins[0]) == 0:
            conn.rollback()
            return False, "Cannot demote the last active admin account.", None
        conn.execute("UPDATE users SET role=? WHERE username=?", (clean_role, uname))
        conn.commit()
        updated = conn.execute(
          "SELECT id, username, display_name, email, phone, department, role, is_active, last_login_at, created_at FROM users WHERE username=?",
          (uname,),
        ).fetchone()
        return True, f"Role updated for '{uname}' -> {clean_role}.", dict(updated)
    except Exception as exc:
      return False, str(exc), None

  def delete_user(self, username: str) -> tuple[bool, str]:
    """Delete an operator account and revoke all sessions (protects last active admin)."""
    uname = (username or "").strip().lower()
    if not uname:
      return False, "Username is required."
    try:
      with self._get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id, username, role, is_active FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
          conn.rollback()
          return False, f"Operator '{uname}' not found."
        if row["role"] == "admin" and int(row["is_active"] or 0):
          other_admins = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1 AND username!=?",
            (uname,),
          ).fetchone()
          if not other_admins or int(other_admins[0]) == 0:
            conn.rollback()
            return False, "Cannot delete the last active admin account."
        conn.execute("DELETE FROM user_sessions WHERE username=?", (uname,))
        conn.execute("DELETE FROM users WHERE username=?", (uname,))
        conn.commit()
      return True, f"Operator '{uname}' deleted."
    except Exception as exc:
      return False, str(exc)

  def get_registration_mode(self) -> str:
    val = (self.get_setting("registration_mode", "open") or "open").strip().lower()
    return "admin_only" if val == "admin_only" else "open"

  def set_registration_mode(self, mode: str) -> str:
    clean = "admin_only" if (mode or "").strip().lower() == "admin_only" else "open"
    self.set_setting("registration_mode", clean)
    return clean

  def authenticate_user(self, username: str, password: str) -> tuple[bool, dict | None]:
    """Verify username and password using constant-time digest comparison."""
    uname = (username or "").strip().lower()
    if not uname or not password:
      return False, None
    try:
      with self._get_connection() as conn:
        row = conn.execute(
          "SELECT id, username, display_name, email, phone, department, role, password_hash, salt, is_active FROM users WHERE username=?",
          (uname,),
        ).fetchone()
        if not row or not int(row["is_active"] or 0):
          return False, None
        computed_hash, _ = self._hash_password(password, row["salt"])
        if not hmac.compare_digest(computed_hash, row["password_hash"]):
          return False, None
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE users SET last_login_at=? WHERE id=?", (now_str, row["id"]))
        conn.commit()
        return True, {
          "id": row["id"],
          "username": row["username"],
          "display_name": row["display_name"],
          "email": row["email"],
          "phone": row["phone"] or "",
          "department": row["department"] or "General",
          "role": row["role"],
          "last_login_at": now_str,
        }
    except Exception as exc:
      logger.error("Authenticate user error: %s", exc)
      return False, None

  def create_session(self, username: str, ttl_seconds: int = 30 * 86400) -> str:
    """Create a persistent local session token and return the raw bearer/cookie value."""
    raw_token = secrets.token_urlsafe(32)
    tok_hash = self._hash_token(raw_token)
    expires_at = time.time() + max(300, int(ttl_seconds))
    now_ts = time.time()
    try:
      with self._get_connection() as conn:
        conn.execute("DELETE FROM user_sessions WHERE expires_at <= ?", (now_ts,))
        conn.execute(
          "INSERT INTO user_sessions (token_hash, username, expires_at) VALUES (?, ?, ?)",
          (tok_hash, (username or "").strip().lower(), expires_at),
        )
        conn.commit()
    except Exception as exc:
      logger.error("Create session error: %s", exc)
    return raw_token

  def validate_session(self, raw_token: str) -> dict | None:
    """Resolve an active local session token to a sanitized operator dictionary."""
    if not raw_token:
      return None
    tok_hash = self._hash_token(raw_token)
    now_ts = time.time()
    try:
      with self._get_connection() as conn:
        row = conn.execute(
          '''
          SELECT u.id, u.username, u.display_name, u.email, u.phone, u.department, u.role, s.expires_at
          FROM user_sessions s
          JOIN users u ON u.username = s.username
          WHERE s.token_hash=? AND s.expires_at > ? AND u.is_active = 1
          ''',
          (tok_hash, now_ts),
        ).fetchone()
        return dict(row) if row else None
    except Exception as exc:
      logger.error("Validate session error: %s", exc)
      return None

  def revoke_session(self, raw_token: str) -> bool:
    if not raw_token:
      return False
    tok_hash = self._hash_token(raw_token)
    try:
      with self._get_connection() as conn:
        cur = conn.execute("DELETE FROM user_sessions WHERE token_hash=?", (tok_hash,))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Revoke session error: %s", exc)
      return False

  def list_users(self) -> list[dict]:
    """List registered local operator accounts without exposing password hashes or salts."""
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          "SELECT id, username, display_name, email, phone, department, role, is_active, last_login_at, created_at FROM users ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.error("List users error: %s", exc)
      return []

  def update_user_profile(
    self,
    username: str,
    display_name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    department: str | None = None,
    role: str | None = None,
  ) -> tuple[bool, str, dict | None]:
    """Update operator display details, WhatsApp phone number, or department."""
    uname = (username or "").strip().lower()
    if not uname:
      return False, "Username is required.", None
    try:
      with self._get_connection() as conn:
        existing = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
        if not existing:
          return False, f"Operator '{uname}' not found.", None
        disp = (display_name.strip() if display_name is not None else existing["display_name"]) or uname
        mail = email.strip() if email is not None else (existing["email"] or "")
        tel = phone.strip() if phone is not None else (existing["phone"] or "")
        dept = (department.strip() if department is not None else (existing["department"] or "General")) or "General"
        clean_role = role if role in ("admin", "member") else (existing["role"] or "member")
        conn.execute(
          "UPDATE users SET display_name=?, email=?, phone=?, department=?, role=? WHERE username=?",
          (disp, mail, tel, dept, clean_role, uname),
        )
        conn.commit()
        updated = conn.execute(
          "SELECT id, username, display_name, email, phone, department, role, is_active, last_login_at, created_at FROM users WHERE username=?",
          (uname,),
        ).fetchone()
        return True, f"Operator '{uname}' profile updated.", dict(updated)
    except Exception as exc:
      logger.error("Update user profile error: %s", exc)
      return False, str(exc), None

  def change_user_password(self, username: str, old_password: str, new_password: str) -> tuple[bool, str]:
    if not new_password or len(new_password) < 6:
      return False, "New password must be at least 6 characters."
    ok, user = self.authenticate_user(username, old_password)
    if not ok or not user:
      return False, "Current password verification failed."
    try:
      pw_hash, salt_hex = self._hash_password(new_password)
      with self._get_connection() as conn:
        conn.execute(
          "UPDATE users SET password_hash=?, salt=? WHERE username=?",
          (pw_hash, salt_hex, user["username"]),
        )
        conn.execute("DELETE FROM user_sessions WHERE username=?", (user["username"],))
        conn.commit()
      return True, "Password updated and active sessions refreshed."
    except Exception as exc:
      return False, str(exc)

  def get_setting(self, key: str, default: str = "") -> str:
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT value FROM workspace_settings WHERE key=?", (key,)).fetchone()
        return str(row["value"]) if row else default
    except Exception:
      return default

  def set_setting(self, key: str, value: str) -> None:
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        conn.execute(
          '''
          INSERT INTO workspace_settings (key, value, updated_at)
          VALUES (?, ?, ?)
          ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
          ''',
          (key, str(value), now_str),
        )
        conn.commit()
    except Exception as exc:
      logger.error("Save workspace setting error: %s", exc)

  def is_auth_required(self) -> bool:
    stored = self.get_setting("auth_required", "")
    if stored in ("1", "true", "yes", "on"):
      return True
    if stored in ("0", "false", "no", "off"):
      return False
    return bool(APP_SETTINGS.get("auth_required", False))

  def set_auth_required(self, enabled: bool) -> None:
    self.set_setting("auth_required", "true" if enabled else "false")

  # ── Internal Team Chat Channels & Task Dispatch History ─────────────────
  @staticmethod
  def _decode_channel_row(row: sqlite3.Row) -> dict:
    item = dict(row)
    raw_members = item.get("members") or "[]"
    try:
      parsed = json.loads(raw_members) if isinstance(raw_members, str) else list(raw_members)
      item["members"] = [str(m) for m in parsed if str(m).strip()]
    except Exception:
      item["members"] = []
    return item

  def upsert_team_channel(
    self,
    slug: str,
    name: str,
    kind: str = "group",
    description: str = "",
    company: str = "",
    department: str = "",
    wa_group_link: str | None = None,
    members: list[str] | None = None,
    auto_created: bool = False,
  ) -> dict | None:
    """Create or update an internal team chat channel while preserving existing WhatsApp links if omitted."""
    clean_slug = re.sub(r"[^a-z0-9_-]+", "-", (slug or "").strip().lower()).strip("-")
    if not clean_slug:
      return None
    clean_name = (name or clean_slug).strip()
    clean_kind = kind if kind in ("general", "company", "department", "whatsapp_bridge", "direct", "custom", "group") else "group"
    members_json = json.dumps(list(members or []), ensure_ascii=False)
    try:
      with self._get_connection() as conn:
        existing = conn.execute("SELECT * FROM team_channels WHERE slug=?", (clean_slug,)).fetchone()
        if existing:
          final_wa = wa_group_link.strip() if wa_group_link is not None else (existing["wa_group_link"] or "")
          final_members = members_json if members is not None else (existing["members"] or "[]")
          conn.execute(
            '''
            UPDATE team_channels
            SET name=?, kind=?, description=?, company=?, department=?, wa_group_link=?, members=?
            WHERE slug=?
            ''',
            (
              clean_name,
              clean_kind,
              (description or existing["description"] or "").strip(),
              (company if company else (existing["company"] or "")).strip(),
              (department if department else (existing["department"] or "")).strip(),
              final_wa,
              final_members,
              clean_slug,
            ),
          )
        else:
          conn.execute(
            '''
            INSERT INTO team_channels (slug, name, kind, description, company, department, wa_group_link, members, auto_created)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
              clean_slug,
              clean_name,
              clean_kind,
              (description or "").strip(),
              (company or "").strip(),
              (department or "").strip(),
              (wa_group_link or "").strip(),
              members_json,
              1 if auto_created else 0,
            ),
          )
        conn.commit()
        row = conn.execute("SELECT * FROM team_channels WHERE slug=?", (clean_slug,)).fetchone()
        return self._decode_channel_row(row) if row else None
    except Exception as exc:
      logger.error("Team channel upsert error: %s", exc)
      return None

  def get_team_channel(self, slug: str) -> dict | None:
    clean_slug = (slug or "").strip().lower()
    if not clean_slug:
      return None
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM team_channels WHERE slug=?", (clean_slug,)).fetchone()
        return self._decode_channel_row(row) if row else None
    except Exception as exc:
      logger.error("Get team channel error: %s", exc)
      return None

  def get_team_channels(self) -> list[dict]:
    """List internal team channels with message count and latest preview."""
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          '''
          SELECT c.*,
            (SELECT COUNT(*) FROM team_messages m WHERE m.channel_slug = c.slug) AS message_count,
            (SELECT m.body FROM team_messages m WHERE m.channel_slug = c.slug ORDER BY m.id DESC LIMIT 1) AS last_message,
            (SELECT m.created_at FROM team_messages m WHERE m.channel_slug = c.slug ORDER BY m.id DESC LIMIT 1) AS last_message_at
          FROM team_channels c
          ORDER BY
            CASE c.kind
              WHEN 'general' THEN 0
              WHEN 'company' THEN 1
              WHEN 'department' THEN 2
              WHEN 'whatsapp_bridge' THEN 3
              WHEN 'direct' THEN 5
              ELSE 4
            END,
            c.id ASC
          '''
        ).fetchall()
        return [self._decode_channel_row(r) for r in rows]
    except Exception as exc:
      logger.error("List team channels error: %s", exc)
      return []

  def update_team_channel_wa_link(self, slug: str, wa_group_link: str) -> bool:
    clean_slug = (slug or "").strip().lower()
    try:
      with self._get_connection() as conn:
        cur = conn.execute(
          "UPDATE team_channels SET wa_group_link=? WHERE slug=?",
          ((wa_group_link or "").strip(), clean_slug),
        )
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Update channel WA link error: %s", exc)
      return False

  def delete_team_channel(self, slug: str) -> bool:
    clean_slug = (slug or "").strip().lower()
    if not clean_slug or clean_slug == "general":
      return False
    try:
      with self._get_connection() as conn:
        conn.execute("DELETE FROM team_messages WHERE channel_slug=?", (clean_slug,))
        cur = conn.execute("DELETE FROM team_channels WHERE slug=?", (clean_slug,))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Delete team channel error: %s", exc)
      return False

  def add_team_message(
    self,
    channel_slug: str,
    sender_user: str,
    body: str,
    sender_name: str = "",
    message_type: str = "chat",
    assignee: str = "",
    task_id: int | None = None,
    lead_name: str = "",
    priority: str = "Normal",
    due_date: str = "",
    wa_dispatch_text: str = "",
    wa_dispatch_url: str = "",
  ) -> dict | None:
    """Append an internal message or task assignment record to a team channel."""
    clean_slug = (channel_slug or "general").strip().lower() or "general"
    clean_body = (body or "").strip()
    if not clean_body:
      return None
    clean_sender = (sender_user or "operator").strip() or "operator"
    clean_type = message_type if message_type in ("chat", "assignment", "system", "dispatch") else "chat"
    clean_prio = priority if priority in ("High", "Normal", "Low") else "Normal"
    try:
      with self._get_connection() as conn:
        cur = conn.execute(
          '''
          INSERT INTO team_messages (
            channel_slug, sender_user, sender_name, body, message_type,
            assignee, task_id, lead_name, priority, due_date, wa_dispatch_text, wa_dispatch_url
          )
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
          ''',
          (
            clean_slug,
            clean_sender,
            (sender_name or clean_sender).strip(),
            clean_body,
            clean_type,
            (assignee or "").strip(),
            int(task_id) if task_id is not None else None,
            (lead_name or "").strip(),
            clean_prio,
            (due_date or "").strip(),
            (wa_dispatch_text or "").strip(),
            (wa_dispatch_url or "").strip(),
          ),
        )
        conn.commit()
        row = conn.execute(
          '''
          SELECT m.*, COALESCE(t.status, '') AS task_status, COALESCE(t.title, '') AS task_title
          FROM team_messages m
          LEFT JOIN tasks t ON t.id = m.task_id
          WHERE m.id=?
          ''',
          (int(cur.lastrowid),),
        ).fetchone()
        return dict(row) if row else None
    except Exception as exc:
      logger.error("Add team message error: %s", exc)
      return None

  def get_team_messages(self, channel_slug: str = "general", limit: int = 120) -> list[dict]:
    """Fetch chronological team messages with live linked task status."""
    clean_slug = (channel_slug or "general").strip().lower() or "general"
    lim = max(1, min(int(limit or 120), 500))
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          '''
          SELECT m.*, COALESCE(t.status, '') AS task_status, COALESCE(t.title, '') AS task_title
          FROM team_messages m
          LEFT JOIN tasks t ON t.id = m.task_id
          WHERE m.channel_slug=?
          ORDER BY m.id DESC
          LIMIT ?
          ''',
          (clean_slug, lim),
        ).fetchall()
        out = [dict(r) for r in rows]
        out.reverse()
        return out
    except Exception as exc:
      logger.error("Get team messages error: %s", exc)
      return []

  def delete_team_message(self, message_id: int) -> bool:
    try:
      with self._get_connection() as conn:
        cur = conn.execute("DELETE FROM team_messages WHERE id=?", (int(message_id),))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Delete team message error: %s", exc)
      return False

  # ── Customizable Inventory, Sales Channels & Atomic Stock Ledger ──────────
  _DEFAULT_INVENTORY_FIELDS = (
    {"key": "dimensions", "label": "Dimensions / Size", "type": "text"},
    {"key": "material", "label": "Material / Finish", "type": "text"},
    {"key": "warranty_months", "label": "Warranty (Months)", "type": "number"},
  )

  def get_inventory_custom_fields(self) -> list[dict]:
    """Return user-defined custom product attribute columns stored in workspace_settings."""
    raw = self.get_setting("inventory_custom_fields", "")
    if not raw:
      return [dict(f) for f in self._DEFAULT_INVENTORY_FIELDS]
    try:
      parsed = json.loads(raw)
      if isinstance(parsed, list):
        out: list[dict] = []
        for f in parsed:
          if isinstance(f, dict) and (f.get("key") or f.get("label")):
            k = re.sub(r"[^a-z0-9_]+", "_", str(f.get("key") or f.get("label")).strip().lower()).strip("_")
            if k:
              out.append({
                "key": k,
                "label": str(f.get("label") or k.replace("_", " ").title()).strip(),
                "type": str(f.get("type") or "text").strip() if f.get("type") in ("text", "number") else "text",
              })
        return out
    except Exception:
      pass
    return [dict(f) for f in self._DEFAULT_INVENTORY_FIELDS]

  def set_inventory_custom_fields(self, fields: list[dict]) -> list[dict]:
    """Persist custom inventory attribute definitions cleanly."""
    normalized: list[dict] = []
    seen: set[str] = set()
    for f in fields or []:
      if not isinstance(f, dict):
        continue
      raw_k = str(f.get("key") or f.get("label") or "").strip().lower()
      k = re.sub(r"[^a-z0-9_]+", "_", raw_k).strip("_")
      if not k or k in seen:
        continue
      seen.add(k)
      normalized.append({
        "key": k,
        "label": str(f.get("label") or k.replace("_", " ").title()).strip(),
        "type": str(f.get("type") or "text").strip() if f.get("type") in ("text", "number") else "text",
      })
    self.set_setting("inventory_custom_fields", json.dumps(normalized, ensure_ascii=False))
    return normalized

  @staticmethod
  def _decode_inventory_row(row: sqlite3.Row, channel_links: list[dict] | None = None) -> dict:
    item = dict(row)
    raw_attr = item.get("attributes_json") or "{}"
    try:
      attrs = json.loads(raw_attr) if isinstance(raw_attr, str) else dict(raw_attr)
      item["attributes"] = attrs if isinstance(attrs, dict) else {}
    except Exception:
      item["attributes"] = {}
    item["available_qty"] = max(0, int(item.get("quantity") or 0) - int(item.get("reserved_qty") or 0))
    item["low_stock"] = int(item.get("quantity") or 0) <= int(item.get("min_stock") or 0)
    item["channel_links"] = list(channel_links or [])
    return item

  def _recalc_channel_links_tx(
    self,
    cursor: sqlite3.Cursor,
    sku: str,
    master_qty: int,
    sale_price: float,
    now_ts: str,
    deducted_channel: str = "",
    deduct_delta: int = 0,
  ) -> None:
    """Recompute synced stock levels for all active sales channels within an active transaction."""
    channels = cursor.execute("SELECT * FROM sales_channels WHERE is_active = 1").fetchall()
    for ch in channels:
      cslug = ch["slug"]
      mode = (ch["sync_mode"] or "shared").lower()
      buf = max(0, int(ch["safety_buffer"] or 0))
      existing = cursor.execute(
        "SELECT * FROM channel_stock_links WHERE sku=? AND channel_slug=?",
        (sku, cslug),
      ).fetchone()

      if mode == "dedicated" and existing is not None:
        cur_ch_qty = int(existing["channel_qty"] or 0)
        if cslug == deducted_channel and deduct_delta != 0:
          new_ch_qty = max(0, cur_ch_qty + deduct_delta)
        else:
          new_ch_qty = cur_ch_qty
      elif mode == "buffer":
        new_ch_qty = max(0, master_qty - buf)
      else:
        new_ch_qty = max(0, master_qty)

      remote_sku = (existing["remote_sku"] if existing and existing["remote_sku"] else sku)
      last_pushed = int(existing["last_pushed_qty"]) if existing and existing["last_pushed_qty"] is not None else -1
      ch_price = float(existing["channel_price"]) if existing and float(existing["channel_price"] or 0) > 0 else float(sale_price or 0.0)
      status = "synced" if last_pushed == new_ch_qty else "pending"

      cursor.execute(
        '''
        INSERT INTO channel_stock_links (sku, channel_slug, remote_sku, channel_qty, channel_price, last_pushed_qty, sync_status, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(sku, channel_slug) DO UPDATE SET
          channel_qty=excluded.channel_qty,
          channel_price=excluded.channel_price,
          sync_status=excluded.sync_status,
          updated_at=excluded.updated_at
        ''',
        (sku, cslug, remote_sku, new_ch_qty, ch_price, last_pushed, status, now_ts),
      )

  def upsert_sales_channel(
    self,
    slug: str,
    name: str,
    channel_type: str = "website",
    base_url: str = "",
    seller_id: str = "",
    warehouse: str = "Main Warehouse",
    sync_mode: str = "shared",
    safety_buffer: int = 0,
    auto_deduct: bool = True,
    is_active: bool = True,
    webhook_token: str | None = None,
  ) -> dict | None:
    """Create or update a sales/ERP integration channel and link existing inventory SKUs."""
    clean_slug = re.sub(r"[^a-z0-9_-]+", "-", (slug or name or "").strip().lower()).strip("-")
    if not clean_slug:
      return None
    clean_name = (name or clean_slug).strip()
    valid_types = ("website", "trendyol", "hepsiburada", "n11", "shopier", "logo_erp", "woocommerce", "shopify", "custom_api", "b2b_crm")
    ctype = channel_type if channel_type in valid_types else "website"
    cmode = sync_mode if sync_mode in ("shared", "buffer", "dedicated") else "shared"
    buf = max(0, int(safety_buffer or 0))
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        cur = conn.cursor()
        existing = cur.execute("SELECT * FROM sales_channels WHERE slug=?", (clean_slug,)).fetchone()
        tok = (
          webhook_token.strip()
          if webhook_token
          else (existing["webhook_token"] if existing and existing["webhook_token"] else secrets.token_urlsafe(24))
        )
        cur.execute(
          '''
          INSERT INTO sales_channels (
            slug, name, channel_type, base_url, webhook_token, seller_id,
            warehouse, sync_mode, safety_buffer, auto_deduct, is_active
          )
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
          ON CONFLICT(slug) DO UPDATE SET
            name=excluded.name,
            channel_type=excluded.channel_type,
            base_url=excluded.base_url,
            webhook_token=excluded.webhook_token,
            seller_id=excluded.seller_id,
            warehouse=excluded.warehouse,
            sync_mode=excluded.sync_mode,
            safety_buffer=excluded.safety_buffer,
            auto_deduct=excluded.auto_deduct,
            is_active=excluded.is_active
          ''',
          (
            clean_slug,
            clean_name,
            ctype,
            (base_url or "").strip(),
            tok,
            (seller_id or "").strip(),
            (warehouse or "Main Warehouse").strip(),
            cmode,
            buf,
            1 if auto_deduct else 0,
            1 if is_active else 0,
          ),
        )
        for inv in cur.execute("SELECT sku, quantity, sale_price FROM inventory_items").fetchall():
          self._recalc_channel_links_tx(cur, inv["sku"], int(inv["quantity"] or 0), float(inv["sale_price"] or 0.0), now_ts)
        conn.commit()
        row = cur.execute("SELECT * FROM sales_channels WHERE slug=?", (clean_slug,)).fetchone()
        return dict(row) if row else None
    except Exception as exc:
      logger.error("Upsert sales channel error: %s", exc)
      return None

  def get_sales_channels(self) -> list[dict]:
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          '''
          SELECT c.*,
            (SELECT COUNT(*) FROM channel_stock_links l WHERE l.channel_slug = c.slug) AS linked_skus,
            (SELECT COUNT(*) FROM channel_stock_links l WHERE l.channel_slug = c.slug AND l.sync_status = 'pending') AS pending_syncs
          FROM sales_channels c
          ORDER BY c.id ASC
          '''
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.error("List sales channels error: %s", exc)
      return []

  def get_sales_channel(self, slug: str) -> dict | None:
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM sales_channels WHERE slug=?", ((slug or "").strip().lower(),)).fetchone()
        return dict(row) if row else None
    except Exception:
      return None

  def get_sales_channel_by_token(self, token: str) -> dict | None:
    tok = (token or "").strip()
    if not tok:
      return None
    try:
      with self._get_connection() as conn:
        for row in conn.execute("SELECT * FROM sales_channels WHERE is_active = 1").fetchall():
          stored = str(row["webhook_token"] or "")
          if stored and hmac.compare_digest(stored, tok):
            return dict(row)
        return None
    except Exception:
      return None

  def delete_sales_channel(self, slug: str) -> bool:
    clean_slug = (slug or "").strip().lower()
    if not clean_slug:
      return False
    try:
      with self._get_connection() as conn:
        conn.execute("DELETE FROM channel_stock_links WHERE channel_slug=?", (clean_slug,))
        cur = conn.execute("DELETE FROM sales_channels WHERE slug=?", (clean_slug,))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Delete sales channel error: %s", exc)
      return False

  def update_sales_channel_sync_status(self, slug: str, status_msg: str) -> None:
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        conn.execute(
          "UPDATE sales_channels SET last_sync_at=?, last_status=? WHERE slug=?",
          (now_ts, (status_msg or "")[:240], (slug or "").strip().lower()),
        )
        conn.commit()
    except Exception as exc:
      logger.error("Update sales channel status error: %s", exc)

  def upsert_inventory_item(self, data: dict) -> dict | None:
    """Create or update an inventory SKU with customizable attributes and sync channel allocations."""
    sku = str(data.get("sku") or data.get("code") or "").strip().upper()
    name = str(data.get("name") or "").strip()
    if not sku or not name:
      return None

    qty = max(0, int(float(data.get("quantity", 0) or 0)))
    reserved = max(0, int(float(data.get("reserved_qty", 0) or 0)))
    min_st = max(0, int(float(data.get("min_stock", 5) or 0)))
    cost_p = max(0.0, float(data.get("cost_price", 0.0) or 0.0))
    sale_p = max(0.0, float(data.get("sale_price", 0.0) or 0.0))
    list_p = max(sale_p, float(data.get("list_price", sale_p) or sale_p))
    attrs = data.get("attributes") if isinstance(data.get("attributes"), dict) else {}
    attrs_json = json.dumps(attrs, ensure_ascii=False)
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
      with self._get_connection() as conn:
        cur = conn.cursor()
        existing = cur.execute("SELECT quantity FROM inventory_items WHERE sku=?", (sku,)).fetchone()
        prev_qty = int(existing["quantity"] or 0) if existing else 0
        cur.execute(
          '''
          INSERT INTO inventory_items (
            sku, barcode, name, category, warehouse, quantity, reserved_qty, min_stock,
            unit, cost_price, sale_price, list_price, logo_code, logo_spec_code, attributes_json, updated_at
          )
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
          ON CONFLICT(sku) DO UPDATE SET
            barcode=excluded.barcode,
            name=excluded.name,
            category=excluded.category,
            warehouse=excluded.warehouse,
            quantity=excluded.quantity,
            reserved_qty=excluded.reserved_qty,
            min_stock=excluded.min_stock,
            unit=excluded.unit,
            cost_price=excluded.cost_price,
            sale_price=excluded.sale_price,
            list_price=excluded.list_price,
            logo_code=excluded.logo_code,
            logo_spec_code=excluded.logo_spec_code,
            attributes_json=excluded.attributes_json,
            updated_at=excluded.updated_at
          ''',
          (
            sku,
            str(data.get("barcode") or data.get("producerCode") or "").strip(),
            name,
            str(data.get("category") or data.get("stGrpCode") or "General").strip() or "General",
            str(data.get("warehouse") or "Main Warehouse").strip() or "Main Warehouse",
            qty,
            reserved,
            min_st,
            str(data.get("unit") or data.get("unitCode") or "PCS").strip().upper() or "PCS",
            cost_p,
            sale_p,
            list_p,
            str(data.get("logo_code") or data.get("code") or sku).strip(),
            str(data.get("logo_spec_code") or data.get("specCode") or "").strip(),
            attrs_json,
            now_ts,
          ),
        )
        if existing is None or prev_qty != qty:
          delta = qty - prev_qty
          cur.execute(
            '''
            INSERT INTO stock_movements (sku, channel_slug, movement_type, delta_qty, balance_before, balance_after, order_ref, operator, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
              sku,
              str(data.get("source_channel") or "admin").strip(),
              str(data.get("movement_type") or ("INITIAL" if existing is None else "ADJUST")).strip(),
              delta,
              prev_qty,
              qty,
              str(data.get("order_ref") or "").strip(),
              str(data.get("operator") or "system").strip(),
              str(data.get("note") or ("Initial SKU setup" if existing is None else "SKU balance updated")).strip(),
            ),
          )
        self._recalc_channel_links_tx(cur, sku, qty, sale_p, now_ts)
        conn.commit()
        return self.get_inventory_item(sku)
    except Exception as exc:
      logger.error("Upsert inventory item error: %s", exc)
      return None

  def get_inventory_item(self, sku: str) -> dict | None:
    clean_sku = (sku or "").strip().upper()
    if not clean_sku:
      return None
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM inventory_items WHERE sku=?", (clean_sku,)).fetchone()
        if not row:
          return None
        links = [
          dict(l)
          for l in conn.execute(
            "SELECT l.*, c.name AS channel_name, c.channel_type, c.sync_mode, c.safety_buffer "
            "FROM channel_stock_links l LEFT JOIN sales_channels c ON c.slug = l.channel_slug "
            "WHERE l.sku=? ORDER BY l.channel_slug ASC",
            (clean_sku,),
          ).fetchall()
        ]
        return self._decode_inventory_row(row, links)
    except Exception:
      return None

  def get_inventory_items(self) -> list[dict]:
    try:
      with self._get_connection() as conn:
        rows = conn.execute("SELECT * FROM inventory_items ORDER BY updated_at DESC, sku ASC").fetchall()
        link_rows = conn.execute(
          "SELECT l.*, c.name AS channel_name, c.channel_type, c.sync_mode, c.safety_buffer "
          "FROM channel_stock_links l LEFT JOIN sales_channels c ON c.slug = l.channel_slug "
          "ORDER BY l.channel_slug ASC"
        ).fetchall()
        links_by_sku: dict[str, list[dict]] = {}
        for lr in link_rows:
          d = dict(lr)
          links_by_sku.setdefault(d["sku"], []).append(d)
        return [self._decode_inventory_row(r, links_by_sku.get(r["sku"], [])) for r in rows]
    except Exception as exc:
      logger.error("Get inventory items error: %s", exc)
      return []

  def delete_inventory_item(self, sku: str) -> bool:
    clean_sku = (sku or "").strip().upper()
    if not clean_sku:
      return False
    try:
      with self._get_connection() as conn:
        conn.execute("DELETE FROM channel_stock_links WHERE sku=?", (clean_sku,))
        conn.execute("DELETE FROM stock_movements WHERE sku=?", (clean_sku,))
        cur = conn.execute("DELETE FROM inventory_items WHERE sku=?", (clean_sku,))
        conn.commit()
        return bool(cur.rowcount)
    except Exception as exc:
      logger.error("Delete inventory item error: %s", exc)
      return False

  def record_channel_stock_movement(
    self,
    sku: str,
    delta_qty: int,
    channel_slug: str = "direct",
    movement_type: str = "SALE",
    order_ref: str = "",
    operator: str = "operator",
    note: str = "",
    allow_negative: bool = False,
  ) -> tuple[bool, str, dict | None]:
    """
    Atomically apply a stock deduction/restock for a given sales channel, write an
    immutable ledger row, and recalculate synced quantities across all linked channels.
    """
    clean_sku = (sku or "").strip().upper()
    clean_ch = (channel_slug or "direct").strip().lower()
    if not clean_sku:
      return False, "SKU is required.", None
    try:
      delta = int(delta_qty)
    except (TypeError, ValueError):
      return False, "Quantity delta must be an integer.", None
    if delta == 0:
      return False, "Quantity delta cannot be zero.", None

    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
      with self._get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM inventory_items WHERE sku=?", (clean_sku,)).fetchone()
        if not row:
          conn.rollback()
          return False, f"SKU '{clean_sku}' not found.", None
        bal_before = int(row["quantity"] or 0)
        bal_after = bal_before + delta
        if bal_after < 0 and not allow_negative:
          conn.rollback()
          return False, f"Insufficient stock for {clean_sku} (available: {bal_before}, requested: {abs(delta)}).", None

        cur.execute("UPDATE inventory_items SET quantity=?, updated_at=? WHERE sku=?", (bal_after, now_ts, clean_sku))
        mcur = cur.execute(
          '''
          INSERT INTO stock_movements (sku, channel_slug, movement_type, delta_qty, balance_before, balance_after, order_ref, operator, note)
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
          ''',
          (
            clean_sku,
            clean_ch,
            (movement_type or "SALE").strip().upper(),
            delta,
            bal_before,
            bal_after,
            (order_ref or "").strip(),
            (operator or "operator").strip(),
            (note or "").strip(),
          ),
        )
        self._recalc_channel_links_tx(
          cur,
          clean_sku,
          bal_after,
          float(row["sale_price"] or 0.0),
          now_ts,
          deducted_channel=clean_ch,
          deduct_delta=delta,
        )
        conn.commit()
        mv = dict(cur.execute("SELECT * FROM stock_movements WHERE id=?", (int(mcur.lastrowid),)).fetchone())
      item = self.get_inventory_item(clean_sku)
      return True, f"Updated {clean_sku}: {bal_before} -> {bal_after} via {clean_ch}.", {"item": item, "movement": mv}
    except Exception as exc:
      logger.error("Stock movement transaction error: %s", exc)
      return False, str(exc), None

  def mark_channel_links_pushed(self, channel_slug: str, pushed_qty_by_sku: dict[str, int]) -> int:
    """Update last_pushed_qty and mark channel allocations synced after an API push."""
    cslug = (channel_slug or "").strip().lower()
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    updated = 0
    try:
      with self._get_connection() as conn:
        for sku, q in (pushed_qty_by_sku or {}).items():
          cur = conn.execute(
            "UPDATE channel_stock_links SET last_pushed_qty=?, sync_status='synced', updated_at=? WHERE channel_slug=? AND sku=?",
            (int(q), now_ts, cslug, str(sku).strip().upper()),
          )
          updated += int(cur.rowcount or 0)
        conn.commit()
    except Exception as exc:
      logger.error("Mark channel pushed error: %s", exc)
    return updated

  def get_stock_movements(self, sku: str = "", channel_slug: str = "", limit: int = 150) -> list[dict]:
    lim = max(1, min(int(limit or 150), 500))
    clauses: list[str] = []
    params: list[object] = []
    if (sku or "").strip():
      clauses.append("sku=?")
      params.append(sku.strip().upper())
    if (channel_slug or "").strip():
      clauses.append("channel_slug=?")
      params.append(channel_slug.strip().lower())
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(lim)
    try:
      with self._get_connection() as conn:
        rows = conn.execute(
          f"SELECT * FROM stock_movements {where_sql} ORDER BY id DESC LIMIT ?",
          tuple(params),
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.error("Get stock movements error: %s", exc)
      return []

  def search_leads_fts(self, query: str, limit: int = 250) -> list[dict]:
    """Fast local-first FTS5 prefix search across leads with automatic LIKE fallback."""
    q = (query or "").strip()
    if not q:
      return self.get_leads()[:limit]
    tokens = [re.sub(r'["\'*^():-]+', "", t).strip() for t in q.split()]
    tokens = [t for t in tokens if len(t) >= 2]
    try:
      with self._get_connection() as conn:
        if getattr(self, "_fts5_enabled", False) and tokens:
          fts_expr = " AND ".join(f'"{t}"*' for t in tokens[:6])
          rows = conn.execute(
            """
            SELECT l.* FROM leads_fts f
            JOIN leads l ON l.id = f.rowid
            WHERE leads_fts MATCH ?
            ORDER BY bm25(leads_fts), l.score DESC
            LIMIT ?
            """,
            (fts_expr, max(1, min(1000, int(limit)))),
          ).fetchall()
          return [dict(r) for r in rows]
        pat = f"%{q}%"
        rows = conn.execute(
          """
          SELECT * FROM leads
          WHERE business_name LIKE ? OR email LIKE ? OR phone LIKE ? OR website LIKE ? OR address LIKE ? OR notes LIKE ?
          ORDER BY score DESC, id DESC LIMIT ?
          """,
          (pat, pat, pat, pat, pat, pat, max(1, min(1000, int(limit)))),
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
      logger.warning("FTS search fallback error: %s", exc)
      return []

  # ── Hot Backup, Rolling Snapshots, Health Diagnostics & Portable Bundle ──
  def create_backup(self, dest_path: str) -> tuple[bool, str]:
    """Create an atomic, verified online SQLite backup from WAL state using temp swap."""
    tmp_path = f"{dest_path}.tmp.{os.getpid()}"
    try:
      parent = os.path.dirname(os.path.abspath(dest_path))
      if parent:
        os.makedirs(parent, exist_ok=True)
      with self._get_connection() as src_conn:
        dst_conn = sqlite3.connect(tmp_path, timeout=15.0)
        try:
          src_conn.backup(dst_conn)
          chk = dst_conn.execute("PRAGMA quick_check").fetchone()
          if not chk or str(chk[0]).lower() != "ok":
            raise RuntimeError("Backup quick_check failed")
        finally:
          dst_conn.close()
      os.replace(tmp_path, dest_path)
      return True, dest_path
    except Exception as exc:
      logger.error("SQLite backup error: %s", exc)
      try:
        if os.path.exists(tmp_path):
          os.remove(tmp_path)
      except OSError:
        pass
      return False, str(exc)

  def _backups_dir(self) -> str:
    bdir = os.path.join(os.path.dirname(os.path.abspath(self.db_path)), "backups")
    os.makedirs(bdir, exist_ok=True)
    return bdir

  def create_rolling_backup(self, keep: int = 7) -> tuple[bool, str, dict]:
    """Create a timestamped verified snapshot in logs/backups/ and rotate old copies."""
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"findix365_snapshot_{ts}.db"
    dest = os.path.join(self._backups_dir(), fname)
    ok, msg = self.create_backup(dest)
    if not ok:
      return False, msg, {}
    keep_n = max(1, min(30, int(keep)))
    snaps = sorted(
      [f for f in os.listdir(self._backups_dir()) if f.endswith(".db")],
      reverse=True,
    )
    for old_f in snaps[keep_n:]:
      try:
        os.remove(os.path.join(self._backups_dir(), old_f))
      except OSError:
        pass
    size_kb = round(os.path.getsize(dest) / 1024.0, 1) if os.path.isfile(dest) else 0.0
    return True, dest, {"filename": fname, "size_kb": size_kb, "retained": min(len(snaps), keep_n)}

  def list_rolling_backups(self) -> list[dict]:
    bdir = self._backups_dir()
    out = []
    for fn in sorted(os.listdir(bdir), reverse=True):
      if not fn.endswith(".db"):
        continue
      fp = os.path.join(bdir, fn)
      if os.path.isfile(fp):
        st = os.stat(fp)
        out.append({
          "filename": fn,
          "size_kb": round(st.st_size / 1024.0, 1),
          "created_at": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return out

  def get_db_health(self) -> dict:
    """Inspect SQLite integrity, WAL mode, FTS5 status, schema version, file size, pool, and table counts."""
    try:
      with self._get_connection() as conn:
        check_row = conn.execute("PRAGMA quick_check").fetchone()
        mode_row = conn.execute("PRAGMA journal_mode").fetchone()
        freelist_row = conn.execute("PRAGMA freelist_count").fetchone()
        page_count_row = conn.execute("PRAGMA page_count").fetchone()
        page_size_row = conn.execute("PRAGMA page_size").fetchone()
        ver_row = conn.execute("PRAGMA user_version").fetchone()
        existing_tbls = {
          r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')").fetchall()
        }
        tables = {}
        for tbl in (
          "leads", "tasks", "quotes", "mail_queue", "campaign_logs", "timeline_logs",
          "users", "team_channels", "team_messages", "inventory_items", "sales_channels",
          "stock_movements", "erp_parties", "erp_purchase_orders", "erp_invoices",
          "erp_finance_entries", "erp_employees", "erp_work_orders",
        ):
          if tbl in existing_tbls:
            row = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()
            tables[tbl] = int(row[0]) if row else 0
      size_bytes = os.path.getsize(self.db_path) if os.path.isfile(self.db_path) else 0
      wal_path = f"{self.db_path}-wal"
      wal_bytes = os.path.getsize(wal_path) if os.path.isfile(wal_path) else 0
      with self._pool_lock:
        pool_idle = len(self._pool)
      backups = self.list_rolling_backups()
      return {
        "ok": bool(check_row and str(check_row[0]).lower() == "ok"),
        "quick_check": str(check_row[0]) if check_row else "unknown",
        "journal_mode": str(mode_row[0]) if mode_row else "unknown",
        "schema_version": int(ver_row[0]) if ver_row else 0,
        "fts5_enabled": bool(getattr(self, "_fts5_enabled", False)),
        "engine": "SQLite WAL + FTS5",
        "size_kb": round(size_bytes / 1024.0, 1),
        "wal_kb": round(wal_bytes / 1024.0, 1),
        "freelist_count": int(freelist_row[0]) if freelist_row else 0,
        "page_count": int(page_count_row[0]) if page_count_row else 0,
        "page_size": int(page_size_row[0]) if page_size_row else 4096,
        "pool_idle": pool_idle,
        "pool_max": self._pool_max,
        "backups_count": len(backups),
        "latest_backup": backups[0]["created_at"] if backups else "",
        "db_path": os.path.basename(self.db_path),
        "tables": tables,
      }
    except Exception as exc:
      logger.error("DB health check error: %s", exc)
      return {"ok": False, "error": str(exc), "tables": {}}

  def optimize_memory(self, vacuum: bool = False) -> dict:
    """Drain idle pool FIRST (releasing Windows mmap/file handles), then checkpoint WAL, VACUUM, and shrink_memory."""
    t0 = time.perf_counter()
    wal_path = f"{self.db_path}-wal"
    before_db = os.path.getsize(self.db_path) if os.path.isfile(self.db_path) else 0
    before_wal = os.path.getsize(wal_path) if os.path.isfile(wal_path) else 0
    vacuumed = False
    dropped_conns = 0
    try:
      with self._pool_lock:
        while len(self._pool) > 0:
          c = self._pool.pop()
          dropped_conns += 1
          try:
            c.close()
          except Exception:
            pass
      maint = sqlite3.connect(self.db_path, timeout=15.0)
      try:
        try:
          maint.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        except Exception:
          pass
        if vacuum:
          maint.execute("VACUUM;")
          vacuumed = True
        else:
          try:
            maint.execute("PRAGMA incremental_vacuum(64);")
          except Exception:
            pass
        try:
          maint.execute("PRAGMA optimize;")
        except Exception:
          pass
        try:
          maint.execute("PRAGMA shrink_memory;")
        except Exception:
          pass
        try:
          maint.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        except Exception:
          pass
      finally:
        maint.close()
      after_db = os.path.getsize(self.db_path) if os.path.isfile(self.db_path) else 0
      after_wal = os.path.getsize(wal_path) if os.path.isfile(wal_path) else 0
      freed_bytes = (before_db + before_wal) - (after_db + after_wal)
      return {
        "ok": True,
        "vacuumed": vacuumed,
        "before_kb": round(before_db / 1024.0, 1),
        "after_kb": round(after_db / 1024.0, 1),
        "wal_before_kb": round(before_wal / 1024.0, 1),
        "wal_after_kb": round(after_wal / 1024.0, 1),
        "freed_kb": round(max(0, freed_bytes) / 1024.0, 1),
        "dropped_connections": dropped_conns,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
      }
    except Exception as exc:
      logger.error("DB optimize error: %s", exc)
      return {"ok": False, "error": str(exc), "vacuumed": False}

  def export_snapshot_bundle(self) -> dict:
    """Return a full JSON-serializable local CRM snapshot for portable backups."""
    try:
      with self._get_connection() as conn:
        leads = [dict(r) for r in conn.execute("SELECT * FROM leads ORDER BY score DESC, id DESC").fetchall()]
        tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()]
        logs = [dict(r) for r in conn.execute("SELECT * FROM campaign_logs ORDER BY id DESC LIMIT 1000").fetchall()]
        timeline = [dict(r) for r in conn.execute("SELECT * FROM timeline_logs ORDER BY id DESC LIMIT 1000").fetchall()]
        channels = [self._decode_channel_row(r) for r in conn.execute("SELECT * FROM team_channels ORDER BY id ASC").fetchall()]
        messages = [dict(r) for r in conn.execute("SELECT * FROM team_messages ORDER BY id DESC LIMIT 1000").fetchall()]
        inventory = [dict(r) for r in conn.execute("SELECT * FROM inventory_items ORDER BY sku ASC").fetchall()]
        sales_channels = [
          {k: ("configured" if (k == "webhook_token" and v) else v) for k, v in dict(r).items()}
          for r in conn.execute("SELECT * FROM sales_channels ORDER BY id ASC").fetchall()
        ]
        movements = [dict(r) for r in conn.execute("SELECT * FROM stock_movements ORDER BY id DESC LIMIT 1000").fetchall()]
      return {
        "exported_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "health": self.get_db_health(),
        "leads": leads,
        "tasks": tasks,
        "campaign_logs": logs,
        "timeline_logs": timeline,
        "team_channels": channels,
        "team_messages": messages,
        "inventory_items": inventory,
        "sales_channels": sales_channels,
        "stock_movements": movements,
      }
    except Exception as exc:
      logger.error("Snapshot export error: %s", exc)
      return {"error": str(exc)}

  # ── Commercial Quotes & Automated Proposal Engine ────────────────────────
  def create_quote(self, data: dict) -> tuple[bool, str, dict | None]:
    cname = str(data.get("customer_name") or "").strip()
    if not cname:
      return False, "Customer name is required.", None
    raw_items = data.get("items") or []
    if not isinstance(raw_items, list) or not raw_items:
      return False, "Add at least one line item to the quote.", None

    clean_items: list[dict] = []
    subtotal = 0.0
    discount_total = 0.0
    vat_total = 0.0
    for ln in raw_items:
      if not isinstance(ln, dict):
        continue
      name = str(ln.get("name") or "").strip()
      if not name:
        continue
      try:
        qty = max(0.01, float(ln.get("qty") or 1))
        price = max(0.0, float(ln.get("unit_price") or 0))
        disc = max(0.0, min(100.0, float(ln.get("discount_pct") or 0)))
        vat = max(0.0, min(100.0, float(ln.get("vat_rate") if ln.get("vat_rate") is not None else 20)))
      except (TypeError, ValueError):
        return False, "Invalid numeric value in quote line item.", None
      gross = qty * price
      disc_amt = gross * (disc / 100.0)
      net = gross - disc_amt
      vat_amt = net * (vat / 100.0)
      subtotal += gross
      discount_total += disc_amt
      vat_total += vat_amt
      clean_items.append({
        "sku": str(ln.get("sku") or "").strip().upper(),
        "name": name,
        "qty": round(qty, 3),
        "unit": str(ln.get("unit") or "ADET").strip().upper(),
        "unit_price": round(price, 2),
        "discount_pct": round(disc, 2),
        "vat_rate": round(vat, 2),
        "line_total": round(net + vat_amt, 2),
      })

    if not clean_items:
      return False, "Quote requires at least one valid line item.", None

    grand_total = round(subtotal - discount_total + vat_total, 2)
    currency = str(data.get("currency") or "TRY").upper()
    if currency not in ("TRY", "USD", "EUR"):
      currency = "TRY"
    status = str(data.get("status") or "Taslak").strip() or "Taslak"
    year = datetime.datetime.now().strftime("%Y")

    try:
      with self._get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        max_row = conn.execute(
          "SELECT MAX(CAST(SUBSTR(quote_no, 9) AS INTEGER)) FROM quotes WHERE quote_no LIKE ?",
          (f"FX-{year}-%",),
        ).fetchone()
        seq = (int(max_row[0]) if (max_row and max_row[0] is not None) else 0) + 1
        quote_no = f"FX-{year}-{seq:04d}"
        while conn.execute("SELECT 1 FROM quotes WHERE quote_no=?", (quote_no,)).fetchone():
          seq += 1
          quote_no = f"FX-{year}-{seq:04d}"
        cur = conn.execute(
          '''
          INSERT INTO quotes (
            quote_no, company, customer_name, customer_email, customer_phone,
            customer_tax_id, customer_address, currency, status, valid_until,
            items_json, subtotal, discount_total, vat_total, grand_total,
            payment_terms, notes, created_by
          ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
          ''',
          (
            quote_no,
            str(data.get("company") or "").strip(),
            cname,
            str(data.get("customer_email") or "").strip(),
            str(data.get("customer_phone") or "").strip(),
            str(data.get("customer_tax_id") or "").strip(),
            str(data.get("customer_address") or "").strip(),
            currency,
            status,
            str(data.get("valid_until") or "").strip(),
            json.dumps(clean_items, ensure_ascii=False),
            round(subtotal, 2),
            round(discount_total, 2),
            round(vat_total, 2),
            grand_total,
            str(data.get("payment_terms") or "").strip(),
            str(data.get("notes") or "").strip(),
            str(data.get("created_by") or "").strip(),
          ),
        )
        conn.commit()
        qid = int(cur.lastrowid)
      # Log timeline if customer exists in CRM
      try:
        self.log_timeline(cname, "QUOTE_CREATED", f"{quote_no} oluşturuldu ({grand_total:,.2f} {currency})")
      except Exception:
        pass
      return True, f"Teklif oluşturuldu: {quote_no}", self.get_quote(qid)
    except Exception as exc:
      logger.error("Create quote error: %s", exc)
      return False, str(exc), None

  @staticmethod
  def _decode_quote(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
      d["items"] = json.loads(d.get("items_json") or "[]")
    except Exception:
      d["items"] = []
    return d

  def list_quotes(self, limit: int = 100) -> list[dict]:
    try:
      with self._get_connection() as conn:
        rows = conn.execute("SELECT * FROM quotes ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        return [self._decode_quote(r) for r in rows]
    except Exception as exc:
      logger.error("List quotes error: %s", exc)
      return []

  def get_quote(self, quote_id: int) -> dict | None:
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM quotes WHERE id=?", (int(quote_id),)).fetchone()
        return self._decode_quote(row) if row else None
    except Exception:
      return None

  def update_quote_status(self, quote_id: int, status: str) -> tuple[bool, str, dict | None]:
    valid = ("Taslak", "Gönderildi", "Onaylandı", "Reddedildi", "Süresi Doldu")
    st = (status or "").strip()
    if st not in valid:
      return False, f"Invalid quote status: {st}", None
    try:
      with self._get_connection() as conn:
        row = conn.execute("SELECT * FROM quotes WHERE id=?", (int(quote_id),)).fetchone()
        if not row:
          return False, "Quote not found.", None
        conn.execute("UPDATE quotes SET status=? WHERE id=?", (st, int(quote_id)))
        conn.commit()
      q = self.get_quote(quote_id)
      if q and st == "Onaylandı":
        try:
          self.update_crm_stage(q["customer_name"], "Won")
          self.log_timeline(q["customer_name"], "QUOTE_APPROVED", f"{q['quote_no']} onaylandı -> Kazanıldı")
        except Exception:
          pass
      return True, f"Teklif durumu güncellendi: {st}", q
    except Exception as exc:
      return False, str(exc), None

  def delete_quote(self, quote_id: int) -> bool:
    try:
      with self._get_connection() as conn:
        cur = conn.execute("DELETE FROM quotes WHERE id=?", (int(quote_id),))
        conn.commit()
        return bool(cur.rowcount)
    except Exception:
      return False

  # ── Employee Shift & Break Time Tracking ────────────────────
  @staticmethod
  def _wt_fmt_ts(ts: float | None) -> str:
    if not ts:
      return ""
    return datetime.datetime.fromtimestamp(float(ts)).strftime("%H:%M:%S")

  def _wt_hydrate_session(self, conn, row) -> dict:
    now = time.time()
    s = dict(row)
    work_sec = int(s.get("total_work_seconds") or 0)
    brk_sec = int(s.get("total_break_seconds") or 0)
    last_at = float(s.get("last_state_at") or s.get("started_at") or now)
    if s.get("status") == "working":
      work_sec += max(0, int(now - last_at))
    elif s.get("status") == "break":
      brk_sec += max(0, int(now - last_at))
    target_sec = max(60, int(s.get("shift_target_minutes") or 480) * 60)
    remaining_sec = max(0, target_sec - work_sec)
    overtime_sec = max(0, work_sec - target_sec)
    pct = min(100, int(round((work_sec / target_sec) * 100)))
    brks = conn.execute(
      "SELECT id, reason, started_at, ended_at, duration_seconds FROM work_breaks WHERE session_id=? ORDER BY id DESC",
      (int(s["id"]),),
    ).fetchall()
    break_list = []
    for b in brks:
      bd = dict(b)
      dur = int(bd.get("duration_seconds") or 0)
      if not bd.get("ended_at"):
        dur = max(0, int(now - float(bd["started_at"])))
      break_list.append({
        "id": bd["id"],
        "reason": bd.get("reason") or "",
        "started_at": bd["started_at"],
        "ended_at": bd["ended_at"],
        "started_hhmm": self._wt_fmt_ts(bd["started_at"]),
        "ended_hhmm": self._wt_fmt_ts(bd["ended_at"]),
        "duration_seconds": dur,
      })
    return {
      "id": s["id"],
      "username": s["username"],
      "display_name": s.get("display_name") or s["username"],
      "date_key": s["date_key"],
      "shift_target_minutes": int(s.get("shift_target_minutes") or 480),
      "status": s["status"],
      "started_at": s["started_at"],
      "ended_at": s.get("ended_at"),
      "started_hhmm": self._wt_fmt_ts(s["started_at"]),
      "ended_hhmm": self._wt_fmt_ts(s.get("ended_at")),
      "work_seconds": work_sec,
      "break_seconds": brk_sec,
      "remaining_seconds": remaining_sec,
      "overtime_seconds": overtime_sec,
      "completion_pct": pct,
      "break_count": len(break_list),
      "breaks": break_list,
      "notes": s.get("notes") or "",
    }

  def start_work_session(self, username: str, display_name: str = "", target_minutes: int = 480, notes: str = "") -> dict:
    uname = (username or "operator").strip() or "operator"
    dname = (display_name or uname).strip()
    t_min = max(30, min(int(target_minutes or 480), 960))
    now = time.time()
    dkey = datetime.datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    with self._get_connection() as conn:
      active = conn.execute(
        "SELECT * FROM work_sessions WHERE username=? AND status IN ('working','break') ORDER BY id DESC LIMIT 1",
        (uname,),
      ).fetchone()
      if active:
        return self._wt_hydrate_session(conn, active)
      cur = conn.execute(
        "INSERT INTO work_sessions (username, display_name, date_key, shift_target_minutes, status, started_at, last_state_at, notes) "
        "VALUES (?, ?, ?, ?, 'working', ?, ?, ?)",
        (uname, dname, dkey, t_min, now, now, (notes or "").strip()[:300]),
      )
      conn.commit()
      row = conn.execute("SELECT * FROM work_sessions WHERE id=?", (int(cur.lastrowid),)).fetchone()
      return self._wt_hydrate_session(conn, row)

  def start_work_break(self, username: str, reason: str = "") -> dict | None:
    uname = (username or "operator").strip() or "operator"
    now = time.time()
    with self._get_connection() as conn:
      row = conn.execute(
        "SELECT * FROM work_sessions WHERE username=? AND status IN ('working','break') ORDER BY id DESC LIMIT 1",
        (uname,),
      ).fetchone()
      if not row:
        return None
      if row["status"] == "break":
        return self._wt_hydrate_session(conn, row)
      add_work = max(0, int(now - float(row["last_state_at"])))
      new_work = int(row["total_work_seconds"] or 0) + add_work
      conn.execute(
        "UPDATE work_sessions SET status='break', total_work_seconds=?, last_state_at=? WHERE id=?",
        (new_work, now, int(row["id"])),
      )
      conn.execute(
        "INSERT INTO work_breaks (session_id, username, reason, started_at) VALUES (?, ?, ?, ?)",
        (int(row["id"]), uname, (reason or "").strip()[:120], now),
      )
      conn.commit()
      updated = conn.execute("SELECT * FROM work_sessions WHERE id=?", (int(row["id"]),)).fetchone()
      return self._wt_hydrate_session(conn, updated)

  def end_work_break(self, username: str) -> dict | None:
    uname = (username or "operator").strip() or "operator"
    now = time.time()
    with self._get_connection() as conn:
      row = conn.execute(
        "SELECT * FROM work_sessions WHERE username=? AND status='break' ORDER BY id DESC LIMIT 1",
        (uname,),
      ).fetchone()
      if not row:
        active = conn.execute(
          "SELECT * FROM work_sessions WHERE username=? AND status='working' ORDER BY id DESC LIMIT 1",
          (uname,),
        ).fetchone()
        return self._wt_hydrate_session(conn, active) if active else None
      add_brk = max(0, int(now - float(row["last_state_at"])))
      new_brk = int(row["total_break_seconds"] or 0) + add_brk
      conn.execute(
        "UPDATE work_sessions SET status='working', total_break_seconds=?, last_state_at=? WHERE id=?",
        (new_brk, now, int(row["id"])),
      )
      open_b = conn.execute(
        "SELECT id, started_at FROM work_breaks WHERE session_id=? AND ended_at IS NULL ORDER BY id DESC LIMIT 1",
        (int(row["id"]),),
      ).fetchone()
      if open_b:
        dur = max(0, int(now - float(open_b["started_at"])))
        conn.execute(
          "UPDATE work_breaks SET ended_at=?, duration_seconds=? WHERE id=?",
          (now, dur, int(open_b["id"])),
        )
      conn.commit()
      updated = conn.execute("SELECT * FROM work_sessions WHERE id=?", (int(row["id"]),)).fetchone()
      return self._wt_hydrate_session(conn, updated)

  def end_work_session(self, username: str, notes: str = "") -> dict | None:
    uname = (username or "operator").strip() or "operator"
    now = time.time()
    with self._get_connection() as conn:
      row = conn.execute(
        "SELECT * FROM work_sessions WHERE username=? AND status IN ('working','break') ORDER BY id DESC LIMIT 1",
        (uname,),
      ).fetchone()
      if not row:
        return None
      work_sec = int(row["total_work_seconds"] or 0)
      brk_sec = int(row["total_break_seconds"] or 0)
      delta = max(0, int(now - float(row["last_state_at"])))
      if row["status"] == "working":
        work_sec += delta
      elif row["status"] == "break":
        brk_sec += delta
        open_b = conn.execute(
          "SELECT id, started_at FROM work_breaks WHERE session_id=? AND ended_at IS NULL ORDER BY id DESC LIMIT 1",
          (int(row["id"]),),
        ).fetchone()
        if open_b:
          conn.execute(
            "UPDATE work_breaks SET ended_at=?, duration_seconds=? WHERE id=?",
            (now, max(0, int(now - float(open_b["started_at"]))), int(open_b["id"])),
          )
      final_notes = (notes or row["notes"] or "").strip()[:300]
      conn.execute(
        "UPDATE work_sessions SET status='ended', ended_at=?, last_state_at=?, total_work_seconds=?, total_break_seconds=?, notes=? WHERE id=?",
        (now, now, work_sec, brk_sec, final_notes, int(row["id"])),
      )
      conn.commit()
      updated = conn.execute("SELECT * FROM work_sessions WHERE id=?", (int(row["id"]),)).fetchone()
      return self._wt_hydrate_session(conn, updated)

  def get_my_worktime(self, username: str) -> dict:
    uname = (username or "operator").strip() or "operator"
    dkey = datetime.datetime.now().strftime("%Y-%m-%d")
    with self._get_connection() as conn:
      active = conn.execute(
        "SELECT * FROM work_sessions WHERE username=? AND status IN ('working','break') ORDER BY id DESC LIMIT 1",
        (uname,),
      ).fetchone()
      today_rows = conn.execute(
        "SELECT * FROM work_sessions WHERE username=? AND date_key=? ORDER BY id DESC",
        (uname, dkey),
      ).fetchall()
      sessions = [self._wt_hydrate_session(conn, r) for r in today_rows]
      total_work = sum(s["work_seconds"] for s in sessions)
      total_break = sum(s["break_seconds"] for s in sessions)
      return {
        "active": self._wt_hydrate_session(conn, active) if active else None,
        "date_key": dkey,
        "today_work_seconds": total_work,
        "today_break_seconds": total_break,
        "today_sessions": sessions,
      }

  def get_admin_worktime_overview(self, date_key: str = "") -> dict:
    dkey = (date_key or datetime.datetime.now().strftime("%Y-%m-%d")).strip()
    with self._get_connection() as conn:
      rows = conn.execute(
        "SELECT * FROM work_sessions WHERE date_key=? ORDER BY id DESC",
        (dkey,),
      ).fetchall()
      sessions = [self._wt_hydrate_session(conn, r) for r in rows]
      working_cnt = sum(1 for s in sessions if s["status"] == "working")
      break_cnt = sum(1 for s in sessions if s["status"] == "break")
      ended_cnt = sum(1 for s in sessions if s["status"] == "ended")
      return {
        "date_key": dkey,
        "summary": {
          "total_sessions": len(sessions),
          "working_now": working_cnt,
          "on_break_now": break_cnt,
          "ended_today": ended_cnt,
          "total_work_seconds": sum(s["work_seconds"] for s in sessions),
          "total_break_seconds": sum(s["break_seconds"] for s in sessions),
        },
        "sessions": sessions,
      }


db = Database()
