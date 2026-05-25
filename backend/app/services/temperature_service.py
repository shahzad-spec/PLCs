"""
Temperature service for fetching boiler temperature data from the external API.
"""

import time
import logging
import asyncio
from typing import Dict, Optional, List
import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class TemperatureData:
    def __init__(
        self,
        temp: float,
        timestamp: float,
        min_temp: Optional[float] = None,
        avg_temp: Optional[float] = None,
        max_temp: Optional[float] = None,
        is_alert: bool = False,
        error: Optional[str] = None,
    ):
        self.temp = temp
        self.timestamp = timestamp
        self.min_temp = min_temp
        self.avg_temp = avg_temp
        self.max_temp = max_temp
        self.is_alert = is_alert
        self.error = error

    def to_dict(self) -> dict:
        return {
            "temp": self.temp,
            "timestamp": self.timestamp,
            "min_temp": self.min_temp,
            "avg_temp": self.avg_temp,
            "max_temp": self.max_temp,
            "is_alert": self.is_alert,
            "error": self.error,
        }


class TemperatureService:
    """Service for fetching boiler temperature from the external API."""

    def __init__(self):
        self._base_url = settings.TEMPERATURE_API_URL
        self._alert_threshold = settings.TEMPERATURE_ALERT_THRESHOLD
        self._cache: Dict[str, dict] = {}
        self._cache_ttl: float = 5.0
        self._client = httpx.AsyncClient(timeout=5.0)

    async def _fetch_json(self, path: str, params: Optional[Dict] = None) -> Optional[dict]:
        """Make an async GET request to the temperature API."""
        url = f"{self._base_url}{path}"
        try:
            response = await self._client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.RequestError as e:
            logger.error("Temperature API network error (%s): %s", path, e)
            return None
        except httpx.HTTPStatusError as e:
            logger.error("Temperature API HTTP error (%s): %s", path, e)
            return None
        except Exception as e:
            logger.error("Temperature API unexpected error (%s): %s", path, e)
            return None

    async def get_latest(self) -> TemperatureData:
        """Get the latest temperature reading."""
        cache_key = "latest"
        cached = self._cache.get(cache_key)
        if cached and (time.time() - cached["_fetched"]) < self._cache_ttl:
            return cached["_data"]

        data = await self._fetch_json("/api/temperature/latest")
        if data is not None:
            temp = data.get("temp", 0)
            result = TemperatureData(
                temp=temp,
                timestamp=time.time(),
                is_alert=temp < self._alert_threshold,
            )
            self._cache[cache_key] = {"_data": result, "_fetched": time.time()}
            return result

        if cached:
            return cached["_data"]

        return TemperatureData(
            temp=0,
            timestamp=time.time(),
            error="Failed to fetch temperature data",
        )

    async def get_history(self, limit: int = 50) -> list:
        """Get historical temperature readings."""
        data = await self._fetch_json("/api/temperature/history", {"limit": limit})
        if data is not None:
            raw = data.get("readings", [])
            readings = []
            for r in raw:
                ts = r.get("ts")
                timestamp = ts
                received = r.get("received_at")
                if received:
                    try:
                        from datetime import datetime, timezone
                        dt = datetime.strptime(received, "%Y-%m-%d %H:%M:%S")
                        timestamp = dt.replace(tzinfo=timezone.utc).timestamp()
                    except Exception:
                        pass
                readings.append({
                    "temp": r.get("temp", 0),
                    "timestamp": timestamp,
                    "fault": r.get("fault", 0),
                })
            return readings
        return []

    async def get_stats(self, minutes: int = 60) -> dict:
        """Get temperature statistics for the given time window."""
        data = await self._fetch_json("/api/temperature/stats", {"minutes": minutes})
        if data is not None:
            return data
        return {}

    async def get_dashboard_data(self) -> dict:
        """Get combined temperature data for the dashboard."""
        latest, stats, history = await asyncio.gather(
            self.get_latest(),
            self.get_stats(minutes=60),
            self.get_history(limit=24)
        )

        return {
            "latest": latest.to_dict(),
            "stats": {
                "min_temp": stats.get("min_temp"),
                "avg_temp": stats.get("avg_temp"),
                "max_temp": stats.get("max_temp"),
                "alert_threshold": self._alert_threshold,
            },
            "history": history,
        }

    async def close(self):
        await self._client.aclose()


_temperature_service: Optional[TemperatureService] = None


def get_temperature_service() -> TemperatureService:
    global _temperature_service
    if _temperature_service is None:
        _temperature_service = TemperatureService()
    return _temperature_service
