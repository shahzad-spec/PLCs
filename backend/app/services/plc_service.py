"""
PLC Service for Modbus TCP communication with industrial PLCs.
Reads input status from PLC memory word %MW0 only.
%MW1 (output register) is reserved for future use.
"""

import asyncio
import time
import logging
import threading
from typing import Dict, List, Optional

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from app.config import settings

logger = logging.getLogger(__name__)

INPUT_BITS_PER_REGISTER = 16


class PLCConfig:
    def __init__(self, name: str, host: str, port: int = 502):
        self.name = name
        self.host = host
        self.port = port
        self.connection_string = f"{host}:{port}"


class PLCInputStatus:
    def __init__(self, bit_position: int, is_on: bool, description: str = "", is_alarm: bool = False):
        self.bit_position = bit_position
        self.is_on = is_on
        self.description = description
        self.is_alarm = is_alarm

    def to_dict(self) -> dict:
        return {
            "bit_position": self.bit_position,
            "is_on": self.is_on,
            "description": self.description,
            "label": f"I0.{self.bit_position}",
            "is_alarm": self.is_alarm,
        }


class PLCData:
    def __init__(self, plc_name: str, timestamp: float):
        self.plc_name = plc_name
        self.timestamp = timestamp
        self.inputs: List[PLCInputStatus] = []
        self.input_register_value: int = 0
        self.connection_status = "connected"
        self.error_message: Optional[str] = None
        self.temp_pv: Optional[float] = None
        self.temp_sv: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "plc_name": self.plc_name,
            "timestamp": self.timestamp,
            "inputs": [inp.to_dict() for inp in self.inputs],
            "input_register_value": self.input_register_value,
            "connection_status": self.connection_status,
            "error_message": self.error_message,
            "total_inputs_on": sum(1 for inp in self.inputs if inp.is_on),
            "total_inputs": max(len(self.inputs), INPUT_BITS_PER_REGISTER),
            "temp_pv": self.temp_pv,
            "temp_sv": self.temp_sv,
        }


class PLCService:

    PLC1_CONFIG = PLCConfig(
        "PLC 1 - Thermal Boiler",
        settings.PLC1_HOST,
        settings.PLC_PORT,
    )
    PLC2_CONFIG = PLCConfig(
        "PLC 2 - Chiller System",
        settings.PLC2_HOST,
        settings.PLC_PORT,
    )

    PLC1_ALARM_BITS = {6, 9}

    PLC1_INPUT_DESCRIPTIONS = [
        "Thermal boiler pumps running",
        "Thermal boiler blower fan running",
        "Thermal boiler burner running",
        "No fault/lockout/fluid error/gas leak",
        "Spinner cleaning oven cycle started",
        "Spinner cleaning oven no post burner fault",
        "Extra low water alarm",
        "Water pump running (tank filling)",
        "Steam production / burner ON",
        "Burner lockout alarm",
        "",
        "",
        "",
        "",
        "",
        "",
    ]

    PLC2_INPUT_DESCRIPTIONS = [
        "Chiller supply water pump is on",
        "Chiller main distribution water pump is on",
        "Chiller side distribution water pump is on",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
    ]

    def __init__(self):
        self._clients: Dict[str, ModbusTcpClient] = {}
        self._last_data: Dict[str, PLCData] = {}
        self._connection_failures: Dict[str, int] = {}
        self._max_failures_before_reset = 3
        self._cache_ttl: float = 2.0
        self._lock = threading.Lock()

    def _get_client(self, config: PLCConfig) -> ModbusTcpClient:
        failures = self._connection_failures.get(config.name, 0)
        if failures >= self._max_failures_before_reset:
            old_client = self._clients.pop(config.name, None)
            if old_client:
                try:
                    if old_client.connected:
                        old_client.close()
                except Exception:
                    pass
            self._connection_failures[config.name] = 0
            logger.info(
                "Reset client for %s after %d failures",
                config.name,
                failures,
            )

        if config.name not in self._clients:
            client = ModbusTcpClient(
                host=config.host,
                port=config.port,
                timeout=settings.MODBUS_TIMEOUT,
                retries=settings.MODBUS_RETRIES,
            )
            self._clients[config.name] = client
        return self._clients[config.name]

    async def _async_connect(self, client: ModbusTcpClient) -> bool:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, client.connect)

    async def read_plc_data(
        self, config: PLCConfig, input_descriptions: List[str], alarm_bits: set = None
    ) -> PLCData:
        timestamp = time.time()
        data = PLCData(config.name, timestamp)
        client = self._get_client(config)

        try:
            if not client.connected:
                connected = await self._async_connect(client)
                if not connected:
                    data.connection_status = "disconnected"
                    data.error_message = (
                        f"Failed to connect to {config.connection_string}"
                    )
                    data.input_register_value = 0
                    logger.warning(
                        "Failed to connect to %s at %s",
                        config.name,
                        config.connection_string,
                    )
                    self._populate_disconnected_inputs(data, input_descriptions, alarm_bits)
                    self._connection_failures[config.name] = (
                        self._connection_failures.get(config.name, 0) + 1
                    )
                    self._last_data[config.name] = data
                    return data

            data.connection_status = "connected"
            logger.info(
                "Connected to %s at %s", config.name, config.connection_string
            )

            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                lambda: client.read_holding_registers(
                    address=settings.INPUT_REGISTER_ADDRESS,
                    count=settings.INPUT_REGISTER_COUNT,
                    slave=settings.MODBUS_SLAVE_ID,
                ),
            )

            if result.isError():
                data.connection_status = "error"
                data.error_message = f"Error reading registers: {result}"
                data.input_register_value = 0
                logger.error("Error reading from %s: %s", config.name, result)
                self._populate_disconnected_inputs(data, input_descriptions, alarm_bits)
                self._connection_failures[config.name] = (
                    self._connection_failures.get(config.name, 0) + 1
                )
                self._last_data[config.name] = data
                return data

            register_value = result.registers[0]
            data.input_register_value = register_value

            logger.info(
                "%s - MW0: 0x%04X = %d",
                config.name,
                register_value,
                register_value,
            )

            for bit in range(INPUT_BITS_PER_REGISTER):
                is_on = bool((register_value >> bit) & 1)
                description = (
                    input_descriptions[bit]
                    if bit < len(input_descriptions)
                    else ""
                )
                is_alarm = (alarm_bits or set()) and bit in alarm_bits
                data.inputs.append(PLCInputStatus(bit, is_on, description, is_alarm))

            self._connection_failures[config.name] = 0

            if config.name == self.PLC1_CONFIG.name:
                try:
                    temp_result = await loop.run_in_executor(
                        None,
                        lambda: client.read_holding_registers(
                            address=settings.TEMP_REGISTER_ADDRESS,
                            count=settings.TEMP_REGISTER_COUNT,
                            slave=settings.TEMP_REGISTER_SLAVE_ID,
                        ),
                    )
                    if not temp_result.isError():
                        data.temp_pv = temp_result.registers[0] / 10.0
                        data.temp_sv = temp_result.registers[1] / 10.0
                        logger.info(
                            "%s - Steam boiler temp PV: %.1f C, SV: %.1f C",
                            config.name,
                            data.temp_pv,
                            data.temp_sv,
                        )
                    else:
                        logger.warning(
                            "Error reading steam boiler temp from %s: %s",
                            config.name,
                            temp_result,
                        )
                except Exception as e:
                    logger.warning(
                        "Exception reading steam boiler temp from %s: %s",
                        config.name,
                        e,
                    )

            logger.info(
                "%s - Total inputs ON: %d/%d",
                config.name,
                data.to_dict()["total_inputs_on"],
                INPUT_BITS_PER_REGISTER,
            )

        except ModbusException as e:
            data.connection_status = "error"
            data.error_message = f"Modbus error: {str(e)}"
            data.input_register_value = 0
            self._populate_disconnected_inputs(data, input_descriptions, alarm_bits)
            self._connection_failures[config.name] = (
                self._connection_failures.get(config.name, 0) + 1
            )
            logger.error("Modbus error for %s: %s", config.name, e)
        except Exception as e:
            data.connection_status = "error"
            data.error_message = f"Unexpected error: {str(e)}"
            data.input_register_value = 0
            self._populate_disconnected_inputs(data, input_descriptions, alarm_bits)
            self._connection_failures[config.name] = (
                self._connection_failures.get(config.name, 0) + 1
            )
            logger.error("Unexpected error for %s: %s", config.name, e)

        self._last_data[config.name] = data
        return data

    def _populate_disconnected_inputs(
        self, data: PLCData, descriptions: List[str], alarm_bits: set = None
    ) -> None:
        for bit in range(INPUT_BITS_PER_REGISTER):
            description = descriptions[bit] if bit < len(descriptions) else ""
            is_alarm = (alarm_bits or set()) and bit in alarm_bits
            data.inputs.append(PLCInputStatus(bit, False, description, is_alarm))

    async def get_plc1_data(self) -> PLCData:
        cached = self._last_data.get(self.PLC1_CONFIG.name)
        if (
            cached
            and cached.connection_status == "connected"
            and (time.time() - cached.timestamp) < self._cache_ttl
        ):
            return cached
        return await self.read_plc_data(
            self.PLC1_CONFIG, self.PLC1_INPUT_DESCRIPTIONS, self.PLC1_ALARM_BITS
        )

    async def get_plc2_data(self) -> PLCData:
        cached = self._last_data.get(self.PLC2_CONFIG.name)
        if (
            cached
            and cached.connection_status == "connected"
            and (time.time() - cached.timestamp) < self._cache_ttl
        ):
            return cached
        return await self.read_plc_data(
            self.PLC2_CONFIG, self.PLC2_INPUT_DESCRIPTIONS
        )

    async def get_all_plc_data(self) -> Dict[str, dict]:
        tasks = [self.get_plc1_data(), self.get_plc2_data()]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        plc_data = {}
        for i, result in enumerate(results):
            config = [self.PLC1_CONFIG, self.PLC2_CONFIG][i]
            if isinstance(result, Exception):
                plc_data[config.name] = {
                    "plc_name": config.name,
                    "timestamp": 0,
                    "connection_status": "error",
                    "error_message": str(result),
                    "inputs": [],
                    "input_register_value": 0,
                    "total_inputs_on": 0,
                    "total_inputs": settings.INPUT_BIT_COUNT,
                }
            else:
                plc_data[config.name] = result.to_dict()

        return plc_data

    def get_last_data(self, plc_name: str) -> Optional[dict]:
        if plc_name in self._last_data:
            return self._last_data[plc_name].to_dict()
        return None

    def close_all(self):
        for name, client in self._clients.items():
            try:
                if client.connected:
                    client.close()
                    logger.info("Closed connection to %s", name)
            except Exception as e:
                logger.error("Error closing connection to %s: %s", name, e)
        self._clients.clear()


_plc_service: Optional[PLCService] = None
_service_lock = threading.Lock()


def get_plc_service() -> PLCService:
    global _plc_service
    if _plc_service is None:
        with _service_lock:
            if _plc_service is None:
                _plc_service = PLCService()
    return _plc_service
