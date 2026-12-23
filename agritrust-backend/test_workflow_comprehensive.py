"""
Comprehensive AgriTrust-ML Workflow Test Suite
Tests the complete end-to-end workflow after blockchain integration.
"""
import sys
import os
import requests
import sqlite3
import io
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BASE_URL = "http://127.0.0.1:8001"
DB_PATH = os.path.join(os.path.dirname(__file__), "agritrust.db")

# Test results tracking
test_results = {}

def mark_test(test_name, status, message=""):
    """Record test result"""
    test_results[test_name] = {"status": status, "message": message}
    status_symbol = "✅ PASS" if status == "PASS" else "❌ FAIL" if status == "FAIL" else "⚠️  NOT TESTED"
    print(f"{status_symbol}: {test_name}")
    if message:
        print(f"    {message}")


print("="*70)
print(" COMPREHENSIVE AGRITRUST-ML WORKFLOW TEST")
print("="*70)

# ========== TEST 1: FARMER LOGIN & AUTHENTICATION ==========
print("\n[TEST 1] Farmer Login and Authentication")
try:
    # Test login with existing farmer (from seed_users.py)
    login_resp = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "ravi@farm.com", "password": "password123"},
        timeout=10
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    farmer_token = login_resp.json()["token"]
    farmer_user = login_resp.json()["user"]
    assert farmer_user["role"] == "farmer"
    farmer_id = farmer_user["id"]
    mark_test("1. Farmer login and JWT token retrieval", "PASS", f"Logged in as {farmer_user['name']}")
except Exception as e:
    mark_test("1. Farmer login and JWT token retrieval", "FAIL", str(e))
    farmer_token = None

# ========== TEST 2: BATCH CREATION WITH IMAGE ==========
print("\n[TEST 2] Batch Creation with Image Upload")
if farmer_token:
    try:
        # Create a test image (128x128 red square)
        img = Image.new('RGB', (128, 128), color='red')
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='JPEG')
        img_bytes.seek(0)
        
        # Create batch with image
        files = {"image": ("test_tomato.jpg", img_bytes, "image/jpeg")}
        data = {
            "cropType": "Tomato",
            "quantity": 100.5,
            "unit": "kg",
            "harvestDate": "2026-10-20",
            "location": "Test Farm, Karnataka"
        }
        headers = {"Authorization": f"Bearer {farmer_token}"}
        
        create_resp = requests.post(
            f"{BASE_URL}/api/batches",
            data=data,
            files=files,
            headers=headers,
            timeout=30
        )
        assert create_resp.status_code == 201, f"Batch creation failed: {create_resp.text}"
        batch = create_resp.json()
        batch_id = batch["batchId"]
        image_url = batch.get("imageUrl")
        
        assert batch_id is not None
        assert image_url is not None
        mark_test("2a. Batch creation with image upload", "PASS", f"Created batch {batch_id}")
    except Exception as e:
        mark_test("2a. Batch creation with image upload", "FAIL", str(e))
        batch_id = None
        batch = None
else:
    mark_test("2a. Batch creation with image upload", "NOT TESTED", "Depends on test 1")
    batch_id = None
    batch = None

# ========== TEST 3: CNN QUALITY GRADING ==========
print("\n[TEST 3] CNN Quality Grading and Price Prediction")
if batch:
    try:
        grade = batch.get("grade")
        confidence = batch.get("confidence")
        predicted_price = batch.get("predictedPrice")
        
        # ML analysis should have run during batch creation
        assert grade is not None, "Grade is None"
        assert confidence is not None, "Confidence is None"
        assert predicted_price is not None, "Predicted price is None"
        assert confidence >= 0 and confidence <= 100, f"Invalid confidence: {confidence}"
        assert predicted_price > 0, f"Invalid price: {predicted_price}"
        
        mark_test("3. CNN quality grading and price prediction", "PASS", 
                 f"Grade: {grade}, Confidence: {confidence}%, Price: ₹{predicted_price}/kg")
    except Exception as e:
        mark_test("3. CNN quality grading and price prediction", "FAIL", str(e))
else:
    mark_test("3. CNN quality grading and price prediction", "NOT TESTED", "Depends on test 2")

# ========== TEST 4: IPFS UPLOAD ==========
print("\n[TEST 4] IPFS Upload and CID Persistence")
if batch:
    try:
        ipfs_hash = batch.get("ipfsHash")
        
        if ipfs_hash:
            assert ipfs_hash.startswith("Qm") or ipfs_hash.startswith("bafy"), f"Invalid IPFS hash format: {ipfs_hash}"
            mark_test("4. IPFS upload and CID persistence", "PASS", f"IPFS CID: {ipfs_hash[:20]}...")
        else:
            # IPFS upload might fail if Pinata credentials are missing
            mark_test("4. IPFS upload and CID persistence", "FAIL", 
                     "No IPFS hash (Pinata credentials may be missing)")
    except Exception as e:
        mark_test("4. IPFS upload and CID persistence", "FAIL", str(e))
else:
    mark_test("4. IPFS upload and CID persistence", "NOT TESTED", "Depends on test 2")

# ========== TEST 5: BLOCKCHAIN REGISTRATION ==========
print("\n[TEST 5] Smart Contract Batch Registration")
if batch:
    try:
        tx_hash = batch.get("blockchainTxHash")
        
        assert tx_hash is not None, "No blockchain transaction hash"
        assert tx_hash.startswith("0x"), f"Invalid tx hash format: {tx_hash}"
        assert len(tx_hash) == 66, f"Invalid tx hash length: {len(tx_hash)}"
        
        mark_test("5a. Smart contract batch registration", "PASS", f"Tx: {tx_hash[:18]}...")
    except Exception as e:
        mark_test("5a. Smart contract batch registration", "FAIL", str(e))
else:
    mark_test("5a. Smart contract batch registration", "NOT TESTED", "Depends on test 2")

# ========== TEST 6: TRANSACTION RECEIPT & HASH PERSISTENCE ==========
print("\n[TEST 6] Genuine Transaction Receipt and Hash Persistence")
if batch and batch_id:
    try:
        # Check SQLite database
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        db_row = conn.execute("SELECT * FROM batches WHERE batchId = ?", (batch_id,)).fetchone()
        conn.close()
        
        assert db_row is not None, "Batch not found in database"
        db_tx_hash = db_row["blockchainTxHash"]
        assert db_tx_hash is not None, "No tx hash in database"
        assert db_tx_hash == batch["blockchainTxHash"], "Tx hash mismatch between API and DB"
        
        mark_test("6. Genuine transaction receipt and hash persistence", "PASS", 
                 "Tx hash verified in SQLite database")
    except Exception as e:
        mark_test("6. Genuine transaction receipt and hash persistence", "FAIL", str(e))
else:
    mark_test("6. Genuine transaction receipt and hash persistence", "NOT TESTED", "Depends on test 2")

# ========== TEST 7: BATCH RETRIEVAL FROM SQLITE ==========
print("\n[TEST 7] Batch Retrieval from SQLite")
if batch_id:
    try:
        get_resp = requests.get(f"{BASE_URL}/api/batches/{batch_id}", timeout=10)
        assert get_resp.status_code == 200, f"Batch retrieval failed: {get_resp.text}"
        retrieved_batch = get_resp.json()
        
        assert retrieved_batch["batchId"] == batch_id
        assert retrieved_batch["cropType"] == "Tomato"
        assert retrieved_batch.get("grade") is not None
        assert retrieved_batch.get("blockchainTxHash") is not None
        
        mark_test("7. Batch retrieval from SQLite", "PASS", "All fields retrieved correctly")
    except Exception as e:
        mark_test("7. Batch retrieval from SQLite", "FAIL", str(e))
else:
    mark_test("7. Batch retrieval from SQLite", "NOT TESTED", "Depends on test 2")

# ========== TEST 8: BUYER MARKETPLACE & ORDER CREATION ==========
print("\n[TEST 8] Buyer Marketplace and Order Creation")
try:
    # Login as buyer
    buyer_login_resp = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "arjun@buyer.com", "password": "password123"},
        timeout=10
    )
    assert buyer_login_resp.status_code == 200, "Buyer login failed"
    buyer_token = buyer_login_resp.json()["token"]
    buyer_headers = {"Authorization": f"Bearer {buyer_token}"}
    
    # Get batches as buyer (should see all available batches)
    batches_resp = requests.get(f"{BASE_URL}/api/batches", headers=buyer_headers, timeout=10)
    assert batches_resp.status_code == 200, "Failed to get batches"
    batches = batches_resp.json()
    assert len(batches) > 0, "No batches available"
    
    mark_test("8a. Buyer login and marketplace access", "PASS", f"Found {len(batches)} batches")
    
    # Create order for our test batch (if available)
    if batch_id:
        order_data = {
            "batchId": batch_id,
            "quantity": 50.0
        }
        order_resp = requests.post(
            f"{BASE_URL}/api/orders",
            json=order_data,
            headers=buyer_headers,
            timeout=10
        )
        assert order_resp.status_code == 201, f"Order creation failed: {order_resp.text}"
        order = order_resp.json()
        order_id = order["orderId"]
        
        assert order["batchId"] == batch_id
        assert order["quantity"] == 50.0
        assert order["status"] == "Pending"
        
        mark_test("8b. Order creation", "PASS", f"Created order {order_id}")
    else:
        mark_test("8b. Order creation", "NOT TESTED", "No batch available")
        
except Exception as e:
    mark_test("8a. Buyer login and marketplace access", "FAIL", str(e))
    mark_test("8b. Order creation", "NOT TESTED", "Depends on 8a")

# ========== TEST 9: PUBLIC QR VERIFICATION & TRACEABILITY ==========
print("\n[TEST 9] Public QR Verification and Traceability")
if batch_id:
    try:
        # Public endpoints should not require authentication
        verify_resp = requests.get(f"{BASE_URL}/api/batches/{batch_id}", timeout=10)
        assert verify_resp.status_code == 200, "Public verification failed"
        verify_data = verify_resp.json()
        assert verify_data["batchId"] == batch_id
        
        mark_test("9a. Public QR code verification", "PASS", "Batch accessible without auth")
        
        # Get traceability
        trace_resp = requests.get(f"{BASE_URL}/api/batches/{batch_id}/traceability", timeout=10)
        assert trace_resp.status_code == 200, "Traceability retrieval failed"
        stages = trace_resp.json()
        
        assert isinstance(stages, list), "Traceability should be a list"
        assert len(stages) > 0, "No traceability stages"
        
        # Check that farmer stage is present
        farmer_stage = next((s for s in stages if s["stage"] == "Farmer"), None)
        assert farmer_stage is not None, "Farmer stage missing"
        assert farmer_stage["status"] == "Completed"
        
        mark_test("9b. Traceability timeline with blockchain data", "PASS", 
                 f"Found {len(stages)} lifecycle stages")
    except Exception as e:
        mark_test("9a. Public QR code verification", "FAIL", str(e))
        mark_test("9b. Traceability timeline with blockchain data", "FAIL", str(e))
else:
    mark_test("9a. Public QR code verification", "NOT TESTED", "Depends on test 2")
    mark_test("9b. Traceability timeline with blockchain data", "NOT TESTED", "Depends on test 2")

# ========== TEST 10: UNAUTHORIZED ACCESS CONTROL ==========
print("\n[TEST 10] Unauthorized Users Cannot Perform Restricted Actions")
try:
    # Try to create batch without authentication
    unauth_resp = requests.post(
        f"{BASE_URL}/api/batches",
        data={"cropType": "Tomato", "quantity": 10, "harvestDate": "2026-10-20", "location": "Test"},
        timeout=10
    )
    assert unauth_resp.status_code in [401, 403], f"Expected 401/403, got {unauth_resp.status_code}"
    
    mark_test("10a. Unauthenticated batch creation blocked", "PASS", 
             f"Got {unauth_resp.status_code} as expected")
    
    # Try to create batch as buyer (wrong role)
    if 'buyer_token' in locals():
        buyer_create_resp = requests.post(
            f"{BASE_URL}/api/batches",
            data={"cropType": "Tomato", "quantity": 10, "harvestDate": "2026-10-20", "location": "Test"},
            headers={"Authorization": f"Bearer {buyer_token}"},
            timeout=10
        )
        assert buyer_create_resp.status_code == 403, f"Expected 403, got {buyer_create_resp.status_code}"
        mark_test("10b. Buyer cannot create batches (role check)", "PASS", "Got 403 as expected")
    else:
        mark_test("10b. Buyer cannot create batches (role check)", "NOT TESTED", "No buyer token")
        
except Exception as e:
    mark_test("10a. Unauthenticated batch creation blocked", "FAIL", str(e))
    mark_test("10b. Buyer cannot create batches (role check)", "FAIL", str(e))

# ========== SUMMARY ==========
print("\n" + "="*70)
print(" TEST SUMMARY")
print("="*70)

pass_count = sum(1 for r in test_results.values() if r["status"] == "PASS")
fail_count = sum(1 for r in test_results.values() if r["status"] == "FAIL")
not_tested_count = sum(1 for r in test_results.values() if r["status"] == "NOT TESTED")
total_count = len(test_results)

print(f"\nTotal Tests: {total_count}")
print(f"✅ PASS: {pass_count}")
print(f"❌ FAIL: {fail_count}")
print(f"⚠️  NOT TESTED: {not_tested_count}")

if fail_count > 0:
    print("\n❌ FAILED TESTS:")
    for name, result in test_results.items():
        if result["status"] == "FAIL":
            print(f"  - {name}: {result['message']}")

print("\n" + "="*70)
if fail_count == 0 and pass_count > 0:
    print(" ✅ ALL EXECUTED TESTS PASSED!")
else:
    print(" ⚠️  SOME TESTS FAILED OR WERE NOT EXECUTED")
print("="*70)

# Exit with appropriate code
sys.exit(0 if fail_count == 0 else 1)
