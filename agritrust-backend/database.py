"""
Database layer using Python's built-in sqlite3.
No SQLAlchemy required — works with zero extra installs.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "agritrust.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row  # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create tables if they don't exist. Safe to call on every startup."""
    conn = get_connection()
    
    # Users table for authentication
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT    NOT NULL,
            email           TEXT    UNIQUE NOT NULL,
            password_hash   TEXT    NOT NULL,
            role            TEXT    NOT NULL CHECK(role IN ('farmer', 'buyer', 'admin', 'inspector', 'transporter')),
            location        TEXT,
            status          TEXT    NOT NULL DEFAULT 'active',
            createdAt       TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt       TEXT
        )
    """)
    
    # Batches table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS batches (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            batchId         TEXT    UNIQUE NOT NULL,
            cropType        TEXT    NOT NULL,
            quantity        REAL    NOT NULL,
            unit            TEXT    NOT NULL DEFAULT 'kg',
            harvestDate     TEXT    NOT NULL,
            location        TEXT    NOT NULL,
            farmerName      TEXT,
            farmerEmail     TEXT,
            imageUrl        TEXT,
            grade           TEXT,
            confidence      REAL,
            predictedPrice  REAL,
            ipfsHash        TEXT,
            blockchainTxHash TEXT,
            qrCodeUrl       TEXT,
            status          TEXT    NOT NULL DEFAULT 'Processing',
            createdAt       TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt       TEXT,
            userId          INTEGER,
            FOREIGN KEY (userId) REFERENCES users(id) ON DELETE SET NULL
        )
    """)
    
    # Safe migration: Add userId column if it doesn't exist
    # This preserves all existing batch records (they'll have userId=NULL)
    try:
        conn.execute("SELECT userId FROM batches LIMIT 1")
    except sqlite3.OperationalError:
        # Column doesn't exist, add it
        conn.execute("ALTER TABLE batches ADD COLUMN userId INTEGER REFERENCES users(id) ON DELETE SET NULL")
        conn.commit()

    # Safe migration: Add lastLoginAt column to users if missing
    try:
        conn.execute("SELECT lastLoginAt FROM users LIMIT 1")
    except sqlite3.OperationalError:
        conn.execute("ALTER TABLE users ADD COLUMN lastLoginAt TEXT")
        conn.commit()

    # Safe migration: ensure 'inspector', 'transporter', and 'warehouse' roles are allowed in existing DBs
    users_sql_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
    ).fetchone()
    users_sql = (users_sql_row[0] if users_sql_row else "") or ""
    if "'transporter'" not in users_sql or "'inspector'" not in users_sql or "'warehouse'" not in users_sql:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA legacy_alter_table = ON")
        conn.execute("ALTER TABLE users RENAME TO _users_old")
        conn.execute("""
            CREATE TABLE users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT    NOT NULL,
                email         TEXT    UNIQUE NOT NULL,
                password_hash TEXT    NOT NULL,
                role          TEXT    NOT NULL CHECK(role IN ('farmer','buyer','admin','inspector','transporter','warehouse')),
                location      TEXT,
                status        TEXT    NOT NULL DEFAULT 'active',
                createdAt     TEXT    NOT NULL DEFAULT (datetime('now')),
                updatedAt     TEXT,
                lastLoginAt   TEXT
            )
        """)
        conn.execute("""
            INSERT INTO users (id, name, email, password_hash, role, location, status, createdAt, updatedAt, lastLoginAt)
            SELECT id, name, email, password_hash, role, location, status, createdAt, updatedAt, lastLoginAt FROM _users_old
        """)
        conn.execute("DROP TABLE _users_old")
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.commit()
    
    # Safe repair: if any table (e.g., batches or orders) still references _users_old/__users_old
    # from a past ALTER TABLE users RENAME without legacy_alter_table=ON, rebuild it cleanly
    # while preserving every existing row, ID, and timestamp.
    dangling = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND (sql LIKE '%_users_old%' OR sql LIKE '%__users_old%')"
    ).fetchall()
    if dangling:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA legacy_alter_table = ON")
        for row in dangling:
            tbl = row[0]
            orig_sql = row[1]
            fixed_sql = (
                orig_sql.replace('"_users_old"', "users")
                .replace('"__users_old"', "users")
                .replace("__users_old", "users")
                .replace("_users_old", "users")
            )
            tmp_tbl = f"_repair_{tbl}_tmp"
            cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
            col_list = ", ".join(f'"{c}"' for c in cols)
            conn.execute(f'DROP TABLE IF EXISTS "{tmp_tbl}"')
            conn.execute(f'ALTER TABLE "{tbl}" RENAME TO "{tmp_tbl}"')
            conn.execute(fixed_sql)
            conn.execute(f'INSERT INTO "{tbl}" ({col_list}) SELECT {col_list} FROM "{tmp_tbl}"')
            conn.execute(f'DROP TABLE "{tmp_tbl}"')
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.commit()

    # Orders table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            orderId         TEXT    UNIQUE NOT NULL,
            batchId         TEXT    NOT NULL,
            buyerId         INTEGER NOT NULL,
            buyerEmail      TEXT    NOT NULL,
            farmerEmail     TEXT,
            cropType        TEXT    NOT NULL,
            quantity        REAL    NOT NULL,
            unit            TEXT    NOT NULL DEFAULT 'kg',
            pricePerUnit    REAL    NOT NULL,
            totalAmount     REAL    NOT NULL,
            status          TEXT    NOT NULL DEFAULT 'Pending',
            createdAt       TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt       TEXT,
            FOREIGN KEY (batchId)  REFERENCES batches(batchId) ON DELETE RESTRICT,
            FOREIGN KEY (buyerId)  REFERENCES users(id) ON DELETE RESTRICT
        )
    """)

    # Password resets table — for forgot password OTP flow
    conn.execute("""
        CREATE TABLE IF NOT EXISTS password_resets (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            email      TEXT NOT NULL,
            otp        TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # ML predictions table — persisted quality grading history
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ml_predictions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            predictionId    TEXT UNIQUE NOT NULL,
            batchId         TEXT,
            cropName        TEXT NOT NULL,
            qualityCategory TEXT NOT NULL,
            qualityGrade    TEXT NOT NULL,
            confidence      REAL NOT NULL,
            predictedPrice  REAL,
            modelName       TEXT NOT NULL,
            modelVersion    TEXT NOT NULL,
            lowConfidence   INTEGER NOT NULL DEFAULT 0,
            predictionDate  TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # IPFS uploads metadata table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ipfs_uploads (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            batchId          TEXT,
            ipfsCid          TEXT NOT NULL,
            originalFilename TEXT,
            sha256Hash       TEXT NOT NULL,
            contentType      TEXT,
            fileSize         INTEGER,
            gatewayUrl       TEXT,
            uploadStatus     TEXT NOT NULL DEFAULT 'verified',
            storageMode      TEXT NOT NULL DEFAULT 'pinata',
            uploadTimestamp  TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Blockchain transactions table — only confirmed transactions are recorded as Confirmed
    conn.execute("""
        CREATE TABLE IF NOT EXISTS blockchain_transactions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            batchId         TEXT    NOT NULL,
            txHash          TEXT    UNIQUE NOT NULL,
            contractAddress TEXT    NOT NULL,
            networkId       INTEGER,
            blockNumber     INTEGER,
            txStatus        TEXT    NOT NULL,
            action          TEXT    NOT NULL DEFAULT 'registerBatch',
            ipfsCid         TEXT,
            registeredAt    TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Payments table — Razorpay payment lifecycle & refund tracking
    conn.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            orderId              TEXT    NOT NULL,
            buyerId              INTEGER NOT NULL,
            farmerId             INTEGER,
            razorpayOrderId      TEXT    UNIQUE NOT NULL,
            razorpayPaymentId    TEXT    UNIQUE,
            amount               REAL    NOT NULL,
            amountPaise          INTEGER NOT NULL,
            currency             TEXT    NOT NULL DEFAULT 'INR',
            paymentMethod        TEXT,
            paymentStatus        TEXT    NOT NULL DEFAULT 'Created',
            paymentMode          TEXT    NOT NULL DEFAULT 'test',
            signatureVerified    INTEGER NOT NULL DEFAULT 0,
            refundId             TEXT,
            refundAmount         REAL    NOT NULL DEFAULT 0,
            refundStatus         TEXT    NOT NULL DEFAULT 'None',
            blockchainSyncStatus TEXT    NOT NULL DEFAULT 'Pending',
            transactionTimestamp TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt            TEXT
        )
    """)

    # Payment webhook audit & idempotency logs
    conn.execute("""
        CREATE TABLE IF NOT EXISTS payment_webhook_logs (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            eventId           TEXT    UNIQUE NOT NULL,
            eventType         TEXT    NOT NULL,
            razorpayOrderId   TEXT,
            razorpayPaymentId TEXT,
            signatureVerified INTEGER NOT NULL DEFAULT 1,
            payloadJson       TEXT    NOT NULL,
            processedAt       TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # User Locations (Farmer & Buyer addresses with coordinates)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_locations (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            userId     INTEGER NOT NULL,
            roleType   TEXT    NOT NULL CHECK(roleType IN ('farmer', 'buyer')),
            label      TEXT    NOT NULL DEFAULT 'Primary',
            address    TEXT    NOT NULL,
            latitude   REAL    NOT NULL,
            longitude  REAL    NOT NULL,
            isDefault  INTEGER NOT NULL DEFAULT 1,
            confirmed  INTEGER NOT NULL DEFAULT 1,
            createdAt  TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt  TEXT,
            FOREIGN KEY (userId) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # Transporters profile & availability
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transporters (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            userId        INTEGER UNIQUE NOT NULL,
            vehicleType   TEXT    NOT NULL DEFAULT 'mini_truck',
            vehicleNumber TEXT,
            availability  TEXT    NOT NULL DEFAULT 'available',
            createdAt     TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt     TEXT,
            FOREIGN KEY (userId) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # Delivery pricing configuration (admin-configurable)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS delivery_pricing_config (
            transportType TEXT PRIMARY KEY,
            baseFee       REAL NOT NULL,
            ratePerKm     REAL NOT NULL,
            updatedBy     TEXT,
            updatedAt     TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    for t_type, b_fee, r_km in [("van", 40.0, 10.0), ("mini_truck", 50.0, 12.0), ("tractor", 60.0, 14.0), ("truck", 100.0, 18.0)]:
        conn.execute(
            "INSERT OR IGNORE INTO delivery_pricing_config (transportType, baseFee, ratePerKm) VALUES (?, ?, ?)",
            (t_type, b_fee, r_km),
        )

    # Deliveries table (tracks route estimate separately from actual GPS coordinates)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS deliveries (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            orderId              TEXT    UNIQUE NOT NULL,
            batchId              TEXT    NOT NULL,
            farmerId             INTEGER,
            buyerId              INTEGER,
            transporterId        INTEGER,
            pickupAddress        TEXT,
            pickupLat            REAL,
            pickupLng            REAL,
            dropAddress          TEXT,
            dropLat              REAL,
            dropLng              REAL,
            routeDistanceKm      REAL,
            estimatedDurationMin REAL,
            estimatedDurationText TEXT,
            estimatedCost        REAL,
            costPerKm            REAL,
            transportType        TEXT    DEFAULT 'mini_truck',
            deliveryStatus       TEXT    NOT NULL DEFAULT 'Order Confirmed',
            currentLat           REAL,
            currentLng           REAL,
            gpsPermissionGranted INTEGER NOT NULL DEFAULT 0,
            gpsUpdatedAt         TEXT,
            assignedAt           TEXT,
            pickedUpAt           TEXT,
            deliveredAt          TEXT,
            blockchainSyncStatus TEXT    DEFAULT 'Pending',
            createdAt            TEXT    NOT NULL DEFAULT (datetime('now')),
            updatedAt            TEXT
        )
    """)

    # Delivery status audit log
    conn.execute("""
        CREATE TABLE IF NOT EXISTS delivery_status_logs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            orderId       TEXT NOT NULL,
            batchId       TEXT NOT NULL,
            status        TEXT NOT NULL,
            updatedBy     INTEGER,
            updatedByRole TEXT,
            notes         TEXT,
            timestamp     TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # GPS coordinate history (kept strictly off-chain)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS delivery_gps_logs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            orderId        TEXT NOT NULL,
            transporterId  INTEGER NOT NULL,
            latitude       REAL NOT NULL,
            longitude      REAL NOT NULL,
            accuracyMeters REAL,
            recordedAt     TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Notifications table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            userId    INTEGER NOT NULL,
            orderId   TEXT,
            type      TEXT NOT NULL,
            title     TEXT NOT NULL,
            message   TEXT NOT NULL,
            isRead    INTEGER NOT NULL DEFAULT 0,
            createdAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Phase 8: Market Vegetables Catalog (20 vegetables)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_vegetables (
            cropId   TEXT PRIMARY KEY,
            cropName TEXT UNIQUE NOT NULL
        )
    """)
    veg_names = [
        "Tomato", "Potato", "Onion", "Carrot", "Cabbage", "Cauliflower",
        "Brinjal", "Capsicum", "Green Chilli", "Cucumber", "Beans", "Okra",
        "Spinach", "Radish", "Beetroot", "Pumpkin", "Bottle Gourd",
        "Bitter Gourd", "Green Peas", "Sweet Corn",
    ]
    for idx, vname in enumerate(veg_names, start=1):
        conn.execute(
            "INSERT OR IGNORE INTO market_vegetables (cropId, cropName) VALUES (?, ?)",
            (f"VEG-{idx:03d}", vname),
        )

    # Agricultural markets directory (Karnataka + expandable to all Indian states)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS agricultural_markets (
            marketId   TEXT PRIMARY KEY,
            marketName TEXT NOT NULL,
            district   TEXT,
            state      TEXT NOT NULL,
            latitude   REAL,
            longitude  REAL
        )
    """)

    # Historical & ingested vegetable market prices (standardized INR/kg)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_prices (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            cropId          TEXT NOT NULL,
            cropName        TEXT NOT NULL,
            marketId        TEXT NOT NULL,
            marketName      TEXT NOT NULL,
            district        TEXT,
            state           TEXT NOT NULL,
            priceDate       TEXT NOT NULL,
            minPrice        REAL NOT NULL,
            maxPrice        REAL NOT NULL,
            modalPrice      REAL NOT NULL,
            arrivalQuantity REAL,
            variety         TEXT,
            unit            TEXT NOT NULL DEFAULT 'INR/kg',
            source          TEXT NOT NULL,
            sourceUrl       TEXT,
            retrievalDate   TEXT NOT NULL,
            lastUpdated     TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(cropName, marketId, priceDate, source)
        )
    """)

    # Market ETL audit logs
    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_etl_logs (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            jobId             TEXT UNIQUE NOT NULL,
            source            TEXT NOT NULL,
            sourceUrl         TEXT,
            status            TEXT NOT NULL,
            recordsExtracted  INTEGER NOT NULL DEFAULT 0,
            recordsLoaded     INTEGER NOT NULL DEFAULT 0,
            duplicatesSkipped INTEGER NOT NULL DEFAULT 0,
            outliersFlagged   INTEGER NOT NULL DEFAULT 0,
            failedRecords     INTEGER NOT NULL DEFAULT 0,
            errorMessage      TEXT,
            startedAt         TEXT NOT NULL,
            finishedAt        TEXT NOT NULL
        )
    """)

    # 7-day Market Price Forecasts
    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_forecasts (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            cropName          TEXT NOT NULL,
            marketId          TEXT NOT NULL,
            modelName         TEXT NOT NULL,
            modelVersion      TEXT NOT NULL,
            mae               REAL,
            rmse              REAL,
            mape              REAL,
            r2                REAL,
            forecastDate      TEXT NOT NULL,
            dayIndex          INTEGER NOT NULL,
            predictedPrice    REAL NOT NULL,
            lowerBound        REAL,
            upperBound        REAL,
            trend             TEXT,
            dataFreshnessDate TEXT,
            createdAt         TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Multilingual AI Assistant chat history
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ai_assistant_history (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            userId        INTEGER REFERENCES users(id) ON DELETE SET NULL,
            language      TEXT NOT NULL CHECK(language IN ('en', 'kn', 'hi')),
            question      TEXT NOT NULL,
            intent        TEXT NOT NULL,
            answer        TEXT NOT NULL,
            dataUsedJson  TEXT,
            createdAt     TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # ML Model Registry table (tracks per-crop models, datasets, validation status & lifecycle)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ml_model_registry (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            cropName          TEXT NOT NULL,
            modelName         TEXT NOT NULL,
            modelVersion      TEXT NOT NULL,
            datasetVersion    TEXT,
            trainingDate      TEXT,
            validationStatus  TEXT NOT NULL DEFAULT 'pending',
            testAccuracy      REAL,
            precision         REAL,
            recall            REAL,
            f1Score           REAL,
            modelFileLocation TEXT,
            modelStatus       TEXT NOT NULL CHECK(modelStatus IN ('pending_dataset','pending_model_training','training','validation_pending','active','failed')),
            updatedAt         TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(cropName, modelName, modelVersion)
        )
    """)

    # Warehouse & Cold-Chain Management tables
    conn.execute("""
        CREATE TABLE IF NOT EXISTS warehouses (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            managerId   INTEGER NOT NULL,
            name        TEXT NOT NULL,
            location    TEXT NOT NULL,
            capacityKg  REAL NOT NULL DEFAULT 10000.0,
            createdAt   TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (managerId) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS warehouse_inventory (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            warehouseId     INTEGER NOT NULL,
            batchId         TEXT UNIQUE NOT NULL,
            quantityKg      REAL NOT NULL,
            storageStatus   TEXT NOT NULL CHECK(storageStatus IN ('Received','Stored','Dispatched')),
            temperatureC    REAL,
            humidityPct     REAL,
            sensorMode      TEXT NOT NULL DEFAULT 'manual_entry',
            alertMessage    TEXT,
            receivedAt      TEXT NOT NULL DEFAULT (datetime('now')),
            dispatchedAt    TEXT,
            updatedAt       TEXT,
            FOREIGN KEY (warehouseId) REFERENCES warehouses(id) ON DELETE CASCADE,
            FOREIGN KEY (batchId) REFERENCES batches(batchId) ON DELETE CASCADE
        )
    """)

    # Buyer Order Disputes & Resolution
    conn.execute("""
        CREATE TABLE IF NOT EXISTS disputes (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            disputeCode   TEXT UNIQUE NOT NULL,
            orderId       TEXT NOT NULL,
            batchId       TEXT NOT NULL,
            raisedById    INTEGER NOT NULL,
            reason        TEXT NOT NULL,
            status        TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open','UnderReview','Resolved','Rejected')),
            resolution    TEXT,
            resolvedById  INTEGER,
            createdAt     TEXT NOT NULL DEFAULT (datetime('now')),
            updatedAt     TEXT,
            FOREIGN KEY (orderId) REFERENCES orders(orderId) ON DELETE CASCADE,
            FOREIGN KEY (raisedById) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # System Audit Logs
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            actorId    INTEGER,
            actorRole  TEXT,
            action     TEXT NOT NULL,
            targetType TEXT NOT NULL,
            targetId   TEXT,
            details    TEXT,
            createdAt  TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # Performance indexes for common lookups
    conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_userid ON batches(userId)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_buyerid ON orders(buyerId)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_batchid ON orders(batchId)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_market_prices_crop_state_date ON market_prices(cropName, state, priceDate)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ai_assistant_userid ON ai_assistant_history(userId)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ml_registry_crop ON ml_model_registry(cropName)")

    conn.commit()
    conn.close()
