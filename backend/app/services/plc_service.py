"""
PLC Service for Modbus TCP communication with industrial PLCs.
Handles reading input status from PLC memory words.
"""

import asyncio
from typing import Dict, List, Optional
from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException
import logging

logger = logging.getLogger(__name__)


class PLCConfig:
    """Configuration for a PLC connection."""

    def __init__(self, name: str, host: str, port: int = 502):
        self.name = name
        self.host = host
        self.port = port
        self.connection_string = f"{host}:{port}"


class PLCInputStatus:
    """Represents the status of a single PLC input."""

    def __init__(self, address: int, is_on: bool, description: str = ""):
        self.address = address
        self.is_on = is_on
        self.description = description

    def to_dict(self) -> dict:
        return {
            "address": self.address,
            "is_on": self.is_on,
            "description": self.description,
            "label": f"I{self.address // 16}.{self.address % 16}"
        }


class PLCData:
    """Represents all data read from a PLC."""

    def __init__(self, plc_name: str, timestamp: float):
        self.plc_name = plc_name
        self.timestamp = timestamp
        self.inputs: List[PLCInputStatus] = []
        self.holding_registers: Dict[int, int] = {}
        self.connection_status = "connected"
        self.error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "plc_name": self.plc_name,
            "timestamp": self.timestamp,
            "inputs": [inp.to_dict() for inp in self.inputs],
            "holding_registers": self.holding_registers,
            "connection_status": self.connection_status,
            "error_message": self.error_message,
            "total_inputs_on": sum(1 for inp in self.inputs if inp.is_on),
            "total_inputs": len(self.inputs)
        }


class PLCService:
    """Service for communicating with PLCs via Modbus TCP."""

    # PLC configurations
    PLC1_CONFIG = PLCConfig("PLC 1 - Thermal Boiler", "10.130.40.10", 502)
    PLC2_CONFIG = PLCConfig("PLC 2 - Chiller System", "10.130.40.20", 502)

    # Input descriptions for PLC 1 (Thermal Boiler)
    PLC1_INPUT_DESCRIPTIONS = [
        "Thermal boiler pumps running",           # I0.0
        "Thermal boiler blower fan running",      # I0.1
        "Thermal boiler burner running",          # I0.2
        "No fault/lockout/fluid error/gas leak",  # I0.3 (0 = no fault)
        "Spinner cleaning oven cycle started",    # I0.4
        "Spinner cleaning oven no post burner fault", # I0.5
        "", "", "", "", "", "", "", "", "", "",  # I0.6 - I0.15
        "", "", "", "", "", "", "", "",          # I0.16 - I0.23
    ]

    # Input descriptions for PLC 2 (Chiller System)
    PLC2_INPUT_DESCRIPTIONS = [
        "Chiller supply water pump is on",        # I0.0
        "Chiller main distribution water pump is on",  # I0.1
        "Chiller side distribution water pump is on",  # I0.2
        "", "", "", "", "", "", "", "", "", "", "", "", "", "",  # I0.3 - I0.15
        "", "", "", "", "", "", "", "",          # I0.16 - I0.23
    ]

    def __init__(self):
        self._clients: Dict[str, ModbusTcpClient] = {}
        self._last_data: Dict[str, PLCData] = {}

    def _get_client(self, config: PLCConfig) -> ModbusTcpClient:
        """Get or create a Modbus client for a PLC."""
        if config.name not in self._clients:
            client = ModbusTcpClient(
                host=config.host,
                port=config.port,
                timeout=5.0,
                retries=3
            )
            self._clients[config.name] = client
        return self._clients[config.name]

    async def read_plc_data(self, config: PLCConfig, input_descriptions: List[str]) -> PLCData:
        """Read data from a PLC."""
        import time
        timestamp = time.time()

        data = PLCData(config.name, timestamp)
        client = self._get_client(config)

        try:
            # Connect to PLC
            if not client.connected:
                await asyncio.sleep(0.1)  # Small delay before connection
                client.connect()

            if not client.connected:
                data.connection_status = "disconnected"
                data.error_message = f"Failed to connect to {config.connection_string}"
                logger.warning(f"Failed to connect to {config.name} at {config.connection_string}")
                return data

            data.connection_status = "connected"
            logger.info(f"Connected to {config.name} at {config.connection_string}")

            # Read holding registers (MW0 and MW1 for inputs)
            # Each holding register contains 16 bits (16 inputs)
            result = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: client.read_holding_registers(address=0, count=2, slave=1)
            )

            if result.isError():
                data.connection_status = "error"
                data.error_message = f"Error reading registers: {result}"
                logger.error(f"Error reading from {config.name}: {result}")
                return data

            # Parse the registers
            registers = result.registers
            data.holding_registers[0] = registers[0] if len(registers) > 0 else 0
            data.holding_registers[1] = registers[1] if len(registers) > 1 else 0

            logger.info(f"{config.name} - MW0: 0x{registers[0]:04X} = {registers[0]}, MW1: 0x{registers[1]:04X} = {registers[1]}")

            # Extract individual input status from registers
            # MW0 contains inputs 0-15, MW1 contains inputs 16-23
            for bit in range(24):
                if bit < 16:
                    register_value = registers[0] if len(registers) > 0 else 0
                    is_on = bool((register_value >> bit) & 1)
                else:
                    register_value = registers[1] if len(registers) > 1 else 0
                    is_on = bool((register_value >> (bit - 16)) & 1)

                description = input_descriptions[bit] if bit < len(input_descriptions) else ""
                input_status = PLCInputStatus(bit, is_on, description)
                data.inputs.append(input_status)

            logger.info(f"{config.name} - Total inputs ON: {data.to_dict()['total_inputs_on']}/24")

        except ModbusException as e:
            data.connection_status = "error"
            data.error_message = f"Modbus error: {str(e)}"
            logger.error(f"Modbus error for {config.name}: {e}")
        except Exception as e:
            data.connection_status = "error"
            data.error_message = f"Unexpected error: {str(e)}"
            logger.error(f"Unexpected error for {config.name}: {e}")
        finally:
            # Keep connection open for reuse (don't close)
            pass

        self._last_data[config.name] = data
        return data

    async def get_plc1_data(self) -> PLCData:
        """Read data from PLC 1 (Thermal Boiler)."""
        return await self.read_plc_data(self.PLC1_CONFIG, self.PLC1_INPUT_DESCRIPTIONS)

    async def get_plc2_data(self) -> PLCData:
        """Read data from PLC 2 (Chiller System)."""
        return await self.read_plc_data(self.PLC2_CONFIG, self.PLC2_INPUT_DESCRIPTIONS)

    async def get_all_plc_data(self) -> Dict[str, dict]:
        """Read data from all PLCs concurrently."""
        tasks = [
            self.get_plc1_data(),
            self.get_plc2_data()
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        plc_data = {}
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                config = [self.PLC1_CONFIG, self.PLC2_CONFIG][i]
                plc_data[config.name] = {
                    "plc_name": config.name,
                    "timestamp": 0,
                    "connection_status": "error",
                    "error_message": str(result),
                    "inputs": [],
                    "holding_registers": {},
                    "total_inputs_on": 0,
                    "total_inputs": 0
                }
            else:
                data = result
                plc_data[data.plc_name] = data.to_dict()

        return plc_data

    def get_last_data(self, plc_name: str) -> Optional[dict]:
        """Get the last successfully read data for a PLC."""
        if plc_name in self._last_data:
            return self._last_data[plc_name].to_dict()
        return None

    def close_all(self):
        """Close all PLC connections."""
        for client in self._clients.values():
            try:
                client.close()
            except Exception as e:
                logger.error(f"Error closing connection: {e}")
        self._clients.clear()


# Global service instance
_plc_service: Optional[PLCService] = None


def get_plc_service() -> PLCService:
    """Get the global PLC service instance."""
    global _plc_service
    if _plc_service is None:
        _plc_service = PLCService()
    return _plc_service
