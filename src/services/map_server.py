"""
src/services/map_server.py
--------------------------
Localhost-only (127.0.0.1) OpenFreeMap / GeoJSON bridge server.
Serves MapLibre GL JS assets and syncs CRM, scraper, and competitor pins
as well as area-search requests back to the workstation.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import queue
import threading
import time
import urllib.parse
import webbrowser

import requests

from src.core.logger import get_logger
from src.core.paths import get_resource_path
from src.database.db_core import db
from src.services.cache import maps_cache

logger = get_logger("map_server")

OPENFREEMAP_STYLES: dict[str, dict[str, str]] = {
  "liberty":  {"label": "Liberty (3D Detailed)",      "url": "https://tiles.openfreemap.org/styles/liberty"},
  "positron": {"label": "Positron (Light Corporate)", "url": "https://tiles.openfreemap.org/styles/positron"},
  "dark":     {"label": "Dark (Dark Analytics)",      "url": "https://tiles.openfreemap.org/styles/dark"},
  "bright":   {"label": "Bright (High Contrast)",     "url": "https://tiles.openfreemap.org/styles/bright"},
  "fiord":    {"label": "Fiord (Night Blue)",         "url": "https://tiles.openfreemap.org/styles/fiord"},
}

_ACTIVE_ROUTE_STAGES = frozenset({"New", "Interested", "In Discussion", "Proposal Sent", "Follow-Up"})


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
  r = 6371.0
  p1, p2 = math.radians(lat1), math.radians(lat2)
  dp = math.radians(lat2 - lat1)
  dl = math.radians(lng2 - lng1)
  a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
  return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_nearest_route(points: list[dict]) -> tuple[list[dict], float]:
  """
  Compute a nearest-neighbor discovery visit sequence and total distance (km)
  across points with valid coordinates.
  """
  valid = [
    p for p in points
    if isinstance(p.get("lat"), (int, float)) and isinstance(p.get("lng"), (int, float))
  ]
  if len(valid) <= 1:
    return valid, 0.0

  remaining = list(valid)
  ordered = [remaining.pop(0)]
  total_km = 0.0
  while remaining:
    cur = ordered[-1]
    best_idx = 0
    best_dist = float("inf")
    for idx, cand in enumerate(remaining):
      d = _haversine_km(cur["lat"], cur["lng"], cand["lat"], cand["lng"])
      if d < best_dist:
        best_dist = d
        best_idx = idx
    total_km += best_dist
    ordered.append(remaining.pop(best_idx))
  return ordered, round(total_km, 2)


def geocode_address_cached(address: str) -> tuple[float | None, float | None]:
  """Resolve an address to (lat, lng) via Nominatim with local cache."""
  cleaned = (address or "").strip()
  if not cleaned or cleaned.lower() in ("unavailable", "not found", "-", "n/a", "none"):
    return None, None

  cache_key = f"geocode::{cleaned.lower()}"
  hit = maps_cache.get(cache_key)
  if isinstance(hit, dict) and hit.get("lat") is not None and hit.get("lng") is not None:
    try:
      return float(hit["lat"]), float(hit["lng"])
    except (TypeError, ValueError):
      pass

  try:
    resp = requests.get(
      "https://nominatim.openstreetmap.org/search",
      params={"q": cleaned, "format": "jsonv2", "limit": 1},
      headers={"User-Agent": "Findix365/4.0 (LocalMapBridge)"},
      timeout=6,
    )
    if resp.status_code == 200:
      items = resp.json()
      if isinstance(items, list) and items:
        lat = float(items[0]["lat"])
        lng = float(items[0]["lon"])
        maps_cache.set(cache_key, {"lat": lat, "lng": lng})
        return lat, lng
  except Exception as exc:
    logger.debug("Geocode lookup error (%s): %s", cleaned[:40], exc)
  return None, None


class LocalMapServer:
  """127.0.0.1 OpenFreeMap and GeoJSON bridge server."""

  def __init__(self) -> None:
    self._lock = threading.Lock()
    self._server: ThreadingHTTPServer | None = None
    self._thread: threading.Thread | None = None
    self._port: int | None = None
    self._geocode_running = False

    self._mode = "crm"
    self._focus_target: dict | None = None
    self._scrape_points: list[dict] = []
    self._competitor_center: dict | None = None
    self._competitor_points: list[dict] = []
    self._route_names: list[str] = []
    self._search_queue: queue.Queue[dict] = queue.Queue()
    self._version = 1

  @property
  def port(self) -> int:
    return self.start()

  def start(self) -> int:
    with self._lock:
      if self._server is not None and self._port is not None:
        return self._port

      parent = self

      class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
          return

        def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
          self.send_response(status)
          self.send_header("Content-Type", content_type)
          self.send_header("Content-Length", str(len(data)))
          self.send_header("X-Content-Type-Options", "nosniff")
          self.send_header("Cache-Control", "no-store")
          self.end_headers()
          self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
          parsed = urllib.parse.urlparse(self.path)
          if parsed.path in ("/", "/index.html"):
            html_path = get_resource_path(os.path.join("assets", "map_viewer", "index.html"))
            try:
              with open(html_path, "rb") as f:
                self._send_bytes(200, "text/html; charset=utf-8", f.read())
            except FileNotFoundError:
              self._send_bytes(404, "text/plain; charset=utf-8", b"map_viewer/index.html not found")
            return

          if parsed.path == "/api/state.geojson":
            qs = urllib.parse.parse_qs(parsed.query)
            req_mode = (qs.get("mode", [""])[0] or "").strip() or None
            payload = parent.build_state_payload(mode=req_mode)
            self._send_bytes(
              200,
              "application/json; charset=utf-8",
              json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            )
            return

          self._send_bytes(404, "application/json; charset=utf-8", b'{"error":"not_found"}')

        def do_POST(self) -> None:  # noqa: N802
          parsed = urllib.parse.urlparse(self.path)
          try:
            length = int(self.headers.get("Content-Length", "0"))
          except ValueError:
            length = 0
          if length <= 0 or length > 65536:
            self._send_bytes(400, "application/json; charset=utf-8", b'{"error":"invalid_length"}')
            return

          body_raw = self.rfile.read(length)
          try:
            data = json.loads(body_raw.decode("utf-8"))
          except Exception:
            self._send_bytes(400, "application/json; charset=utf-8", b'{"error":"invalid_json"}')
            return

          if parsed.path == "/api/search-area":
            query = str(data.get("query", "")).strip()
            bbox = data.get("bbox")
            if not query or not isinstance(bbox, list) or len(bbox) != 4:
              self._send_bytes(400, "application/json; charset=utf-8", b'{"error":"missing_query_or_bbox"}')
              return
            try:
              clean_bbox = [float(x) for x in bbox]
            except (TypeError, ValueError):
              self._send_bytes(400, "application/json; charset=utf-8", b'{"error":"bad_bbox"}')
              return
            parent._search_queue.put({
              "query": query,
              "bbox": clean_bbox,
              "timestamp": time.time(),
            })
            self._send_bytes(200, "application/json; charset=utf-8", b'{"ok":true}')
            return

          if parsed.path == "/api/geocode-missing":
            parent.trigger_background_geocode()
            self._send_bytes(200, "application/json; charset=utf-8", b'{"ok":true}')
            return

          self._send_bytes(404, "application/json; charset=utf-8", b'{"error":"not_found"}')

      self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
      self._port = int(self._server.server_address[1])
      self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
      self._thread.start()
      logger.info("Local OpenFreeMap server started: http://127.0.0.1:%s", self._port)
      return self._port

  def stop(self) -> None:
    with self._lock:
      if self._server is not None:
        try:
          self._server.shutdown()
          self._server.server_close()
        except Exception:
          pass
        self._server = None
        self._port = None

  def _bump(self) -> None:
    self._version += 1

  def get_url(self, mode: str | None = None, view: str | None = None) -> str:
    port = self.start()
    params = {}
    if mode:
      params["mode"] = mode
    if view:
      params["view"] = view
    qs = f"?{urllib.parse.urlencode(params)}" if params else ""
    return f"http://127.0.0.1:{port}/{qs}"

  def open_in_browser(
    self,
    mode: str = "crm",
    view: str | None = None,
    focus_name: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
  ) -> str:
    with self._lock:
      self._mode = mode
      if focus_name:
        self._focus_target = {"name": focus_name, "lat": lat, "lng": lng, "ts": time.time()}
      self._bump()
    url = self.get_url(mode=mode, view=view)
    webbrowser.open(url)
    return url

  def set_mode(self, mode: str) -> None:
    with self._lock:
      self._mode = mode
      self._bump()

  def set_focus(self, name: str, lat: float | None = None, lng: float | None = None) -> None:
    with self._lock:
      self._focus_target = {"name": name, "lat": lat, "lng": lng, "ts": time.time()}
      self._bump()

  def set_scrape_points(self, points: list[dict]) -> None:
    with self._lock:
      self._scrape_points = list(points)
      self._bump()

  def set_competitor_data(self, center: dict | list | tuple | None, points: list[dict]) -> None:
    norm_center: dict | None = None
    if isinstance(center, dict):
      norm_center = dict(center)
    elif isinstance(center, (list, tuple)) and len(center) >= 2:
      norm_center = {"lat": float(center[0]), "lng": float(center[1])}
    with self._lock:
      self._competitor_center = norm_center
      self._competitor_points = list(points)
      self._bump()

  def set_route_names(self, names: list[str]) -> None:
    with self._lock:
      self._route_names = [n for n in names if n]
      self._bump()

  def pop_search_request(self) -> dict | None:
    try:
      return self._search_queue.get_nowait()
    except queue.Empty:
      return None

  def trigger_background_geocode(self, limit: int = 25) -> None:
    with self._lock:
      if self._geocode_running:
        return
      self._geocode_running = True

    def _worker() -> None:
      try:
        leads = db.get_leads()
        missing = [
          l for l in leads
          if (l.get("lat") is None or l.get("lng") is None) and (l.get("address") or "").strip()
        ][:limit]
        for l in missing:
          lat, lng = geocode_address_cached(str(l.get("address", "")))
          if lat is not None and lng is not None:
            db.update_coordinates(l["business_name"], lat, lng)
            self._bump()
          time.sleep(1.1)
      finally:
        with self._lock:
          self._geocode_running = False

    threading.Thread(target=_worker, daemon=True).start()

  def build_state_payload(self, mode: str | None = None) -> dict:
    with self._lock:
      active_mode = mode or self._mode or "crm"
      focus = dict(self._focus_target) if self._focus_target else None
      scrape_pts = list(self._scrape_points)
      comp_center = dict(self._competitor_center) if self._competitor_center else None
      comp_pts = list(self._competitor_points)
      route_names = list(self._route_names)
      version = self._version
      geocoding = self._geocode_running

    db_leads = db.get_leads()
    features: list[dict] = []
    route_candidates: list[dict] = []
    unlocated_count = 0

    def _add_feature(item: dict, source: str) -> None:
      lat = item.get("lat")
      lng = item.get("lng")
      if lat is None or lng is None:
        return
      try:
        lat_f, lng_f = float(lat), float(lng)
      except (TypeError, ValueError):
        return
      if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
        return

      name = str(item.get("business_name") or item.get("name") or "Unknown").strip()
      score = int(item.get("score", 0) or 0)
      stage = str(item.get("stage") or "New").strip() or "New"
      is_hot = score >= 70
      props = {
        "name": name,
        "source": source,
        "score": score,
        "hot": is_hot,
        "stage": stage,
        "email": str(item.get("email") or ""),
        "phone": str(item.get("phone") or ""),
        "website": str(item.get("website") or ""),
        "address": str(item.get("address") or ""),
        "notes": str(item.get("notes") or item.get("finding") or ""),
        "company": str(item.get("company") or ""),
        "rating": float(item.get("rating") or 0.0),
        "estimated_value": float(item.get("estimated_value") or 0.0),
        "group_name": str(item.get("group_name") or ""),
      }
      features.append({
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lng_f, lat_f]},
        "properties": props,
      })
      if not route_names or name in route_names:
        if source == "crm" and (route_names or stage in _ACTIVE_ROUTE_STAGES):
          route_candidates.append({"name": name, "lat": lat_f, "lng": lng_f, "score": score})

    if active_mode in ("crm", "dashboard", "all", "route"):
      for lead in db_leads:
        if lead.get("lat") is None or lead.get("lng") is None:
          unlocated_count += 1
        else:
          _add_feature(lead, "crm")

    if active_mode in ("scrape", "all"):
      seen_names = {f["properties"]["name"] for f in features}
      for sp in scrape_pts:
        nm = str(sp.get("business_name") or sp.get("name") or "").strip()
        if nm and nm in seen_names:
          continue
        if sp.get("lat") is None or sp.get("lng") is None:
          unlocated_count += 1
        else:
          _add_feature(sp, "scrape")

    if active_mode in ("competitor", "all"):
      for rp in comp_pts:
        if rp.get("lat") is not None and rp.get("lng") is not None:
          _add_feature(rp, "competitor")

    if focus and (focus.get("lat") is None or focus.get("lng") is None):
      for f in features:
        if f["properties"]["name"] == focus.get("name"):
          coords = f["geometry"]["coordinates"]
          focus["lng"] = coords[0]
          focus["lat"] = coords[1]
          break

    ordered_route, route_km = compute_nearest_route(route_candidates[:25])
    route_geojson = {
      "type": "FeatureCollection",
      "features": (
        [{
          "type": "Feature",
          "geometry": {
            "type": "LineString",
            "coordinates": [[p["lng"], p["lat"]] for p in ordered_route],
          },
          "properties": {"distance_km": route_km, "stops": len(ordered_route)},
        }]
        if len(ordered_route) >= 2
        else []
      ),
    }

    return {
      "version": version,
      "mode": active_mode,
      "styles": OPENFREEMAP_STYLES,
      "focus": focus,
      "competitor_center": comp_center,
      "geojson": {"type": "FeatureCollection", "features": features},
      "route": route_geojson,
      "route_stops": [p["name"] for p in ordered_route],
      "route_km": route_km,
      "stats": {
        "total_mapped": len(features),
        "hot_count": sum(1 for f in features if f["properties"]["hot"]),
        "unlocated": unlocated_count,
        "geocoding": geocoding,
      },
    }


map_server = LocalMapServer()
