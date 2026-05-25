import logging
from typing import Dict, Any, List

from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

from app.config import settings

logger = logging.getLogger(__name__)


class InfluxDBService:
    def __init__(self):
        self.url = settings.INFLUXDB_URL
        self.org = settings.INFLUXDB_ORG
        self.bucket = settings.INFLUXDB_BUCKET
        self.username = settings.INFLUXDB_USERNAME
        self.password = settings.INFLUXDB_PASSWORD

        try:
            self.client = InfluxDBClient(
                url=self.url,
                username=self.username,
                password=self.password,
                org=self.org,
            )
            self.write_api = self.client.write_api(write_options=SYNCHRONOUS)
            self._ensure_bucket_exists()
            logger.info("Connected to InfluxDB at %s", self.url)
        except Exception as e:
            logger.error("Failed to initialize InfluxDB client: %s", e)
            self.client = None
            self.write_api = None

    def _ensure_bucket_exists(self):
        if not self.client:
            return

        try:
            buckets_api = self.client.buckets_api()
            bucket = buckets_api.find_bucket_by_name(self.bucket)
            if not bucket:
                logger.info("Bucket '%s' not found. Creating it...", self.bucket)
                # Find org id
                orgs_api = self.client.organizations_api()
                orgs = orgs_api.find_organizations(org=self.org)
                if orgs:
                    org_id = orgs[0].id
                    buckets_api.create_bucket(bucket_name=self.bucket, org_id=org_id)
                    logger.info("Bucket '%s' created successfully.", self.bucket)
                else:
                    logger.error("Organization '%s' not found.", self.org)
        except Exception as e:
            logger.error("Error ensuring bucket exists: %s", e)

    def write_plc_data(self, data: Dict[str, Any]):
        """Write PLC status data to InfluxDB."""
        if not self.write_api:
            return

        try:
            plc_name = data.get("plc_name", "Unknown PLC")
            timestamp = data.get("timestamp", 0)

            # Create a point for the PLC overall status
            point = Point("plc_status") \
                .tag("plc_name", plc_name) \
                .field("connection_status", data.get("connection_status", "unknown")) \
                .field("input_register_value", data.get("input_register_value", 0)) \
                .field("total_inputs_on", data.get("total_inputs_on", 0))

            if timestamp:
                point = point.time(int(timestamp * 1e9), WritePrecision.NS)
                
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)

            # Write individual input statuses
            inputs = data.get("inputs", [])
            for inp in inputs:
                bit_pos = inp.get("bit_position", 0)
                is_on = inp.get("is_on", False)
                desc = inp.get("description", "")
                
                input_point = Point("plc_input") \
                    .tag("plc_name", plc_name) \
                    .tag("bit_position", str(bit_pos)) \
                    .tag("description", desc) \
                    .field("is_on", int(is_on))

                if timestamp:
                    input_point = input_point.time(int(timestamp * 1e9), WritePrecision.NS)

                self.write_api.write(bucket=self.bucket, org=self.org, record=input_point)

            if data.get("temp_pv") is not None:
                temp_point = Point("steam_boiler_temp") \
                    .tag("plc_name", plc_name) \
                    .field("temp_pv", float(data["temp_pv"])) \
                    .field("temp_sv", float(data["temp_sv"]))

                if timestamp:
                    temp_point = temp_point.time(int(timestamp * 1e9), WritePrecision.NS)

                self.write_api.write(bucket=self.bucket, org=self.org, record=temp_point)
                
        except Exception as e:
            logger.error("Error writing PLC data to InfluxDB: %s", e)

    def write_temperature_data(self, data: Dict[str, Any]):
        """Write temperature data to InfluxDB."""
        if not self.write_api:
            return

        try:
            timestamp = data.get("timestamp", 0)
            
            point = Point("temperature") \
                .tag("sensor", "boiler") \
                .field("temp", float(data.get("temp", 0))) \
                .field("is_alert", int(data.get("is_alert", False)))

            if "min_temp" in data and data["min_temp"] is not None:
                point = point.field("min_temp", float(data["min_temp"]))
            if "max_temp" in data and data["max_temp"] is not None:
                point = point.field("max_temp", float(data["max_temp"]))
            if "avg_temp" in data and data["avg_temp"] is not None:
                point = point.field("avg_temp", float(data["avg_temp"]))

            if timestamp:
                point = point.time(int(timestamp * 1e9), WritePrecision.NS)

            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as e:
            logger.error("Error writing temperature data to InfluxDB: %s", e)

    def close(self):
        if self.client:
            self.client.close()


_influxdb_service = None

def get_influxdb_service() -> InfluxDBService:
    global _influxdb_service
    if _influxdb_service is None:
        _influxdb_service = InfluxDBService()
    return _influxdb_service
