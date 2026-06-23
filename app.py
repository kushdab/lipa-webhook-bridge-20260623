import hashlib
import hmac
import json
import logging
import os
import uuid
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)

# Configuration
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///payments.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "my-webhook-secret")

db = SQLAlchemy(app)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


# Database Models
class Payment(db.Model):
    __tablename__ = "payments"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    transaction_id = db.Column(db.String(100), unique=True, nullable=True)
    merchant_request_id = db.Column(db.String(100), nullable=True)
    checkout_request_id = db.Column(db.String(100), nullable=True)
    phone_number = db.Column(db.String(20), nullable=True)
    amount = db.Column(db.Float, nullable=True)
    currency = db.Column(db.String(10), default="KES")
    status = db.Column(db.String(20), default="pending")
    result_code = db.Column(db.Integer, nullable=True)
    result_description = db.Column(db.String(255), nullable=True)
    raw_payload = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "transaction_id": self.transaction_id,
            "merchant_request_id": self.merchant_request_id,
            "checkout_request_id": self.checkout_request_id,
            "phone_number": self.phone_number,
            "amount": self.amount,
            "currency": self.currency,
            "status": self.status,
            "result_code": self.result_code,
            "result_description": self.result_description,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


def verify_signature(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        sig_header = request.headers.get("X-Webhook-Signature", "")
        if sig_header:
            body = request.get_data()
            expected = hmac.new(
                WEBHOOK_SECRET.encode(), body, hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(sig_header, expected):
                logger.warning("Invalid webhook signature received")
                return jsonify({"error": "Invalid signature"}), 401
        return f(*args, **kwargs)
    return decorated


def parse_mpesa_callback(data):
    """Extract standardized fields from M-Pesa STK Push callback."""
    result = {
        "merchant_request_id": None,
        "checkout_request_id": None,
        "result_code": None,
        "result_description": None,
        "transaction_id": None,
        "phone_number": None,
        "amount": None,
    }
    try:
        body = data.get("Body", {})
        stk = body.get("stkCallback", {})
        result["merchant_request_id"] = stk.get("MerchantRequestID")
        result["checkout_request_id"] = stk.get("CheckoutRequestID")
        result["result_code"] = stk.get("ResultCode")
        result["result_description"] = stk.get("ResultDesc")
        metadata = stk.get("CallbackMetadata", {}).get("Item", [])
        for item in metadata:
            name = item.get("Name", "")
            value = item.get("Value")
            if name == "MpesaReceiptNumber":
                result["transaction_id"] = value
            elif name == "PhoneNumber":
                result["phone_number"] = str(value)
            elif name == "Amount":
                result["amount"] = float(value)
    except Exception as e:
        logger.error(f"Error parsing M-Pesa callback: {e}")
    return result


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "lipa-webhook-bridge", "timestamp": datetime.utcnow().isoformat()})


@app.route("/webhook/mpesa/callback", methods=["POST"])
@verify_signature
def mpesa_callback():
    data = request.get_json(force=True, silent=True) or {}
    logger.info(f"Received M-Pesa callback: {json.dumps(data)[:500]}")
    parsed = parse_mpesa_callback(data)
    status = "success" if parsed["result_code"] == 0 else "failed"
    existing = None
    if parsed["checkout_request_id"]:
        existing = Payment.query.filter_by(checkout_request_id=parsed["checkout_request_id"]).first()
    if existing:
        existing.status = status
        existing.result_code = parsed["result_code"]
        existing.result_description = parsed["result_description"]
        existing.transaction_id = parsed["transaction_id"] or existing.transaction_id
        existing.phone_number = parsed["phone_number"] or existing.phone_number
        existing.amount = parsed["amount"] or existing.amount
        existing.raw_payload = json.dumps(data)
        existing.updated_at = datetime.utcnow()
        db.session.commit()
        logger.info(f"Updated payment {existing.id} -> {status}")
        return jsonify({"ResultCode": 0, "ResultDesc": "Accepted"}), 200
    payment = Payment(
        merchant_request_id=parsed["merchant_request_id"],
        checkout_request_id=parsed["checkout_request_id"],
        transaction_id=parsed["transaction_id"],
        phone_number=parsed["phone_number"],
        amount=parsed["amount"],
        status=status,
        result_code=parsed["result_code"],
        result_description=parsed["result_description"],
        raw_payload=json.dumps(data),
    )
    db.session.add(payment)
    db.session.commit()
    logger.info(f"Saved new payment {payment.id} -> {status}")
    return jsonify({"ResultCode": 0, "ResultDesc": "Accepted"}), 200


@app.route("/payments", methods=["GET"])
def list_payments():
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 100)
    status_filter = request.args.get("status")
    query = Payment.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    paginated = query.order_by(Payment.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "payments": [p.to_dict() for p in paginated.items],
        "total": paginated.total,
        "page": page,
        "per_page": per_page,
        "pages": paginated.pages,
    })


@app.route("/payments/<payment_id>", methods=["GET"])
def get_payment(payment_id):
    payment = Payment.query.get_or_404(payment_id)
    return jsonify(payment.to_dict())


@app.route("/payments/lookup/<checkout_request_id>", methods=["GET"])
def lookup_payment(checkout_request_id):
    payment = Payment.query.filter_by(checkout_request_id=checkout_request_id).first()
    if not payment:
        return jsonify({"error": "Payment not found"}), 404
    return jsonify(payment.to_dict())


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        logger.info("Database tables created")
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    logger.info(f"Starting lipa-webhook-bridge on port {port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
