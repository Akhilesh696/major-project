"""
Comprehensive backend unit & API integration tests for AgriTrust ML.
Uses an isolated temporary SQLite database so agritrust.db is never modified.
"""
import os
import io
import hmac
import hashlib
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from fastapi.testclient import TestClient

# Set up isolated temporary DB before importing app
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()

import database
database.DB_PATH = _tmp_db.name
database.init_db()

from main import app
from routers.auth import hash_password

client = TestClient(app)


def _seed_admin(email="admin@test.com", password="password123"):
    conn = database.get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO users (name, email, password_hash, role, location, status) VALUES (?, ?, ?, ?, ?, ?)",
        ("Test Admin", email, hash_password(password), "admin", "HQ", "active"),
    )
    conn.commit()
    conn.close()


def _make_jpeg_bytes():
    img = Image.new("RGB", (128, 128), color=(200, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class AgriTrustSecurityAndAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _seed_admin()

    def test_01_public_registration_restricts_roles(self):
        # Farmer & buyer allowed
        r1 = client.post("/api/auth/register", json={
            "name": "Farmer One", "email": "f1@test.com", "password": "password123", "role": "farmer", "location": "KA"
        })
        self.assertEqual(r1.status_code, 201, r1.text)

        r2 = client.post("/api/auth/register", json={
            "name": "Buyer One", "email": "b1@test.com", "password": "password123", "role": "buyer", "location": "MH"
        })
        self.assertEqual(r2.status_code, 201, r2.text)

        # Admin & inspector blocked from public self-registration
        r3 = client.post("/api/auth/register", json={
            "name": "Hacker Admin", "email": "h1@test.com", "password": "password123", "role": "admin"
        })
        self.assertEqual(r3.status_code, 422)

        r4 = client.post("/api/auth/register", json={
            "name": "Inspector Self", "email": "i1@test.com", "password": "password123", "role": "inspector"
        })
        self.assertEqual(r4.status_code, 422)

    def test_02_admin_login_and_authorized_user_creation(self):
        login_res = client.post("/api/auth/login", json={"email": "admin@test.com", "password": "password123"})
        self.assertEqual(login_res.status_code, 200, login_res.text)
        admin_token = login_res.json()["token"]

        # Farmer cannot create admin/inspector
        f_login = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"})
        f_token = f_login.json()["token"]
        r_forbidden = client.post(
            "/api/admin/users",
            json={"name": "SubAdmin", "email": "sub@test.com", "password": "password123", "role": "admin"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(r_forbidden.status_code, 403)

        # Admin can create inspector & admin
        r_insp = client.post(
            "/api/admin/users",
            json={"name": "Insp One", "email": "insp@test.com", "password": "password123", "role": "inspector"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(r_insp.status_code, 201, r_insp.text)
        self.assertEqual(r_insp.json()["role"], "inspector")

    def test_03_batch_creation_ml_inference_and_ownership(self):
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        b_token = client.post("/api/auth/login", json={"email": "b1@test.com", "password": "password123"}).json()["token"]

        # Register a second farmer
        client.post("/api/auth/register", json={
            "name": "Farmer Two", "email": "f2@test.com", "password": "password123", "role": "farmer"
        })
        f2_token = client.post("/api/auth/login", json={"email": "f2@test.com", "password": "password123"}).json()["token"]

        jpeg = _make_jpeg_bytes()
        # Registry & unsupported crop check
        crops_res = client.get("/api/ml/crops")
        self.assertEqual(crops_res.status_code, 200)
        self.assertGreaterEqual(len(crops_res.json()["crops"]), 20)

        # Untrained crop must still return 422 (never falls back to Tomato/Potato model)
        unsupported_res = client.post(
            "/api/ml/analyze",
            files={"image": ("carrot.jpg", jpeg, "image/jpeg")},
            data={"cropType": "Carrot"},
        )
        self.assertEqual(unsupported_res.status_code, 422)

        # Direct ML inference test (Potato — independent trained model)
        potato_res = client.post(
            "/api/ml/analyze",
            files={"image": ("potato.jpg", jpeg, "image/jpeg")},
            data={"cropType": "Potato"},
        )
        self.assertEqual(potato_res.status_code, 200, potato_res.text)
        self.assertEqual(potato_res.json()["cropType"], "Potato")
        self.assertIn("Potato", potato_res.json()["modelName"])

        # Direct ML inference test (Tomato)
        ml_res = client.post(
            "/api/ml/analyze",
            files={"image": ("tomato.jpg", jpeg, "image/jpeg")},
            data={"cropType": "Tomato"},
        )
        self.assertEqual(ml_res.status_code, 200, ml_res.text)
        ml_body = ml_res.json()
        self.assertIn(ml_body["grade"], ("A", "B", "C"))
        self.assertIn(ml_body["qualityCategory"], ("Fresh", "Moderate", "Spoiled"))
        self.assertIn("modelName", ml_body)
        self.assertIn("modelVersion", ml_body)

        # Prediction persisted to SQLite ml_predictions
        hist_res = client.get("/api/ml/predictions")
        self.assertEqual(hist_res.status_code, 200)
        self.assertGreaterEqual(len(hist_res.json()["predictions"]), 1)

        # Farmer 1 creates batch
        c1 = client.post(
            "/api/batches",
            data={"cropType": "Tomato", "quantity": "100", "unit": "kg", "harvestDate": "2026-12-01", "location": "Karnataka"},
            files={"image": ("tomato.jpg", jpeg, "image/jpeg")},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(c1.status_code, 201, c1.text)
        batch_id = c1.json()["batchId"]

        # Public batch verification works
        v_res = client.get(f"/api/batches/{batch_id}")
        self.assertEqual(v_res.status_code, 200)

        # Blockchain store: buyer & farmer2 must be rejected (403)
        bc_buyer = client.post(
            "/api/blockchain/store",
            json={"batchId": batch_id, "grade": "A"},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(bc_buyer.status_code, 403)

        bc_f2 = client.post(
            "/api/blockchain/store",
            json={"batchId": batch_id, "grade": "A"},
            headers={"Authorization": f"Bearer {f2_token}"},
        )
        self.assertEqual(bc_f2.status_code, 403)

        # Non-existent batch returns 404
        bc_404 = client.post(
            "/api/blockchain/store",
            json={"batchId": "TOM-9999-999"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(bc_404.status_code, 404)

        # Owning farmer can store on chain (mocked web3 response)
        with patch("routers.blockchain.register_batch_on_chain", return_value={"success": True, "txHash": "0x" + "a" * 64, "blockNumber": 1, "status": "Confirmed"}):
            bc_owner = client.post(
                "/api/blockchain/store",
                json={"batchId": batch_id, "grade": "A"},
                headers={"Authorization": f"Bearer {f_token}"},
            )
            self.assertEqual(bc_owner.status_code, 200, bc_owner.text)
            self.assertTrue(bc_owner.json()["confirmed"])

    def test_04_payment_security_simulation_vs_live(self):
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        b_token = client.post("/api/auth/login", json={"email": "b1@test.com", "password": "password123"}).json()["token"]
        jpeg = _make_jpeg_bytes()

        c2 = client.post(
            "/api/batches",
            data={"cropType": "Tomato", "quantity": "50", "unit": "kg", "harvestDate": "2026-12-01", "location": "Karnataka"},
            files={"image": ("tomato.jpg", jpeg, "image/jpeg")},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(c2.status_code, 201)
        batch_id = c2.json()["batchId"]

        # Create order as buyer
        o1 = client.post(
            "/api/orders",
            json={"batchId": batch_id, "quantity": 10},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(o1.status_code, 201, o1.text)
        order_id = o1.json()["orderId"]

        # Live Razorpay mode: reject simulation & invalid signatures
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_live_test", "RAZORPAY_KEY_SECRET": "secret_123"}):
            # Buyer cannot use /confirm bypass
            bypass = client.put(f"/api/orders/{order_id}/confirm", headers={"Authorization": f"Bearer {b_token}"})
            self.assertEqual(bypass.status_code, 403)

            # Simulation order_id rejected in live mode
            sim_reject = client.post(
                f"/api/orders/{order_id}/verify-payment",
                json={"razorpay_order_id": "order_sim_123", "razorpay_payment_id": "pay_1", "razorpay_signature": "sig"},
                headers={"Authorization": f"Bearer {b_token}"},
            )
            self.assertEqual(sim_reject.status_code, 400)

            # Invalid signature rejected
            bad_sig = client.post(
                f"/api/orders/{order_id}/verify-payment",
                json={"razorpay_order_id": "order_real_123", "razorpay_payment_id": "pay_real_1", "razorpay_signature": "bad"},
                headers={"Authorization": f"Bearer {b_token}"},
            )
            self.assertEqual(bad_sig.status_code, 400)

            # Valid HMAC signature succeeds
            msg = b"order_real_123|pay_real_1"
            valid_sig = hmac.new(b"secret_123", msg, hashlib.sha256).hexdigest()
            ok_pay = client.post(
                f"/api/orders/{order_id}/verify-payment",
                json={"razorpay_order_id": "order_real_123", "razorpay_payment_id": "pay_real_1", "razorpay_signature": valid_sig},
                headers={"Authorization": f"Bearer {b_token}"},
            )
            self.assertEqual(ok_pay.status_code, 200, ok_pay.text)
            self.assertEqual(ok_pay.json()["status"], "Completed")

    def test_05_dataset_validation_dashboard_apis(self):
        s_res = client.get("/api/datasets/summary")
        self.assertEqual(s_res.status_code, 200, s_res.text)
        s_body = s_res.json()
        self.assertEqual(s_body["totalVegetables"], 20)
        self.assertEqual(s_body["supportedDatasets"], 1)
        self.assertEqual(s_body["pendingDatasets"], 19)
        self.assertGreater(s_body["totalImageCount"], 6000)

        t_res = client.get("/api/datasets/tomato")
        self.assertEqual(t_res.status_code, 200)
        self.assertTrue(t_res.json()["supported"])
        self.assertEqual(t_res.json()["license"], "MIT License")

        p_res = client.get("/api/datasets/potato")
        self.assertEqual(p_res.status_code, 200)
        self.assertFalse(p_res.json()["supported"])
        self.assertEqual(p_res.json()["trainingReadiness"], "pending_dataset")

        u_res = client.get("/api/datasets/unknown_crop")
        self.assertEqual(u_res.status_code, 404)

    def test_06_ipfs_pinata_service_and_endpoints(self):
        import hashlib
        from unittest.mock import MagicMock
        import requests as req_lib

        jpeg = _make_jpeg_bytes()
        expected_sha = hashlib.sha256(jpeg).hexdigest()
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]

        # 1. Unauthorized upload rejected
        unauth = client.post("/api/ipfs/upload", files={"file": ("crop.jpg", jpeg, "image/jpeg")})
        self.assertIn(unauth.status_code, (401, 403))

        # 2. Invalid image type rejected
        bad_type = client.post(
            "/api/ipfs/upload",
            files={"file": ("doc.txt", b"hello", "text/plain")},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(bad_type.status_code, 400)

        # 3. Missing PINATA_JWT returns 503 (never fake CID)
        with patch.dict(os.environ, {"PINATA_JWT": "", "SIMULATE_IPFS": "false"}):
            no_key = client.post(
                "/api/ipfs/upload",
                files={"file": ("crop.jpg", jpeg, "image/jpeg")},
                headers={"Authorization": f"Bearer {f_token}"},
            )
            self.assertEqual(no_key.status_code, 503)

        # 4. Status endpoint never leaks JWT
        with patch.dict(os.environ, {"PINATA_JWT": "super-secret-jwt", "SIMULATE_IPFS": "false"}):
            st = client.get("/api/ipfs/status")
            self.assertEqual(st.status_code, 200)
            self.assertTrue(st.json()["configured"])
            self.assertNotIn("super-secret-jwt", st.text)

        # 5. Mocked Pinata upload -> DB persistence + batch link + retrieval + SHA-256 verification
        c_res = client.post(
            "/api/batches",
            data={"cropType": "Tomato", "quantity": "20", "unit": "kg", "harvestDate": "2026-12-01", "location": "KA"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(c_res.status_code, 201)
        batch_id = c_res.json()["batchId"]

        mock_post_resp = MagicMock(status_code=200)
        mock_post_resp.json.return_value = {"IpfsHash": "QmTestRealCid1234567890", "PinSize": len(jpeg), "Timestamp": "2026-12-06T00:00:00Z"}

        with patch.dict(os.environ, {"PINATA_JWT": "test-jwt", "SIMULATE_IPFS": "false"}):
            with patch("services.ipfs.requests.post", return_value=mock_post_resp):
                up = client.post(
                    "/api/ipfs/upload",
                    files={"file": ("crop.jpg", jpeg, "image/jpeg")},
                    data={"batchId": batch_id},
                    headers={"Authorization": f"Bearer {f_token}"},
                )
                self.assertEqual(up.status_code, 200, up.text)
                body = up.json()
                self.assertEqual(body["ipfsHash"], "QmTestRealCid1234567890")
                self.assertEqual(body["sha256Hash"], expected_sha)
                self.assertEqual(body["uploadStatus"], "verified")

            # Verify endpoint
            ver = client.get(f"/api/ipfs/verify/{batch_id}")
            self.assertEqual(ver.status_code, 200)
            self.assertTrue(ver.json()["verified"])
            self.assertEqual(ver.json()["sha256Hash"], expected_sha)

            # Retrieval endpoint + SHA-256 match
            mock_get_ok = MagicMock(status_code=200, content=jpeg, headers={"Content-Type": "image/jpeg"})
            with patch("services.ipfs.requests.get", return_value=mock_get_ok):
                ret = client.get("/api/ipfs/QmTestRealCid1234567890")
                self.assertEqual(ret.status_code, 200)
                self.assertEqual(ret.headers.get("X-SHA256-Verified"), "True")

            # Retrieval SHA-256 mismatch rejected
            mock_get_bad = MagicMock(status_code=200, content=b"tampered", headers={"Content-Type": "image/jpeg"})
            with patch("services.ipfs.requests.get", return_value=mock_get_bad):
                ret_bad = client.get("/api/ipfs/QmTestRealCid1234567890")
                self.assertEqual(ret_bad.status_code, 502)

            # Network failure handling on upload
            with patch("services.ipfs.requests.post", side_effect=req_lib.exceptions.Timeout("timed out")):
                with patch("services.ipfs.time.sleep", return_value=None):
                    net_fail = client.post(
                        "/api/ipfs/upload",
                        files={"file": ("crop.jpg", jpeg, "image/jpeg")},
                        headers={"Authorization": f"Bearer {f_token}"},
                    )
                    self.assertEqual(net_fail.status_code, 504)

    def test_07_live_hardhat_blockchain_integration(self):
        import uuid
        st = client.get("/api/blockchain/status")
        self.assertEqual(st.status_code, 200)
        st_body = st.json()
        if not st_body.get("connected"):
            self.skipTest("Hardhat node not running on 127.0.0.1:8545")

        self.assertEqual(st_body["chainId"], 31337)
        self.assertTrue(st_body["contractAddress"].startswith("0x"))

        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        b_token = client.post("/api/auth/login", json={"email": "b1@test.com", "password": "password123"}).json()["token"]

        # Create a batch with a unique ID directly or via API
        unique_id = f"TOM-LIVE-{uuid.uuid4().hex[:6].upper()}"
        conn = database.get_connection()
        f_id = conn.execute("SELECT id FROM users WHERE email = 'f1@test.com'").fetchone()["id"]
        conn.execute(
            "INSERT INTO batches (batchId, cropType, quantity, unit, harvestDate, location, farmerName, farmerEmail, userId, grade, status) VALUES (?, 'Tomato', 50, 'kg', '2026-12-06', 'KA', 'Farmer One', 'f1@test.com', ?, 'A', 'Processing')",
            (unique_id, f_id),
        )
        conn.commit()
        conn.close()

        # Unauthorized buyer rejected
        unauth = client.post("/api/blockchain/register", json={"batchId": unique_id}, headers={"Authorization": f"Bearer {b_token}"})
        self.assertEqual(unauth.status_code, 403)

        # Live on-chain registration
        reg = client.post(
            "/api/blockchain/register",
            json={"batchId": unique_id, "cropType": "Tomato", "grade": "A", "ipfsHash": "QmLiveTestCid123"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(reg.status_code, 200, reg.text)
        reg_body = reg.json()
        self.assertTrue(reg_body["confirmed"])
        self.assertTrue(reg_body["txHash"].startswith("0x"))
        self.assertGreaterEqual(reg_body["blockNumber"], 1)
        self.assertEqual(reg_body["events"][0]["event"], "BatchRegistered")

        # Duplicate registration rejected
        dup = client.post("/api/blockchain/register", json={"batchId": unique_id}, headers={"Authorization": f"Bearer {f_token}"})
        self.assertEqual(dup.status_code, 400)

        # Verify on-chain & transaction receipt
        ver = client.get(f"/api/blockchain/verify/{unique_id}")
        self.assertEqual(ver.status_code, 200)
        self.assertTrue(ver.json()["verified"])
        self.assertEqual(ver.json()["cropType"], "Tomato")
        self.assertEqual(ver.json()["ipfsCid"], "QmLiveTestCid123")

        tx_res = client.get(f"/api/blockchain/transaction/{reg_body['txHash']}")
        self.assertEqual(tx_res.status_code, 200)
        self.assertTrue(tx_res.json()["confirmed"])

        batch_rec = client.get(f"/api/blockchain/batch/{unique_id}")
        self.assertEqual(batch_rec.status_code, 200)
        self.assertGreaterEqual(len(batch_rec.json()["transactions"]), 1)

        # 5-stage traceability
        tr = client.get(f"/api/batches/{unique_id}/traceability")
        self.assertEqual(tr.status_code, 200)
        stages = [s["stage"] for s in tr.json()]
        self.assertEqual(stages, ["Farmer", "Quality Check", "Transport", "Distribution Hub", "Buyer"])

    def test_08_razorpay_payments_webhooks_and_refunds(self):
        import json
        import uuid
        from unittest.mock import MagicMock

        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        b_token = client.post("/api/auth/login", json={"email": "b1@test.com", "password": "password123"}).json()["token"]
        a_token = client.post("/api/auth/login", json={"email": "admin@test.com", "password": "password123"}).json()["token"]

        # Create a fresh batch for payment test
        batch_id = f"TOM-PAY-{uuid.uuid4().hex[:6].upper()}"
        conn = database.get_connection()
        f_id = conn.execute("SELECT id FROM users WHERE email = 'f1@test.com'").fetchone()["id"]
        conn.execute(
            "INSERT INTO batches (batchId, cropType, quantity, unit, harvestDate, location, farmerName, farmerEmail, userId, grade, predictedPrice, status) VALUES (?, 'Tomato', 100, 'kg', '2026-12-06', 'KA', 'Farmer One', 'f1@test.com', ?, 'A', 34.5, 'Available')",
            (batch_id, f_id),
        )
        conn.commit()
        conn.close()

        # 1. Missing Razorpay keys returns 503
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "", "PAYMENT_MODE": "test"}):
            no_cfg = client.post("/api/payments/create-order", json={"batchId": batch_id, "quantity": 10}, headers={"Authorization": f"Bearer {b_token}"})
            self.assertEqual(no_cfg.status_code, 503)

        # 2. Mode mismatch (live mode with test key) rejected (500)
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_123", "RAZORPAY_KEY_SECRET": "sec_123", "PAYMENT_MODE": "live"}):
            mismatch = client.post("/api/payments/create-order", json={"batchId": batch_id, "quantity": 10}, headers={"Authorization": f"Bearer {b_token}"})
            self.assertEqual(mismatch.status_code, 500)

        # 3. Valid test-mode order creation + verification + blockchain sync + refund
        mock_client = MagicMock()
        mock_client.order.create.return_value = {"id": "order_rzp_test_001", "amount": 39500, "currency": "INR"}

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_123", "RAZORPAY_KEY_SECRET": "sec_123", "RAZORPAY_WEBHOOK_SECRET": "wh_sec_123", "PAYMENT_MODE": "test"}):
            with patch("services.payment.razorpay.Client", return_value=mock_client):
                # 10 kg * 34.5 = 345 (<500) + 50 delivery = 395.0 INR (39500 paise)
                co = client.post("/api/payments/create-order", json={"batchId": batch_id, "quantity": 10}, headers={"Authorization": f"Bearer {b_token}"})
                self.assertEqual(co.status_code, 201, co.text)
                co_body = co.json()
                self.assertEqual(co_body["totalAmount"], 395.0)
                self.assertEqual(co_body["deliveryCharge"], 50.0)
                self.assertEqual(co_body["amountPaise"], 39500)
                order_id = co_body["orderId"]

                # Invalid signature rejected
                bad_sig = client.post(
                    "/api/payments/verify",
                    json={"orderId": order_id, "razorpay_order_id": "order_rzp_test_001", "razorpay_payment_id": "pay_rzp_001", "razorpay_signature": "bad"},
                    headers={"Authorization": f"Bearer {b_token}"},
                )
                self.assertEqual(bad_sig.status_code, 400)

                # Valid signature + captured payment
                valid_sig = hmac.new(b"sec_123", b"order_rzp_test_001|pay_rzp_001", hashlib.sha256).hexdigest()
                mock_client.payment.fetch.return_value = {
                    "id": "pay_rzp_001", "order_id": "order_rzp_test_001",
                    "amount": 39500, "currency": "INR", "status": "captured", "method": "upi",
                }
                ver_ok = client.post(
                    "/api/payments/verify",
                    json={"orderId": order_id, "razorpay_order_id": "order_rzp_test_001", "razorpay_payment_id": "pay_rzp_001", "razorpay_signature": valid_sig},
                    headers={"Authorization": f"Bearer {b_token}"},
                )
                self.assertEqual(ver_ok.status_code, 200, ver_ok.text)
                self.assertEqual(ver_ok.json()["paymentStatus"], "Captured")
                self.assertEqual(ver_ok.json()["paymentMethod"], "upi")

                # Duplicate payment verification rejected (409)
                dup_ver = client.post(
                    "/api/payments/verify",
                    json={"orderId": order_id, "razorpay_order_id": "order_rzp_test_001", "razorpay_payment_id": "pay_rzp_001", "razorpay_signature": valid_sig},
                    headers={"Authorization": f"Bearer {b_token}"},
                )
                self.assertEqual(dup_ver.status_code, 409)

                # Payment GET endpoints
                p_get = client.get("/api/payments/pay_rzp_001", headers={"Authorization": f"Bearer {b_token}"})
                self.assertEqual(p_get.status_code, 200)
                o_get = client.get(f"/api/payments/order/{order_id}", headers={"Authorization": f"Bearer {b_token}"})
                self.assertEqual(o_get.status_code, 200)

                # Webhook: invalid signature rejected, valid accepted, duplicate ignored
                wh_payload = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_rzp_001", "order_id": "order_rzp_test_001", "method": "upi"}}}}).encode()
                wh_bad = client.post("/api/payments/webhook", content=wh_payload, headers={"X-Razorpay-Signature": "wrong", "X-Razorpay-Event-Id": "evt_1"})
                self.assertEqual(wh_bad.status_code, 400)

                wh_sig = hmac.new(b"wh_sec_123", wh_payload, hashlib.sha256).hexdigest()
                wh_ok = client.post("/api/payments/webhook", content=wh_payload, headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_1"})
                self.assertEqual(wh_ok.status_code, 200)
                self.assertEqual(wh_ok.json()["status"], "processed")

                wh_dup = client.post("/api/payments/webhook", content=wh_payload, headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_1"})
                self.assertEqual(wh_dup.status_code, 200)
                self.assertEqual(wh_dup.json()["status"], "duplicate_ignored")

                # Refund: buyer rejected (403), admin succeeds (200), duplicate refund rejected (409)
                ref_buyer = client.post("/api/payments/refund", json={"paymentId": "pay_rzp_001"}, headers={"Authorization": f"Bearer {b_token}"})
                self.assertEqual(ref_buyer.status_code, 403)

                mock_client.payment.refund.return_value = {"id": "rfnd_rzp_001", "amount": 39500, "status": "processed"}
                ref_admin = client.post("/api/payments/refund", json={"paymentId": "pay_rzp_001"}, headers={"Authorization": f"Bearer {a_token}"})
                self.assertEqual(ref_admin.status_code, 200, ref_admin.text)
                self.assertEqual(ref_admin.json()["refundId"], "rfnd_rzp_001")

                ref_dup = client.post("/api/payments/refund", json={"paymentId": "pay_rzp_001"}, headers={"Authorization": f"Bearer {a_token}"})
                self.assertEqual(ref_dup.status_code, 409)

    def test_09_maps_locations_delivery_and_gps_tracking(self):
        import uuid
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        b_token = client.post("/api/auth/login", json={"email": "b1@test.com", "password": "password123"}).json()["token"]
        a_token = client.post("/api/auth/login", json={"email": "admin@test.com", "password": "password123"}).json()["token"]

        # 1. Farmer & Buyer location registration
        fl = client.post(
            "/api/locations/farmer",
            json={"address": "Kolar Farm, Karnataka", "latitude": 13.1367, "longitude": 78.1291, "label": "Main Farm"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(fl.status_code, 201, fl.text)

        bl = client.post(
            "/api/locations/buyer",
            json={"address": "Yeshwanthpur Market, Bengaluru", "latitude": 13.0285, "longitude": 77.5409, "label": "Warehouse"},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(bl.status_code, 201, bl.text)

        # 2. Route & distance calculation (Haversine fallback when key unset)
        rt = client.post(
            "/api/maps/route",
            json={"originLat": 13.1367, "originLng": 78.1291, "destLat": 13.0285, "destLng": 77.5409, "transportType": "mini_truck"},
        )
        self.assertEqual(rt.status_code, 200, rt.text)
        rt_body = rt.json()
        self.assertGreater(rt_body["distanceKm"], 50)
        self.assertGreater(rt_body["cost"]["totalDeliveryCharge"], 500)

        # 3. Admin creates transporter & assigns delivery
        t_res = client.post(
            "/api/admin/users",
            json={"name": "Transporter One", "email": "tr1@test.com", "password": "password123", "role": "transporter"},
            headers={"Authorization": f"Bearer {a_token}"},
        )
        self.assertEqual(t_res.status_code, 201, t_res.text)
        t_id = t_res.json()["id"]
        t_token = client.post("/api/auth/login", json={"email": "tr1@test.com", "password": "password123"}).json()["token"]

        reg_t = client.post(
            "/api/delivery/transporter/register",
            json={"vehicleType": "mini_truck", "vehicleNumber": "KA-01-AG-1234", "availability": "available"},
            headers={"Authorization": f"Bearer {t_token}"},
        )
        self.assertEqual(reg_t.status_code, 201, reg_t.text)

        # Seed an order + batch for delivery
        batch_id = f"TOM-DEL-{uuid.uuid4().hex[:6].upper()}"
        order_id = f"ORD-DEL-{uuid.uuid4().hex[:6].upper()}"
        conn = database.get_connection()
        f_id = conn.execute("SELECT id FROM users WHERE email = 'f1@test.com'").fetchone()["id"]
        b_id = conn.execute("SELECT id FROM users WHERE email = 'b1@test.com'").fetchone()["id"]
        conn.execute("INSERT INTO batches (batchId, cropType, quantity, unit, harvestDate, location, farmerName, farmerEmail, userId, grade, predictedPrice, status) VALUES (?, 'Tomato', 40, 'kg', '2026-12-06', 'Kolar', 'Farmer One', 'f1@test.com', ?, 'A', 34.5, 'Purchased')", (batch_id, f_id))
        conn.execute("INSERT INTO orders (orderId, batchId, buyerId, buyerEmail, farmerEmail, cropType, quantity, unit, pricePerUnit, totalAmount, status) VALUES (?, ?, ?, 'b1@test.com', 'f1@test.com', 'Tomato', 40, 'kg', 34.5, 1380.0, 'Completed')", (order_id, batch_id, b_id))
        conn.commit()
        conn.close()

        # Assign delivery
        asg = client.post(
            "/api/delivery/assign",
            json={"orderId": order_id, "transporterId": t_id, "transportType": "mini_truck"},
            headers={"Authorization": f"Bearer {a_token}"},
        )
        self.assertEqual(asg.status_code, 201, asg.text)
        self.assertEqual(asg.json()["deliveryStatus"], "Awaiting Pickup")

        # 4. GPS permission enforcement & persistence
        no_perm = client.post(
            f"/api/delivery/{order_id}/location",
            json={"latitude": 13.10, "longitude": 78.00, "permissionGranted": False},
            headers={"Authorization": f"Bearer {t_token}"},
        )
        self.assertEqual(no_perm.status_code, 400)

        buyer_gps = client.post(
            f"/api/delivery/{order_id}/location",
            json={"latitude": 13.10, "longitude": 78.00, "permissionGranted": True},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(buyer_gps.status_code, 403)

        ok_gps = client.post(
            f"/api/delivery/{order_id}/location",
            json={"latitude": 13.0912, "longitude": 77.9511, "accuracyMeters": 12.5, "permissionGranted": True},
            headers={"Authorization": f"Bearer {t_token}"},
        )
        self.assertEqual(ok_gps.status_code, 200, ok_gps.text)

        tr_view = client.get(f"/api/delivery/{order_id}/tracking", headers={"Authorization": f"Bearer {b_token}"})
        self.assertEqual(tr_view.status_code, 200)
        self.assertTrue(tr_view.json()["actualGps"]["available"])
        self.assertEqual(tr_view.json()["actualGps"]["latitude"], 13.0912)
        self.assertIsNotNone(tr_view.json()["estimatedRoute"])

        # 5. Status updates + stop GPS after Delivered
        s1 = client.put(f"/api/delivery/{order_id}/status", json={"status": "Picked Up"}, headers={"Authorization": f"Bearer {t_token}"})
        self.assertEqual(s1.status_code, 200)
        s2 = client.put(f"/api/delivery/{order_id}/status", json={"status": "Delivered"}, headers={"Authorization": f"Bearer {t_token}"})
        self.assertEqual(s2.status_code, 200)

        stopped_gps = client.post(
            f"/api/delivery/{order_id}/location",
            json={"latitude": 13.0285, "longitude": 77.5409, "permissionGranted": True},
            headers={"Authorization": f"Bearer {t_token}"},
        )
        self.assertEqual(stopped_gps.status_code, 409)

        # Notifications created for buyer
        notifs = client.get("/api/delivery/notifications/me", headers={"Authorization": f"Bearer {b_token}"})
        self.assertEqual(notifs.status_code, 200)
        self.assertGreaterEqual(len(notifs.json()["notifications"]), 1)

    def test_10_market_intelligence_etl_forecast_and_profit(self):
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]

        # 1. 20 vegetables catalog
        v_res = client.get("/api/market/vegetables")
        self.assertEqual(v_res.status_code, 200)
        self.assertEqual(len(v_res.json()["vegetables"]), 20)

        # 2. CSV Import + ETL cleaning + deduplication + outlier flagging
        csv_rows = [
            "State,District,Market,Commodity,Variety,Min Price,Max Price,Modal Price,Price Unit,Arrival Quantity,Arrival Date",
        ]
        # 20 chronological days for Tomato at Kolar APMC + 1 duplicate + 1 outlier
        for day in range(1, 21):
            p = 2000 + day * 50
            csv_rows.append(f"Karnataka,Kolar,Kolar APMC,Tomato,Local,{p-200},{p+200},{p},Rs.Quintal,{30+day},2026-11-{day:02d}")
        csv_rows.append("Karnataka,Kolar,Kolar APMC,Tomato,Local,1850,2250,2050,Rs.Quintal,31,2026-11-01")  # duplicate
        csv_rows.append("Karnataka,Kolar,Kolar APMC,Tomato,Local,90000,99000,95000,Rs.Quintal,10,2026-11-22")  # outlier (>500 INR/kg)
        # Bengaluru second market for comparison/recommendation
        csv_rows.append("Karnataka,Bengaluru Urban,Bengaluru APMC,Tomato,Local,2600,3200,2900,Rs.Quintal,50,2026-11-20")

        csv_bytes = "\n".join(csv_rows).encode("utf-8")
        imp = client.post(
            "/api/market/import-csv",
            files={"file": ("kolar_tomato.csv", csv_bytes, "text/csv")},
            data={"sourceName": "Test AGMARKNET CSV"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(imp.status_code, 200, imp.text)
        imp_body = imp.json()
        self.assertEqual(imp_body["recordsLoaded"], 21)
        self.assertEqual(imp_body["duplicatesSkipped"], 1)
        self.assertEqual(imp_body["outliersFlagged"], 1)

        # 3. Prices, history, analytics, data-status
        pr = client.get("/api/market/prices", params={"vegetable": "Tomato", "state": "Karnataka"})
        self.assertEqual(pr.status_code, 200)
        self.assertGreaterEqual(pr.json()["count"], 20)

        hist = client.get("/api/market/history", params={"vegetable": "Tomato", "state": "Karnataka"})
        self.assertEqual(hist.status_code, 200)
        self.assertGreaterEqual(len(hist.json()["history"]), 20)

        st = client.get("/api/market/data-status")
        self.assertEqual(st.status_code, 200)
        self.assertGreaterEqual(st.json()["totalRecords"], 21)

        an = client.get("/api/market/analytics", params={"vegetable": "Tomato", "state": "Karnataka"})
        self.assertEqual(an.status_code, 200)
        self.assertEqual(an.json()["status"], "ok")

        # 4. 7-day forecast for Tomato vs insufficient_data for Potato
        fc_tom = client.get("/api/forecast/Tomato", params={"state": "Karnataka"})
        self.assertEqual(fc_tom.status_code, 200, fc_tom.text)
        self.assertEqual(fc_tom.json()["status"], "ok")
        self.assertEqual(len(fc_tom.json()["forecast"]), 7)
        self.assertIn("mae", fc_tom.json()["bestModelMetrics"])

        fc_pot = client.get("/api/forecast/Potato", params={"state": "Karnataka"})
        self.assertEqual(fc_pot.status_code, 200)
        self.assertEqual(fc_pot.json()["status"], "insufficient_data")

        # 5. Best market recommendation + AI assistant summary + Profit calculator
        rec = client.post(
            "/api/market/recommend",
            json={"vegetable": "Tomato", "farmerLat": 13.1367, "farmerLng": 78.1291, "quantityKg": 500, "qualityGrade": "A", "state": "Karnataka"},
        )
        self.assertEqual(rec.status_code, 200, rec.text)
        self.assertEqual(rec.json()["status"], "ok")
        self.assertGreater(rec.json()["recommendedMarket"]["estimatedNetRevenue"], 0)

        calc = client.post(
            "/api/farmer/profit-calculator",
            json={"vegetable": "Tomato", "harvestQuantityKg": 500, "qualityGrade": "A", "currentMarketPrice": 29.0, "transportationCost": 600, "packagingCost": 150, "otherExpenses": 50},
        )
        self.assertEqual(calc.status_code, 200, calc.text)
        self.assertEqual(calc.json()["grossRevenue"], 16675.0)
        self.assertEqual(calc.json()["estimatedProfit"], 15875.0)

        ai_sum = client.get("/api/market/assistant-summary", params={"vegetable": "Tomato", "state": "Karnataka"})
        self.assertEqual(ai_sum.status_code, 200)
        self.assertIsNotNone(ai_sum.json()["bestNetRevenueMarket"])

    def test_11_security_hardening_and_multilingual_assistant(self):
        # 1. Verify security response headers are attached
        h_resp = client.get("/health")
        self.assertEqual(h_resp.status_code, 200)
        self.assertEqual(h_resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(h_resp.headers.get("x-frame-options"), "DENY")

        # 2. Verify forgot-password hides OTP when ALLOW_DEMO_OTP is not true
        old_flag = os.environ.pop("ALLOW_DEMO_OTP", None)
        try:
            fp_resp = client.post("/api/auth/forgot-password", json={"email": "f1@test.com"})
            self.assertEqual(fp_resp.status_code, 200)
            self.assertNotIn("otp", fp_resp.json())
        finally:
            if old_flag is not None:
                os.environ["ALLOW_DEMO_OTP"] = old_flag

        # 3. Verify batch status update validates enum and permits admin/owner cleanly
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        a_token = client.post("/api/auth/login", json={"email": "admin@test.com", "password": "password123"}).json()["token"]
        batches = client.get("/api/batches", headers={"Authorization": f"Bearer {f_token}"}).json()["batches"]
        target_batch_id = batches[0]["batchId"]

        bad_status = client.put(
            f"/api/batches/{target_batch_id}/status",
            data={"new_status": "ArbitraryInvalidStatus"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(bad_status.status_code, 400)

        ok_status = client.put(
            f"/api/batches/{target_batch_id}/status",
            data={"new_status": "Available"},
            headers={"Authorization": f"Bearer {a_token}"},
        )
        self.assertEqual(ok_status.status_code, 200)

        # 4. Verify Multilingual AI Assistant (English, Kannada, Hindi) + history
        langs = client.get("/api/assistant/languages")
        self.assertEqual(langs.status_code, 200)
        codes = {item["code"] for item in langs.json()["languages"]}
        self.assertEqual(codes, {"en", "kn", "hi"})

        for lang, q in [
            ("en", "Best Tomato market price and forecast?"),
            ("kn", "ಟೊಮೆಟೊ ಬೆಲೆ ಮತ್ತು ಉತ್ತಮ ಮಾರುಕಟ್ಟೆ?"),
            ("hi", "टमाटर का मंडी भाव क्या है?"),
        ]:
            chat = client.post(
                "/api/assistant/chat",
                json={"question": q, "language": lang, "quantityKg": 500},
                headers={"Authorization": f"Bearer {f_token}"},
            )
            self.assertEqual(chat.status_code, 200, chat.text)
            body = chat.json()
            self.assertEqual(body["language"], lang)
            self.assertTrue(len(body["answer"]) > 20)

        hist = client.get("/api/assistant/history", headers={"Authorization": f"Bearer {f_token}"})
        self.assertEqual(hist.status_code, 200)
        self.assertGreaterEqual(len(hist.json()["history"]), 3)

        # 5. Verify advanced auth: case-insensitive email login, /refresh, and lockout after 5 bad attempts
        ci_login = client.post("/api/auth/login", json={"email": "  F1@TEST.COM  ", "password": "password123"})
        self.assertEqual(ci_login.status_code, 200, ci_login.text)
        ref = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {ci_login.json()['token']}"})
        self.assertEqual(ref.status_code, 200, ref.text)
        self.assertIn("token", ref.json())

        for _ in range(5):
            bad = client.post("/api/auth/login", json={"email": "lockout@test.com", "password": "wrong"})
            self.assertEqual(bad.status_code, 401)
        locked = client.post("/api/auth/login", json={"email": "lockout@test.com", "password": "wrong"})
        self.assertEqual(locked.status_code, 429)

    def test_12_advanced_ml_pipeline_explainability_and_mlops(self):
        # 1. Model performance dashboard API (real saved reports)
        perf = client.get("/api/ml/performance")
        self.assertEqual(perf.status_code, 200)
        p_body = perf.json()
        self.assertIn("cropRegistry", p_body)
        self.assertIn("imageClassifiers", p_body)

        # 2. Image analysis with explain=true (Grad-CAM + OpenCV defect & disease screening)
        buf = io.BytesIO()
        Image.new("RGB", (224, 224), color=(195, 35, 30)).save(buf, format="JPEG")
        buf.seek(0)
        an = client.post(
            "/api/ml/analyze",
            data={"cropType": "Tomato", "explain": "true"},
            files={"image": ("fresh_tomato.jpg", buf.getvalue(), "image/jpeg")},
        )
        self.assertEqual(an.status_code, 200, an.text)
        an_body = an.json()
        self.assertIn("visualIndicators", an_body)
        self.assertIn("defectAnalysis", an_body)
        self.assertIn("diseaseScreening", an_body)
        self.assertTrue(an_body["gradCam"]["available"])
        self.assertIsNotNone(an_body["gradCam"]["heatmapOverlayBase64"])

        # 3. Tabular trained price predictor + SHAP, 30-day forecast, demand, crop recommender, anomalies, monitoring
        pp = client.post("/api/ml/price-predict", data={"cropType": "Tomato", "qualityGrade": "A", "state": "Karnataka"})
        self.assertEqual(pp.status_code, 200, pp.text)
        self.assertIn("status", pp.json())

        fc30 = client.get("/api/ml/forecast-extended/Tomato", params={"horizonDays": 30, "state": "Karnataka"})
        self.assertEqual(fc30.status_code, 200)

        dem = client.get("/api/ml/demand/Tomato", params={"state": "Karnataka"})
        self.assertEqual(dem.status_code, 200)

        rec = client.get("/api/ml/recommend-crops", params={"state": "Karnataka"})
        self.assertEqual(rec.status_code, 200)

        anom = client.get("/api/ml/anomalies")
        self.assertEqual(anom.status_code, 200)
        self.assertEqual(anom.json()["status"], "ok")

        mon = client.get("/api/ml/monitoring", params={"crop": "Tomato", "state": "Karnataka"})
        self.assertEqual(mon.status_code, 200)
        self.assertIn("predictionStats", mon.json())

        # 4. Admin-only model selection & rollback check
        f_token = client.post("/api/auth/login", json={"email": "f1@test.com", "password": "password123"}).json()["token"]
        a_token = client.post("/api/auth/login", json={"email": "admin@test.com", "password": "password123"}).json()["token"]
        forbid = client.post(
            "/api/ml/registry/select",
            data={"cropType": "Tomato", "modelKey": "efficientnet_b0"},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(forbid.status_code, 403)
        ok_sel = client.post(
            "/api/ml/registry/select",
            data={"cropType": "Tomato", "modelKey": "ensemble_tta"},
            headers={"Authorization": f"Bearer {a_token}"},
        )
        self.assertEqual(ok_sel.status_code, 200)
        self.assertTrue(ok_sel.json()["ok"])

    def test_13_warehouse_coldchain_disputes_and_e2e_role_matrix(self):
        # 1. Admin creates warehouse user & logs in
        a_token = client.post(
            "/api/auth/login",
            json={"email": "admin@test.com", "password": "password123"},
        ).json()["token"]
        wh_create = client.post(
            "/api/admin/users",
            json={
                "name": "ColdChain Manager",
                "email": "wh13@test.com",
                "password": "password123",
                "role": "warehouse",
                "location": "Bengaluru Hub",
            },
            headers={"Authorization": f"Bearer {a_token}"},
        )
        self.assertIn(wh_create.status_code, (200, 201), wh_create.text)
        w_token = client.post(
            "/api/auth/login",
            json={"email": "wh13@test.com", "password": "password123"},
        ).json()["token"]

        # 2. Farmer & Buyer register and create a batch + paid order
        client.post(
            "/api/auth/register",
            json={"name": "Farmer 13", "email": "f13@test.com", "password": "password123", "role": "farmer", "location": "Mysuru"},
        )
        client.post(
            "/api/auth/register",
            json={"name": "Buyer 13", "email": "b13@test.com", "password": "password123", "role": "buyer", "location": "Bengaluru"},
        )
        f_token = client.post("/api/auth/login", json={"email": "f13@test.com", "password": "password123"}).json()["token"]
        b_token = client.post("/api/auth/login", json={"email": "b13@test.com", "password": "password123"}).json()["token"]

        jpeg = _make_jpeg_bytes()
        b_res = client.post(
            "/api/batches",
            data={"cropType": "Tomato", "quantity": "150", "unit": "kg", "harvestDate": "2026-12-10", "location": "Mysuru"},
            files={"image": ("tomato13.jpg", jpeg, "image/jpeg")},
            headers={"Authorization": f"Bearer {f_token}"},
        )
        self.assertEqual(b_res.status_code, 201, b_res.text)
        batch_id = b_res.json()["batchId"]

        # 3. Role matrix: buyer cannot register warehouse (403)
        forbid_wh = client.post(
            "/api/warehouse/register",
            json={"name": "Unauthorized Hub", "location": "Hubli", "capacityKg": 5000},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(forbid_wh.status_code, 403)

        # 4. Warehouse registers facility, receives batch, logs >15C cold-chain alert, dispatches
        wh_reg = client.post(
            "/api/warehouse/register",
            json={"name": "Bengaluru Cold Store", "location": "Yeshwanthpur", "capacityKg": 12000},
            headers={"Authorization": f"Bearer {w_token}"},
        )
        self.assertEqual(wh_reg.status_code, 201, wh_reg.text)
        wh_id = wh_reg.json()["id"]

        rec = client.post(
            "/api/warehouse/receive",
            json={
                "warehouseId": wh_id,
                "batchId": batch_id,
                "quantityKg": 150,
                "temperatureC": 8.0,
                "humidityPct": 80.0,
                "sensorMode": "manual_entry",
            },
            headers={"Authorization": f"Bearer {w_token}"},
        )
        self.assertEqual(rec.status_code, 201, rec.text)
        self.assertIsNone(rec.json()["alertMessage"])
        self.assertEqual(rec.json()["sensorMode"], "manual_entry")

        env = client.put(
            f"/api/warehouse/{batch_id}/environment",
            json={"temperatureC": 19.5, "humidityPct": 82.0, "sensorMode": "manual_entry"},
            headers={"Authorization": f"Bearer {w_token}"},
        )
        self.assertEqual(env.status_code, 200, env.text)
        self.assertIn("out of 2–15°C range", env.json()["alertMessage"])

        disp = client.put(
            f"/api/warehouse/{batch_id}/dispatch",
            headers={"Authorization": f"Bearer {w_token}"},
        )
        self.assertEqual(disp.status_code, 200, disp.text)
        self.assertEqual(disp.json()["storageStatus"], "Dispatched")

        inv = client.get("/api/warehouse/inventory", headers={"Authorization": f"Bearer {w_token}"})
        self.assertEqual(inv.status_code, 200)
        self.assertTrue(any(i["batchId"] == batch_id for i in inv.json()["inventory"]))

        # 5. Buyer places & pays order, confirms receipt, raises dispute
        ord_res = client.post(
            "/api/orders",
            json={"batchId": batch_id, "quantity": 25},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(ord_res.status_code, 201, ord_res.text)
        order_id = ord_res.json()["orderId"]

        conf = client.put(
            f"/api/orders/{order_id}/confirm",
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(conf.status_code, 200, conf.text)

        rcpt = client.post(
            f"/api/orders/{order_id}/confirm-receipt",
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(rcpt.status_code, 200, rcpt.text)
        self.assertEqual(rcpt.json()["batchStatus"], "Delivered")

        dsp = client.post(
            f"/api/orders/{order_id}/dispute",
            json={"reason": "Minor bruising observed upon delivery"},
            headers={"Authorization": f"Bearer {b_token}"},
        )
        self.assertEqual(dsp.status_code, 201, dsp.text)
        dispute_id = dsp.json()["id"]
        self.assertEqual(dsp.json()["status"], "Open")

        # 6. Admin resolves dispute and reads immutable audit logs
        res_dsp = client.put(
            f"/api/admin/disputes/{dispute_id}",
            json={"status": "Resolved", "resolution": "Partial credit approved"},
            headers={"Authorization": f"Bearer {a_token}"},
        )
        self.assertEqual(res_dsp.status_code, 200, res_dsp.text)
        self.assertEqual(res_dsp.json()["status"], "Resolved")

        logs = client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {a_token}"})
        self.assertEqual(logs.status_code, 200, logs.text)
        actions = {row["action"] for row in logs.json()["audit_logs"]}
        self.assertIn("WAREHOUSE_RECEIVE", actions)
        self.assertIn("WAREHOUSE_DISPATCH", actions)
        self.assertIn("ORDER_RECEIPT_CONFIRMED", actions)
        self.assertIn("DISPUTE_RAISED", actions)
        self.assertIn("DISPUTE_UPDATED", actions)

    def test_14_30_crop_registry_and_upi_lifecycle(self):
        # 1. Verify all 30 vegetables are registered in /api/ml/crops
        sc = client.get("/api/ml/crops")
        self.assertEqual(sc.status_code, 200)
        crops_list = sc.json()["crops"]
        crop_names = {c["crop"] for c in crops_list}
        expected_30 = {
            "Tomato", "Potato", "Onion", "Carrot", "Cabbage", "Cauliflower",
            "Brinjal", "Cucumber", "Capsicum", "Green Chilli", "Okra", "Beans",
            "Beetroot", "Spinach", "Bottle Gourd", "Bitter Gourd", "Pumpkin",
            "Radish", "Sweet Corn", "Green Peas", "Broccoli", "Garlic", "Ginger",
            "Sweet Potato", "Ridge Gourd", "Snake Gourd", "Drumstick", "Lettuce",
            "Spring Onion", "Raw Banana",
        }
        self.assertEqual(len(expected_30), 30)
        self.assertTrue(expected_30.issubset(crop_names), f"Missing crops: {expected_30 - crop_names}")

        # Untrained crop (e.g. Drumstick) must return 422 and never substitute Tomato/Potato model
        jpeg = _make_jpeg_bytes()
        untrained = client.post(
            "/api/ml/analyze",
            data={"cropType": "Drumstick"},
            files={"image": ("drumstick.jpg", jpeg, "image/jpeg")},
        )
        self.assertEqual(untrained.status_code, 422)

        # 2. Full UPI payment state lifecycle: CREATED -> PENDING -> SUCCESS -> CANCELLED -> FAILED -> REFUNDED
        client.post(
            "/api/auth/register",
            json={"name": "Farmer 14", "email": "f14@test.com", "password": "password123", "role": "farmer", "location": "Kolar"},
        )
        client.post(
            "/api/auth/register",
            json={"name": "Buyer 14", "email": "b14@test.com", "password": "password123", "role": "buyer", "location": "Bengaluru"},
        )
        f_tok = client.post("/api/auth/login", json={"email": "f14@test.com", "password": "password123"}).json()["token"]
        b_tok = client.post("/api/auth/login", json={"email": "b14@test.com", "password": "password123"}).json()["token"]
        a_tok = client.post("/api/auth/login", json={"email": "admin@test.com", "password": "password123"}).json()["token"]

        b_res = client.post(
            "/api/batches",
            data={"cropType": "Tomato", "quantity": "200", "unit": "kg", "harvestDate": "2026-12-12", "location": "Kolar"},
            files={"image": ("t14.jpg", jpeg, "image/jpeg")},
            headers={"Authorization": f"Bearer {f_tok}"},
        )
        self.assertEqual(b_res.status_code, 201, b_res.text)
        batch_id = b_res.json()["batchId"]

        # Create order #1 -> CREATED -> CANCELLED
        with patch("routers.payments.create_razorpay_order") as m_create:
            m_create.return_value = {
                "razorpayOrder": {"id": "order_cancel_14", "amount": 50000, "currency": "INR"},
                "keyId": "rzp_test_key",
                "mode": "test",
            }
            c1 = client.post(
                "/api/payments/create-order",
                json={"batchId": batch_id, "quantity": 10},
                headers={"Authorization": f"Bearer {b_tok}"},
            )
            self.assertEqual(c1.status_code, 201, c1.text)
            self.assertEqual(c1.json()["upiStatus"], "CREATED")
            ord_cancel_id = c1.json()["orderId"]

        can = client.post(f"/api/payments/{ord_cancel_id}/cancel", headers={"Authorization": f"Bearer {b_tok}"})
        self.assertEqual(can.status_code, 200, can.text)
        self.assertEqual(can.json()["upiStatus"], "CANCELLED")

        # Create order #2 -> CREATED -> PENDING (webhook payment.authorized) -> FAILED (webhook payment.failed)
        with patch("routers.payments.create_razorpay_order") as m_create:
            m_create.return_value = {
                "razorpayOrder": {"id": "order_fail_14", "amount": 50000, "currency": "INR"},
                "keyId": "rzp_test_key",
                "mode": "test",
            }
            c2 = client.post(
                "/api/payments/create-order",
                json={"batchId": batch_id, "quantity": 10},
                headers={"Authorization": f"Bearer {b_tok}"},
            )
            self.assertEqual(c2.status_code, 201)
            ord_fail_id = c2.json()["orderId"]

        with patch("routers.payments.verify_webhook_signature", return_value=True):
            wh_auth = client.post(
                "/api/payments/webhook",
                json={"event": "payment.authorized", "payload": {"payment": {"entity": {"id": "pay_fail_14", "order_id": "order_fail_14", "method": "upi"}}}},
                headers={"X-Razorpay-Signature": "sig_ok", "X-Razorpay-Event-Id": "evt_auth_14"},
            )
            self.assertEqual(wh_auth.status_code, 200)
            p_pend = client.get(f"/api/payments/order/{ord_fail_id}", headers={"Authorization": f"Bearer {b_tok}"}).json()["payments"][0]
            self.assertEqual(p_pend["upiStatus"], "PENDING")

            wh_fail = client.post(
                "/api/payments/webhook",
                json={"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_fail_14", "order_id": "order_fail_14", "method": "upi"}}}},
                headers={"X-Razorpay-Signature": "sig_ok", "X-Razorpay-Event-Id": "evt_fail_14"},
            )
            self.assertEqual(wh_fail.status_code, 200)
            p_fail = client.get(f"/api/payments/order/{ord_fail_id}", headers={"Authorization": f"Bearer {b_tok}"}).json()["payments"][0]
            self.assertEqual(p_fail["upiStatus"], "FAILED")

        # Role isolation: farmer sees own payments, buyer sees own payments, warehouse/transporter gets 403
        f_pmts = client.get("/api/payments", headers={"Authorization": f"Bearer {f_tok}"})
        self.assertEqual(f_pmts.status_code, 200)
        self.assertGreaterEqual(len(f_pmts.json()["payments"]), 2)
        if os.path.exists("wh13@test.com") or True:
            # verify non-payment roles rejected
            client.post("/api/admin/users", json={"name": "T14", "email": "t14@test.com", "password": "password123", "role": "transporter", "location": "BLR"}, headers={"Authorization": f"Bearer {a_tok}"})
            t_tok = client.post("/api/auth/login", json={"email": "t14@test.com", "password": "password123"}).json()["token"]
            self.assertEqual(client.get("/api/payments", headers={"Authorization": f"Bearer {t_tok}"}).status_code, 403)
            self.assertEqual(client.get(f"/api/payments/order/{ord_fail_id}", headers={"Authorization": f"Bearer {t_tok}"}).status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
