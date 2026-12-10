
import json
import ssl
import paho.mqtt.client as mqtt

from database import db
from models import Device, SensorData, Shipment


def start_mqtt(app):

    broker = app.config.get("MQTT_BROKER")

    if not broker:
        print("MQTT is disabled. No broker configured.")
        return None

    port = int(app.config.get("MQTT_PORT", 8883))

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="supply-chain-backend"
    )

    username = app.config.get("MQTT_USERNAME")
    password = app.config.get("MQTT_PASSWORD")

    if username:
        client.username_pw_set(username, password)

    cert = app.config.get("AWS_CERT_PATH")
    key = app.config.get("AWS_KEY_PATH")
    ca = app.config.get("AWS_CA_PATH")

    if cert and key and ca:
        client.tls_set(
            ca_certs=ca,
            certfile=cert,
            keyfile=key,
            tls_version=ssl.PROTOCOL_TLS_CLIENT
        )

    def on_connect(client, userdata, flags, reason_code, properties):

        print("MQTT connection result:", reason_code)

        if reason_code == 0:
            client.subscribe(
                "supply-chain/devices/+/telemetry"
            )
            print("Subscribed to sensor telemetry")

    def on_message(client, userdata, message):

        try:
            data = json.loads(message.payload.decode())

            device_code = data.get("device_code")

            if not device_code:
                device_code = message.topic.split("/")[2]

            temperature = float(data["temperature"])

            humidity = data.get("humidity")

            if humidity is not None:
                humidity = float(humidity)

            if humidity is not None and not 0 <= humidity <= 100:
                raise ValueError("Humidity must be between 0 and 100")

            with app.app_context():

                device = Device.query.filter_by(
                    device_code=device_code,
                    is_active=True
                ).first()

                if not device:
                    print("Unknown or inactive device:", device_code)
                    return

                shipment = None

                if device.shipment_id:
                    shipment = db.session.get(
                        Shipment,
                        device.shipment_id
                    )

                anomaly = False
                insight = "Temperature is normal."

                if shipment:

                    if temperature < shipment.min_temperature:
                        anomaly = True
                        insight = "Temperature below safe range."

                    elif temperature > shipment.max_temperature:
                        anomaly = True
                        insight = "Temperature above safe range."

                sensor = SensorData(
                    device_id=device.id,
                    shipment_id=device.shipment_id,
                    temperature=temperature,
                    humidity=humidity,
                    is_anomaly=anomaly,
                    ai_insight=insight
                )

                db.session.add(sensor)
                db.session.commit()

                print("Sensor data saved successfully")

        except Exception as error:

            with app.app_context():
                db.session.rollback()

            print("MQTT processing error:", error)

    client.on_connect = on_connect
    client.on_message = on_message

    try:

        client.connect(
            broker,
            port,
            60
        )

        client.loop_start()

        print("MQTT service started")

        return client

    except Exception as error:

        print("MQTT connection failed:", error)

        return None
