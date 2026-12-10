import json
import paho.mqtt.client as mqtt

from app import app
from database import db, Device, SensorData, Alert


MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_TOPIC = "supply-chain/sensors"


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT Broker")
        client.subscribe(MQTT_TOPIC)
        print(f"Subscribed to topic: {MQTT_TOPIC}")
    else:
        print(f"MQTT connection failed with code: {rc}")


def on_message(client, userdata, msg):
    try:
        # Convert MQTT message to JSON
        data = json.loads(msg.payload.decode())

        print("\nNew IoT message received")
        print(f"Topic: {msg.topic}")
        print(f"Data: {data}")

        # Get device ID from message
        device_code = data.get("device_id")

        if not device_code:
            print("Error: device_id is missing")
            return

        # Find device in database
        with app.app_context():

            device = Device.query.filter_by(
                device_id=device_code
            ).first()

            if not device:
                print(f"Error: Device '{device_code}' not found")
                return

            # Create sensor data
            sensor_data = SensorData(
                device_id=device.id,
                temperature=data.get("temperature"),
                humidity=data.get("humidity"),
                latitude=data.get("latitude"),
                longitude=data.get("longitude")
            )

            db.session.add(sensor_data)

            # Update device status
            device.status = "online"

            # Check temperature
            temperature = data.get("temperature")

            alert_created = False

            if temperature is not None and temperature > 8:

                alert = Alert(
                    device_id=device.id,
                    alert_type="HIGH_TEMPERATURE",
                    message="Temperature is above the allowed limit",
                    value=temperature,
                    status="active"
                )

                db.session.add(alert)

                alert_created = True

            db.session.commit()

            print("Sensor data saved successfully")

            if alert_created:
                print("⚠️ HIGH TEMPERATURE ALERT CREATED")


client = mqtt.Client()

client.on_connect = on_connect
client.on_message = on_message

print("Connecting to MQTT Broker...")

client.connect(MQTT_BROKER, MQTT_PORT, 60)

client.loop_forever()