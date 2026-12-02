"""Servicio asíncrono de integración con TomTom Maps, Routing, Traffic y Search API."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TOMTOM_BASE_URL = "https://api.tomtom.com"

INCIDENT_CATEGORIES: dict[int, str] = {
    1: "Accidente",
    2: "Niebla",
    3: "Condición peligrosa",
    4: "Lluvia",
    5: "Hielo",
    6: "Congestión",
    7: "Carril cerrado",
    8: "Vía cerrada",
    9: "Obras en la vía",
    10: "Viento",
    11: "Inundación",
    14: "Vehículo averiado",
}

POI_CATEGORY_MAP: dict[str, tuple[str, ...]] = {
    "hospital": ("7321",),
    "policia": ("7322",),
    "police": ("7322",),
    "fuel": ("7311",),
    "grifo": ("7311",),
    "repair": ("7310",),
    "taller": ("7310",),
    "all": ("7321", "7322", "7311", "7310"),
}


class TomTomService:
    """Cliente TomTom con caché TTL en memoria y degradación segura si no hay API key."""

    def __init__(self, api_key: str | None = None) -> None:
        self._explicit_key = api_key
        self._cache: dict[str, tuple[float, Any]] = {}

    @property
    def api_key(self) -> str:
        if self._explicit_key is not None:
            return self._explicit_key.strip()
        env_key = os.getenv("TOMTOM_API_KEY", "").strip()
        if env_key:
            return env_key
        return (settings.TOMTOM_API_KEY or "").strip()

    def is_configured(self) -> bool:
        key = self.api_key
        return bool(key) and key != "TU_CLAVE_TOMTOM_AQUI"

    def _get_cached(self, cache_key: str) -> Any | None:
        entry = self._cache.get(cache_key)
        if not entry:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._cache.pop(cache_key, None)
            return None
        return value

    def _set_cached(self, cache_key: str, value: Any, ttl_seconds: int) -> Any:
        self._cache[cache_key] = (time.monotonic() + ttl_seconds, value)
        return value

    async def _get_json(self, url: str, params: dict[str, Any], timeout: float = 6.0) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    url,
                    params=params,
                    headers={"Accept": "application/json"},
                )
            if response.status_code != 200:
                logger.warning("TomTom HTTP %s en %s", response.status_code, url)
                return None
            return response.json()
        except Exception as exc:
            logger.warning("TomTom error de conexión en %s: %s", url, exc.__class__.__name__)
            return None

    async def reverse_geocode(self, lat: float, lon: float) -> dict[str, Any] | None:
        """Convierte coordenadas (lat, lon) en una dirección legible."""
        if not self.is_configured():
            return None

        cache_key = f"geocode:{round(lat, 4)}:{round(lon, 4)}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        data = await self._get_json(
            f"{TOMTOM_BASE_URL}/search/2/reverseGeocode/{lat},{lon}.json",
            {"key": self.api_key, "language": "es-419"},
        )
        if not data:
            return None

        addresses = data.get("addresses") or []
        if not addresses:
            return None

        address = addresses[0].get("address") or {}
        result = {
            "formatted": address.get("freeformAddress", ""),
            "street": address.get("streetName", ""),
            "district": address.get("municipalitySubdivision", ""),
            "city": address.get("municipality", "Arequipa"),
            "country": address.get("country", "Perú"),
            "source": "TomTom Reverse Geocode API",
        }
        return self._set_cached(cache_key, result, ttl_seconds=7 * 24 * 3600)

    async def calculate_route(
        self,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
        route_type: str = "fastest",
    ) -> dict[str, Any] | None:
        """Calcula la ruta óptima considerando tráfico en tiempo real y ETA."""
        if not self.is_configured():
            return None

        safe_route_type = route_type if route_type in {"fastest", "shortest", "eco"} else "fastest"
        cache_key = (
            f"route:{round(origin_lat, 4)}:{round(origin_lon, 4)}:"
            f"{round(dest_lat, 4)}:{round(dest_lon, 4)}:{safe_route_type}"
        )
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        params = {
            "key": self.api_key,
            "travelMode": "car",
            "routeType": safe_route_type,
        }
        if safe_route_type == "fastest":
            params["traffic"] = "true"
            params["computeTravelTimeFor"] = "all"

        data = await self._get_json(
            f"{TOMTOM_BASE_URL}/routing/1/calculateRoute/{origin_lat},{origin_lon}:{dest_lat},{dest_lon}/json",
            params,
            timeout=8.0,
        )
        if not data:
            return None

        routes = data.get("routes") or []
        if not routes:
            return None

        route = routes[0]
        summary = route.get("summary") or {}
        legs = route.get("legs") or []
        raw_points = legs[0].get("points", []) if legs else []
        coordinates = [
            [p["latitude"], p["longitude"]]
            for p in raw_points
            if "latitude" in p and "longitude" in p
        ]

        result = {
            "distance_meters": int(summary.get("lengthInMeters", 0)),
            "duration_seconds": int(summary.get("travelTimeInSeconds", 0)),
            "traffic_delay_seconds": int(summary.get("trafficDelayInSeconds", 0)),
            "eta": summary.get("arrivalTime"),
            "coordinates": coordinates,
            "source": "TomTom Routing API",
        }
        return self._set_cached(cache_key, result, ttl_seconds=120)

    async def flow_segment(self, lat: float, lon: float) -> dict[str, Any] | None:
        """Consulta velocidad actual, velocidad libre y cierres en un punto vial."""
        if not self.is_configured():
            return None

        cache_key = f"flow:{round(lat, 4)}:{round(lon, 4)}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        data = await self._get_json(
            f"{TOMTOM_BASE_URL}/traffic/services/4/flowSegmentData/relative0/10/json",
            {
                "key": self.api_key,
                "point": f"{lat},{lon}",
                "unit": "KMPH",
            },
        )
        if not data or not data.get("flowSegmentData"):
            return None

        flow = data["flowSegmentData"]
        result = {
            "current_speed_kmh": flow.get("currentSpeed"),
            "free_flow_speed_kmh": flow.get("freeFlowSpeed"),
            "current_travel_time_sec": flow.get("currentTravelTime"),
            "free_flow_travel_time_sec": flow.get("freeFlowTravelTime"),
            "confidence": flow.get("confidence", 0),
            "road_closure": bool(flow.get("roadClosure", False)),
            "source": "TomTom Traffic Flow API",
        }
        return self._set_cached(cache_key, result, ttl_seconds=60)

    async def traffic_incidents(self, bbox: str = "-71.6900,-16.5200,-71.3950,-16.2450") -> list[dict[str, Any]] | None:
        """Obtiene incidentes de tránsito y cierres vigentes en Arequipa Metropolitana."""
        if not self.is_configured():
            return None

        cache_key = f"incidents:{bbox}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        data = await self._get_json(
            f"{TOMTOM_BASE_URL}/traffic/services/5/incidentDetails",
            {
                "key": self.api_key,
                "bbox": bbox,
                "language": "es-ES",
                "timeValidityFilter": "present",
                "fields": "{incidents{type,geometry{type,coordinates},properties{id,iconCategory,events{description},from,to,endTime}}}",
            },
            timeout=8.0,
        )
        if not data or not isinstance(data.get("incidents"), list):
            return None

        items: list[dict[str, Any]] = []
        for incident in data["incidents"]:
            geometry = incident.get("geometry") or {}
            properties = incident.get("properties") or {}
            coords = geometry.get("coordinates")
            geom_type = geometry.get("type")
            if geom_type not in {"LineString", "Point"} or not coords:
                continue
            category = int(properties.get("iconCategory") or 0)
            events = properties.get("events") or []
            items.append({
                "id": str(properties.get("id") or ""),
                "kind": "closure" if category in {7, 8} else "incident",
                "category": INCIDENT_CATEGORIES.get(category, "Incidente"),
                "description": events[0].get("description") if events else None,
                "from": properties.get("from"),
                "to": properties.get("to"),
                "end_time": properties.get("endTime"),
                "geometry": {"type": geom_type, "coordinates": coords},
            })

        return self._set_cached(cache_key, items, ttl_seconds=60)

    async def search_emergency_pois(
        self,
        lat: float,
        lon: float,
        poi_type: str = "all",
        radius: int = 5000,
        limit: int = 10,
    ) -> list[dict[str, Any]] | None:
        """Busca hospitales, comisarías, estaciones de servicio y talleres vía TomTom Search API."""
        if not self.is_configured():
            return None

        normalized_type = (poi_type or "all").strip().lower()
        categories = POI_CATEGORY_MAP.get(normalized_type, POI_CATEGORY_MAP["all"])
        cache_key = f"pois:{round(lat, 3)}:{round(lon, 3)}:{normalized_type}:{radius}:{limit}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        results: list[dict[str, Any]] = []
        answered = False
        per_cat_limit = max(1, min(limit, 15))

        for cat in categories:
            data = await self._get_json(
                f"{TOMTOM_BASE_URL}/search/2/categorySearch/.json",
                {
                    "key": self.api_key,
                    "categorySet": cat,
                    "lat": lat,
                    "lon": lon,
                    "radius": radius,
                    "limit": per_cat_limit,
                    "language": "es-419",
                },
            )
            if not data:
                continue
            answered = True
            for item in data.get("results") or []:
                pos = item.get("position") or {}
                if "lat" not in pos or "lon" not in pos:
                    continue
                poi = item.get("poi") or {}
                address = item.get("address") or {}
                poi_cats = poi.get("categories") or []
                results.append({
                    "id": item.get("id", ""),
                    "name": poi.get("name", "Punto de auxilio"),
                    "category": poi_cats[0] if poi_cats else cat,
                    "phone": poi.get("phone"),
                    "distance_meters": int(round(item.get("dist", 0))),
                    "address": address.get("freeformAddress", ""),
                    "lat": float(pos["lat"]),
                    "lng": float(pos["lon"]),
                    "source": "TomTom Search POI API",
                })

        if not answered:
            return None

        results.sort(key=lambda item: item["distance_meters"])
        trimmed = results[:limit]
        return self._set_cached(cache_key, trimmed, ttl_seconds=3600)


tomtom_service = TomTomService()
