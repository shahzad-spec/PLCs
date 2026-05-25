from influxdb_client import InfluxDBClient
from app.config import settings

def main():
    print(f"Connecting to InfluxDB at {settings.INFLUXDB_URL}")
    client = InfluxDBClient(
        url=settings.INFLUXDB_URL,
        username=settings.INFLUXDB_USERNAME,
        password=settings.INFLUXDB_PASSWORD,
        org=settings.INFLUXDB_ORG,
    )
    
    query_api = client.query_api()
    
    # Query PLC Status
    query = f'''
    from(bucket:"{settings.INFLUXDB_BUCKET}")
    |> range(start: -1h)
    |> filter(fn: (r) => r._measurement == "plc_status")
    |> last()
    '''
    
    print("\n--- Latest PLC Status ---")
    tables = query_api.query(query, org=settings.INFLUXDB_ORG)
    for table in tables:
        for record in table.records:
            print(f"[{record.get_time()}] PLC: {record.values.get('plc_name')} - {record.get_field()}: {record.get_value()}")

    # Query Temperature
    query_temp = f'''
    from(bucket:"{settings.INFLUXDB_BUCKET}")
    |> range(start: -1h)
    |> filter(fn: (r) => r._measurement == "temperature")
    |> last()
    '''
    
    print("\n--- Latest Temperature ---")
    tables = query_api.query(query_temp, org=settings.INFLUXDB_ORG)
    for table in tables:
        for record in table.records:
            print(f"[{record.get_time()}] Sensor: {record.values.get('sensor')} - {record.get_field()}: {record.get_value()}")
            
    client.close()

if __name__ == "__main__":
    main()
