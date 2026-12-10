
import os
import uuid

from datetime import datetime

from flask import Flask, request, jsonify

from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    jwt_required,
    get_jwt_identity
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from dotenv import load_dotenv

from database import db

from models import (
    User,
    Shipment,
    Device,
    SensorData
)

from mqtt_service import start_mqtt


# =====================================
# 1. APPLICATION CONFIGURATION
# =====================================

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY")

app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL",
    "sqlite:///supply_chain.db"
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["MQTT_BROKER"] = os.getenv("MQTT_BROKER")

app.config["MQTT_PORT"] = os.getenv("MQTT_PORT", "8883")

app.config["MQTT_USERNAME"] = os.getenv("MQTT_USERNAME")

app.config["MQTT_PASSWORD"] = os.getenv("MQTT_PASSWORD")

app.config["AWS_CERT_PATH"] = os.getenv("AWS_CERT_PATH")

app.config["AWS_KEY_PATH"] = os.getenv("AWS_KEY_PATH")

app.config["AWS_CA_PATH"] = os.getenv("AWS_CA_PATH")


db.init_app(app)

jwt = JWTManager(app)


# =====================================
# 2. HELPER FUNCTIONS
# =====================================

def shipment_to_dict(shipment):

    return {
        "id": shipment.id,
        "tracking_number": shipment.tracking_number,
        "origin": shipment.origin,
        "destination": shipment.destination,
        "product_name": shipment.product_name,
        "status": shipment.status,
        "min_temperature": shipment.min_temperature,
        "max_temperature": shipment.max_temperature,
        "created_at": shipment.created_at.isoformat()
    }


def device_to_dict(device):

    return {
        "id": device.id,
        "device_name": device.device_name,
        "device_code": device.device_code,
        "device_type": device.device_type,
        "shipment_id": device.shipment_id,
        "is_active": device.is_active
    }


def sensor_to_dict(sensor):

    return {
        "id": sensor.id,
        "device_id": sensor.device_id,
        "shipment_id": sensor.shipment_id,
        "temperature": sensor.temperature,
        "humidity": sensor.humidity,
        "is_anomaly": sensor.is_anomaly,
        "ai_insight": sensor.ai_insight,
        "recorded_at": sensor.recorded_at.isoformat()
    }


def analyze_temperature(temperature, shipment):

    if temperature < shipment.min_temperature:

        return True, "Temperature below safe range."

    if temperature > shipment.max_temperature:

        return True, "Temperature above safe range."

    return False, "Temperature is normal."


# =====================================
# 3. HOME
# =====================================

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "message": "Supply Chain Traceability Backend is Running!",
        "status": "success"
    })


# =====================================
# 4. AUTHENTICATION
# =====================================

@app.route("/api/auth/register", methods=["POST"])
def register():

    data = request.get_json(silent=True) or {}

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not all([name, email, password]):

        return jsonify({
            "error": "All fields are required"
        }), 400

    if len(password) < 8:

        return jsonify({
            "error": "Password must be at least 8 characters"
        }), 400

    email = email.strip().lower()

    if User.query.filter_by(email=email).first():

        return jsonify({
            "error": "Email already exists"
        }), 409

    user = User(
        name=name,
        email=email
    )

    user.password_hash = generate_password_hash(password)

    db.session.add(user)
    db.session.commit()

    return jsonify({
        "message": "User registered successfully",
        "user_id": user.id
    }), 201


@app.route("/api/auth/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    email = data.get("email")
    password = data.get("password")

    if not email or not password:

        return jsonify({
            "error": "Email and password are required"
        }), 400

    user = User.query.filter_by(
        email=email.strip().lower()
    ).first()

    if not user or not check_password_hash(
        user.password_hash,
        password
    ):

        return jsonify({
            "error": "Invalid email or password"
        }), 401

    token = create_access_token(
        identity=str(user.id)
    )

    return jsonify({
        "message": "Login successful",
        "access_token": token,
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email
        }
    })


@app.route("/api/auth/me", methods=["GET"])
@jwt_required()
def get_profile():

    user_id = int(get_jwt_identity())

    user = db.session.get(User, user_id)

    if not user:

        return jsonify({
            "error": "User not found"
        }), 404

    return jsonify({
        "id": user.id,
        "name": user.name,
        "email": user.email
    })


# =====================================
# 5. SHIPMENTS MANAGEMENT
# =====================================

@app.route("/api/shipments", methods=["POST"])
@jwt_required()
def create_shipment():

    data = request.get_json(silent=True) or {}

    required = [
        "origin",
        "destination",
        "product_name"
    ]

    if not all(data.get(field) for field in required):

        return jsonify({
            "error": "Missing required fields"
        }), 400

    try:

        minimum = float(data.get("min_temperature", 2))

        maximum = float(data.get("max_temperature", 8))

        if minimum >= maximum:

            return jsonify({
                "error": "Invalid temperature range"
            }), 400

    except (ValueError, TypeError):

        return jsonify({
            "error": "Temperature values must be numbers"
        }), 400

    shipment = Shipment(

        tracking_number="SHP-" + uuid.uuid4().hex[:10].upper(),

        origin=data["origin"],

        destination=data["destination"],

        product_name=data["product_name"],

        min_temperature=minimum,

        max_temperature=maximum
    )

    db.session.add(shipment)

    db.session.commit()

    return jsonify({

        "message": "Shipment created successfully",

        "shipment": shipment_to_dict(shipment)

    }), 201


@app.route("/api/shipments", methods=["GET"])
@jwt_required()
def get_shipments():

    shipments = Shipment.query.order_by(
        Shipment.id.desc()
    ).all()

    return jsonify([
        shipment_to_dict(item)
        for item in shipments
    ])


@app.route("/api/shipments/<int:shipment_id>", methods=["GET"])
@jwt_required()
def get_shipment(shipment_id):

    shipment = db.session.get(
        Shipment,
        shipment_id
    )

    if not shipment:

        return jsonify({
            "error": "Shipment not found"
        }), 404

    return jsonify(shipment_to_dict(shipment))


@app.route("/api/shipments/<int:shipment_id>/status", methods=["PUT"])
@jwt_required()
def update_shipment_status(shipment_id):

    shipment = db.session.get(
        Shipment,
        shipment_id
    )

    if not shipment:

        return jsonify({
            "error": "Shipment not found"
        }), 404

    data = request.get_json(silent=True) or {}

    status = data.get("status")

    allowed_statuses = [
        "Pending",
        "In Transit",
        "Delivered",
        "Delayed"
    ]

    if status not in allowed_statuses:

        return jsonify({
            "error": "Invalid shipment status"
        }), 400

    shipment.status = status

    db.session.commit()

    return jsonify({
        "message": "Shipment status updated",
        "shipment": shipment_to_dict(shipment)
    })


# =====================================
# 6. IOT DEVICES MANAGEMENT
# =====================================

@app.route("/api/devices", methods=["POST"])
@jwt_required()
def create_device():

    data = request.get_json(silent=True) or {}

    name = data.get("device_name")

    code = data.get("device_code")

    shipment_id = data.get("shipment_id")

    if not name or not code:

        return jsonify({
            "error": "Device name and code are required"
        }), 400

    if Device.query.filter_by(device_code=code).first():

        return jsonify({
            "error": "Device code already exists"
        }), 409

    if shipment_id is not None:

        shipment = db.session.get(
            Shipment,
            shipment_id
        )

        if not shipment:

            return jsonify({
                "error": "Shipment not found"
            }), 404

    device = Device(

        device_name=name,

        device_code=code,

        device_type=data.get(
            "device_type",
            "Temperature Sensor"
        ),

        shipment_id=shipment_id
    )

    db.session.add(device)

    db.session.commit()

    return jsonify({

        "message": "Device created successfully",

        "device": device_to_dict(device)

    }), 201


@app.route("/api/devices", methods=["GET"])
@jwt_required()
def get_devices():

    devices = Device.query.all()

    return jsonify([
        device_to_dict(device)
        for device in devices
    ])


@app.route("/api/devices/<int:device_id>", methods=["PUT"])
@jwt_required()
def update_device(device_id):

    device = db.session.get(
        Device,
        device_id
    )

    if not device:

        return jsonify({
            "error": "Device not found"
        }), 404

    data = request.get_json(silent=True) or {}

    if "device_name" in data:

        device.device_name = data["device_name"]

    if "is_active" in data:

        if not isinstance(data["is_active"], bool):

            return jsonify({
                "error": "is_active must be true or false"
            }), 400

        device.is_active = data["is_active"]

    if "shipment_id" in data:

        shipment_id = data["shipment_id"]

        if shipment_id is not None:

            if not db.session.get(Shipment, shipment_id):

                return jsonify({
                    "error": "Shipment not found"
                }), 404

        device.shipment_id = shipment_id

    db.session.commit()

    return jsonify({

        "message": "Device updated successfully",

        "device": device_to_dict(device)

    })


# =====================================
# 7. SENSOR DATA
# =====================================

@app.route("/api/sensor-data", methods=["POST"])
@jwt_required()
def add_sensor_data():

    data = request.get_json(silent=True) or {}

    device_id = data.get("device_id")

    temperature = data.get("temperature")

    humidity = data.get("humidity")

    if device_id is None or temperature is None:

        return jsonify({
            "error": "Device ID and temperature are required"
        }), 400

    try:

        temperature = float(temperature)

        if humidity is not None:

            humidity = float(humidity)

            if not 0 <= humidity <= 100:

                return jsonify({
                    "error": "Humidity must be between 0 and 100"
                }), 400

    except (ValueError, TypeError):

        return jsonify({
            "error": "Invalid sensor values"
        }), 400

    device = db.session.get(
        Device,
        device_id
    )

    if not device or not device.is_active:

        return jsonify({
            "error": "Device not found or inactive"
        }), 404

    shipment = None

    if device.shipment_id:

        shipment = db.session.get(
            Shipment,
            device.shipment_id
        )

    anomaly = False

    insight = "No shipment assigned."

    if shipment:

        anomaly, insight = analyze_temperature(
            temperature,
            shipment
        )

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

    return jsonify({

        "message": "Sensor data saved successfully",

        "sensor_data": sensor_to_dict(sensor)

    }), 201


@app.route(
    "/api/shipments/<int:shipment_id>/sensor-data",
    methods=["GET"]
)
@jwt_required()
def get_shipment_sensor_data(shipment_id):

    shipment = db.session.get(
        Shipment,
        shipment_id
    )

    if not shipment:

        return jsonify({
            "error": "Shipment not found"
        }), 404

    records = SensorData.query.filter_by(

        shipment_id=shipment_id

    ).order_by(

        SensorData.recorded_at.desc()

    ).all()

    return jsonify([
        sensor_to_dict(record)
        for record in records
    ])


# =====================================
# 8. SHIPMENT TRACKING
# =====================================

@app.route(
    "/api/shipments/<int:shipment_id>/tracking",
    methods=["GET"]
)
@jwt_required()
def track_shipment(shipment_id):

    shipment = db.session.get(
        Shipment,
        shipment_id
    )

    if not shipment:

        return jsonify({
            "error": "Shipment not found"
        }), 404

    devices = Device.query.filter_by(
        shipment_id=shipment_id
    ).all()

    tracking_devices = []

    for device in devices:

        latest_sensor = SensorData.query.filter_by(

            device_id=device.id

        ).order_by(

            SensorData.recorded_at.desc()

        ).first()

        tracking_devices.append({

            "device_id": device.id,

            "device_name": device.device_name,

            "device_code": device.device_code,

            "is_active": device.is_active,

            "latest_reading": (

                sensor_to_dict(latest_sensor)

                if latest_sensor else None

            )

        })

    alerts_count = SensorData.query.filter_by(

        shipment_id=shipment_id,

        is_anomaly=True

    ).count()

    return jsonify({

        "shipment": shipment_to_dict(shipment),

        "devices": tracking_devices,

        "total_devices": len(devices),

        "total_alerts": alerts_count,

        "tracking_status": (

            "Warning" if alerts_count > 0 else "Normal"

        )

    })


# =====================================
# 9. ALERTS
# =====================================

@app.route("/api/alerts", methods=["GET"])
@jwt_required()
def get_alerts():

    alerts = SensorData.query.filter_by(

        is_anomaly=True

    ).order_by(

        SensorData.recorded_at.desc()

    ).all()

    return jsonify([
        sensor_to_dict(alert)
        for alert in alerts
    ])


# =====================================
# 10. AI ANALYSIS
# =====================================

@app.route(
    "/api/ai/analyze/<int:shipment_id>",
    methods=["GET"]
)
@jwt_required()
def ai_analyze_shipment(shipment_id):

    shipment = db.session.get(
        Shipment,
        shipment_id
    )

    if not shipment:

        return jsonify({
            "error": "Shipment not found"
        }), 404

    records = SensorData.query.filter_by(

        shipment_id=shipment_id

    ).order_by(

        SensorData.recorded_at.desc()

    ).limit(100).all()

    if not records:

        return jsonify({

            "message": "No sensor data available",

            "shipment_id": shipment_id

        })

    total = len(records)

    anomalies = sum(
        1 for record in records if record.is_anomaly
    )

    normal = total - anomalies

    average_temperature = sum(
        record.temperature for record in records
    ) / total

    return jsonify({

        "shipment_id": shipment_id,

        "total_readings": total,

        "normal_readings": normal,

        "abnormal_readings": anomalies,

        "average_temperature": round(
            average_temperature,
            2
        ),

        "analysis": (

            "Temperature risk detected"

            if anomalies > 0

            else "No temperature anomaly detected"

        )

    })


# =====================================
# 11. DASHBOARD STATISTICS
# =====================================

@app.route("/api/dashboard/summary", methods=["GET"])
@jwt_required()
def dashboard_summary():

    return jsonify({

        "total_shipments": Shipment.query.count(),

        "total_devices": Device.query.count(),

        "active_devices": Device.query.filter_by(
            is_active=True
        ).count(),

        "total_sensor_records": SensorData.query.count(),

        "total_alerts": SensorData.query.filter_by(
            is_anomaly=True
        ).count()

    })


# =====================================
# 12. DATABASE INITIALIZATION
# =====================================

with app.app_context():

    db.create_all()


# =====================================
# 13. RUN SERVER
# =====================================

if __name__ == "__main__":

    mqtt_client = start_mqtt(app)

    app.run(

        host="127.0.0.1",

        port=5000,

        debug=True,

        use_reloader=False

    )
