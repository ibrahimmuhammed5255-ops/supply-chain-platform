
from database import db
from datetime import datetime


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(100), nullable=False)

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


class Shipment(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    tracking_number = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    origin = db.Column(db.String(150), nullable=False)

    destination = db.Column(db.String(150), nullable=False)

    product_name = db.Column(db.String(150), nullable=False)

    status = db.Column(
        db.String(50),
        default="In Transit"
    )

    min_temperature = db.Column(
        db.Float,
        default=2.0
    )

    max_temperature = db.Column(
        db.Float,
        default=8.0
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


class Device(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    device_name = db.Column(
        db.String(100),
        nullable=False
    )

    device_code = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    device_type = db.Column(
        db.String(100),
        default="Temperature Sensor"
    )

    shipment_id = db.Column(
        db.Integer,
        db.ForeignKey("shipment.id"),
        nullable=True
    )

    is_active = db.Column(
        db.Boolean,
        default=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


class SensorData(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    device_id = db.Column(
        db.Integer,
        db.ForeignKey("device.id"),
        nullable=False
    )

    shipment_id = db.Column(
        db.Integer,
        db.ForeignKey("shipment.id"),
        nullable=True
    )

    temperature = db.Column(
        db.Float,
        nullable=False
    )

    humidity = db.Column(db.Float)

    is_anomaly = db.Column(
        db.Boolean,
        default=False
    )

    ai_insight = db.Column(db.String(255))

    recorded_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )
