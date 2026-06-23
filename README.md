# lipa-webhook-bridge

A Python backend service that provides a standardized webhook interface for M-Pesa payment callbacks. Built with Flask and SQLAlchemy, it receives, validates, parses, and stores M-Pesa STK Push payment notifications in a structured format.

## Features

- **M-Pesa STK Push Callback Handler** — Accepts and processes Safaricom M-Pesa payment callbacks
- **Signature Verification** — Optional HMAC-SHA256 webhook signature validation
- **Persistent Storage** — Stores all payment records in SQLite (or any SQLAlchemy-compatible database)
- **Idempotent Processing** — Duplicate callbacks update existing records instead of creating duplicates
- **REST API** — Query payments by ID, checkout request ID, or list with pagination and status filtering
- **Health Check Endpoint** — Simple liveness probe for monitoring
- **Structured Logging** — Timestamped log output for all key events

## Installation

### Prerequisites

- Python 3.8+
- pip

### Steps

```bash
git clone https://github.com/your-org/lipa-webhook-bridge.git
cd lipa-webhook-bridge
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Configuration

Set the following environment variables (defaults shown):

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///payments.db` | SQLAlchemy database URI |
| `SECRET_KEY` | `dev-secret-key-...` | Flask secret key |
| `WEBHOOK_SECRET` | `my-webhook-secret` | HMAC secret for signature verification |
| `PORT` | `5000` | HTTP port to listen on |
| `FLASK_DEBUG` | `false` | Enable Flask debug mode |

## Running the Service

```bash
export WEBHOOK_SECRET="your-strong-secret"
export DATABASE_URL="sqlite:///payments.db"
python app.py
```

The server starts on `http://0.0.0.0:5000`.

## API Endpoints

### Health Check
```
GET /health
```

### M-Pesa Callback (configure this URL in Safaricom Daraja)
```
POST /webhook/mpesa/callback
Content-Type: application/json
X-Webhook-Signature: <hmac-sha256-hex>  (optional)
```

Example payload (M-Pesa STK Push):
```json
{
  "Body": {
    "stkCallback": {
      "MerchantRequestID": "29115-34620561-1",
      "CheckoutRequestID": "ws_CO_191220191020363925",
      "ResultCode": 0,
      "ResultDesc": "The service request is processed successfully.",
      "CallbackMetadata": {
        "Item": [
          {"Name": "Amount", "Value": 1},
          {"Name": "MpesaReceiptNumber", "Value": "NLJ7RT61SV"},
          {"Name": "PhoneNumber", "Value": 254708374149}
        ]
      }
    }
  }
}
```

### List Payments
```
GET /payments?page=1&per_page=20&status=success
```

### Get Payment by ID
```
GET /payments/<payment_id>
```

### Lookup by Checkout Request ID
```
GET /payments/lookup/<checkout_request_id>
```

## Usage Example (curl)

```bash
# Send a test callback
curl -X POST http://localhost:5000/webhook/mpesa/callback \
  -H "Content-Type: application/json" \
  -d '{"Body":{"stkCallback":{"MerchantRequestID":"abc-123","CheckoutRequestID":"ws_CO_001","ResultCode":0,"ResultDesc":"Success","CallbackMetadata":{"Item":[{"Name":"Amount","Value":500},{"Name":"MpesaReceiptNumber","Value":"XYZ123"},{"Name":"PhoneNumber","Value":254712345678}]}}}}'

# List successful payments
curl http://localhost:5000/payments?status=success

# Lookup a specific payment
curl http://localhost:5000/payments/lookup/ws_CO_001
```

## License

MIT License

Copyright (c) 2026 lipa-webhook-bridge contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
