"""
Multilingual AI Assistant Service (English, Kannada, Hindi)
Strictly answers using real SQLite database records, market data, ML registry, and blockchain status.
Never fabricates agricultural prices, predictions, or batch statuses.
"""
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from database import get_connection
from ml.registry import list_registry_summary
from services.market_recommender import build_ai_assistant_summary


SUPPORTED_LANGUAGES = {
    "en": {"code": "en", "label": "English", "speechLocale": "en-IN"},
    "kn": {"code": "kn", "label": "ಕನ್ನಡ (Kannada)", "speechLocale": "kn-IN"},
    "hi": {"code": "hi", "label": "हिन्दी (Hindi)", "speechLocale": "hi-IN"},
}

CROP_KEYWORDS = {
    "Tomato": ["tomato", "tomatoes", "ಟೊಮೆಟೊ", "ಟೊಮ್ಯಾಟೊ", "टमाटर"],
    "Onion": ["onion", "onions", "ಈರುಳ್ಳಿ", "प्याज", "प्याज़"],
    "Potato": ["potato", "potatoes", "ಆಲೂಗಡ್ಡೆ", "आलू"],
    "Carrot": ["carrot", "ಕ್ಯಾರೆಟ್", "गाजर"],
    "Cabbage": ["cabbage", "ಎಲೆಕೋಸು", "पत्ता गोभी", "गोभी"],
}


def _detect_crop(question: str) -> str:
    q = question.lower()
    for crop, kws in CROP_KEYWORDS.items():
        if any(k in q for k in kws):
            return crop
    return "Tomato"


def _detect_batch_id(question: str) -> Optional[str]:
    match = re.search(r"\bAT-\d{4}-\d+\b", question.upper())
    return match.group(0) if match else None


def _detect_intent(question: str, batch_id: Optional[str]) -> str:
    q = question.lower()
    if batch_id or any(w in q for w in ["batch", "trace", "blockchain", "ipfs", "ಬ್ಯಾಚ್", "ಬ್ಲಾಕ್", "बैच", "ब्लॉकचेन"]):
        return "batch_traceability"
    if any(w in q for w in ["scheme", "pm-kisan", "pmkisan", "pmfby", "insurance", "subsidy", "yojana", "ಯೋಜನೆ", "ಸಬ್ಸಿಡಿ", "ವಿಮೆ", "योजना", "सब्सिडी", "बीमा", "किसान"]):
        return "government_schemes"
    if any(w in q for w in ["price", "market", "mandi", "apmc", "sell", "profit", "forecast", "ಬೆಲೆ", "ಮಾರುಕಟ್ಟೆ", "ಲಾಭ", "ದರ", "मंडी", "बाजार", "भाव", "कीमत", "मुनाफा"]):
        return "market_price_recommendation"
    if any(w in q for w in ["grade", "quality", "model", "fresh", "spoiled", "ml", "ಗುಣಮಟ್ಟ", "ತಾಜಾ", "ಗ್ರೇಡ್", "गुणवत्ता", "ताजा", "ग्रेड"]):
        return "quality_grading"
    if any(w in q for w in ["delivery", "order", "track", "transport", "ಡೆಲಿವರಿ", "ಆರ್ಡರ್", "ಸಾಗಣೆ", "डिलीवरी", "ऑर्डर", "परिवहन"]):
        return "delivery_tracking"
    return "general_overview"


def _format_schemes_answer(lang: str) -> Dict[str, Any]:
    schemes = [
        "PM-KISAN (pmkisan.gov.in)",
        "PMFBY Crop Insurance (pmfby.gov.in)",
        "eNAM National Agriculture Market (enam.gov.in)",
        "Karnataka Raitha Siri / APMC Support (raitamitra.karnataka.gov.in)",
    ]
    if lang == "kn":
        ans = (
            "ಪ್ರಮುಖ ಕೃಷಿ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು (ಅಧಿಕೃತ ಪೋರ್ಟಲ್ ಮೂಲಕ ಅರ್ಹತೆ ಪರಿಶೀಲಿಸಿ): "
            "1) PM-KISAN (pmkisan.gov.in), 2) PMFBY ಬೆಳೆ ವಿಮೆ (pmfby.gov.in), "
            "3) eNAM ರಾಷ್ಟ್ರೀಯ ಕೃಷಿ ಮಾರುಕಟ್ಟೆ (enam.gov.in), 4) ಕರ್ನಾಟಕ ರೈತ ಸಿರಿ (raitamitra.karnataka.gov.in). "
            "ಸೂಚನೆ: ನಿಮ್ಮ ವೈಯಕ್ತಿಕ ಅರ್ಹತೆಯನ್ನು ಅಧಿಕೃತ ಸರ್ಕಾರಿ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ಮಾತ್ರ ದೃಢೀಕರಿಸಿಕೊಳ್ಳಿ."
        )
    elif lang == "hi":
        ans = (
            "प्रमुख सरकारी कृषि योजनाएं (कृपया आधिकारिक पोर्टल पर पात्रता जांचें): "
            "1) PM-KISAN (pmkisan.gov.in), 2) PMFBY फसल बीमा (pmfby.gov.in), "
            "3) eNAM राष्ट्रीय कृषि बाजार (enam.gov.in), 4) राज्य APMC सहायता। "
            "नोट: व्यक्तिगत पात्रता की पुष्टि केवल आधिकारिक सरकारी पोर्टल पर करें।"
        )
    else:
        ans = (
            "Major Public Agricultural Schemes (verify eligibility on official portals): "
            "1) PM-KISAN (pmkisan.gov.in), 2) PMFBY Crop Insurance (pmfby.gov.in), "
            "3) eNAM National Agriculture Market (enam.gov.in), 4) Karnataka Raitha Siri (raitamitra.karnataka.gov.in). "
            "Note: AgriTrust-ML does not determine individual scheme eligibility."
        )
    return {"answer": ans, "dataUsed": {"schemes": schemes}}


def _format_market_answer(lang: str, crop: str, summary: Dict[str, Any]) -> str:
    best = summary.get("bestNetRevenueMarket")
    highest = summary.get("highestModalPriceMarket")
    latest_price = summary.get("latestPrice")
    latest_date = summary.get("latestPriceDate")
    forecast = summary.get("sevenDayForecast") or []
    source = summary.get("dataSource") or "AGMARKNET"

    if not best and latest_price is None:
        if lang == "kn":
            return f"{crop} ಬೆಳೆಗೆ ಪ್ರಸ್ತುತ ಡೇಟಾಬೇಸ್‌ನಲ್ಲಿ ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ದಾಖಲೆಗಳು ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಮೊದಲು ಮಾರುಕಟ್ಟೆ ಡೇಟಾ ETL ಚಾಲನೆ ಮಾಡಿ."
        if lang == "hi":
            return f"{crop} के लिए अभी डेटाबेस में मंडी भाव उपलब्ध नहीं हैं। कृपया पहले मार्केट डेटा ETL सिंक चलाएं।"
        return f"No market price records are currently stored for {crop} in SQLite. Please run the Market ETL sync first."

    market_name = best["marketName"] if best else "Karnataka APMC"
    modal_price = best["modalPricePerKg"] if best else latest_price
    dist_km = best["distanceKm"] if best else "N/A"
    net_rev = best["estimatedNetRevenue"] if best else "N/A"
    next_fc = (forecast[0].get("forecastPrice") or forecast[0].get("predictedPrice")) if forecast else None
    high_name = highest["marketName"] if highest else market_name
    high_price = highest["modalPricePerKg"] if highest else modal_price

    if lang == "kn":
        fc_txt = f" ಮುಂದಿನ ದಿನದ ಮುನ್ಸೂಚನೆ: ₹{next_fc}/kg." if next_fc is not None else ""
        return (
            f"{crop} ಮಾರುಕಟ್ಟೆ ಮಾಹಿತಿ ({source}, ಇತ್ತೀಚಿನ ದಿನಾಂಕ: {latest_date}): "
            f"ಅತ್ಯುತ್ತಮ ನಿವ್ವಳ ಆದಾಯದ ಮಾರುಕಟ್ಟೆ {market_name} ({dist_km} ಕಿ.ಮೀ ದೂರ) — ಮಾದರಿ ಬೆಲೆ ₹{modal_price}/kg, "
            f"500 ಕೆ.ಜಿ.ಗೆ ಅಂದಾಜು ನಿವ್ವಳ ಆದಾಯ ₹{net_rev}. ಗರಿಷ್ಠ ಬೆಲೆ ಮಾರುಕಟ್ಟೆ: {high_name} (₹{high_price}/kg).{fc_txt} "
            f"(ಸೂಚನೆ: ಅಂದಾಜು ಲಾಭ ಖಾತರಿಯಲ್ಲ, ಸಾರಿಗೆ ವೆಚ್ಚ ಬದಲಾಗಬಹುದು.)"
        )
    if lang == "hi":
        fc_txt = f" अगले दिन का अनुमानित भाव: ₹{next_fc}/kg." if next_fc is not None else ""
        return (
            f"{crop} मंडी जानकारी ({source}, नवीनतम तिथि: {latest_date}): "
            f"सबसे बेहतर शुद्ध आय वाली मंडी {market_name} ({dist_km} किमी दूर) — मॉडल भाव ₹{modal_price}/kg, "
            f"500 किग्रा पर अनुमानित शुद्ध आय ₹{net_rev}. सबसे अधिक मॉडल भाव: {high_name} (₹{high_price}/kg).{fc_txt} "
            f"(नोट: यह ऐतिहासिक डेटा पर आधारित अनुमान है, गारंटीकृत आय नहीं।)"
        )
    fc_txt = f" Next-day forecast: ₹{next_fc}/kg." if next_fc is not None else ""
    return (
        f"{crop} Market Intelligence ({source}, latest date: {latest_date}): "
        f"Best net-revenue market is {market_name} ({dist_km} km away) at modal price ₹{modal_price}/kg "
        f"(estimated net revenue ₹{net_rev} for 500 kg). Highest modal price market: {high_name} (₹{high_price}/kg).{fc_txt} "
        f"Note: Revenue estimates are historical/model projections and not guaranteed income."
    )


def _format_batch_answer(lang: str, conn, batch_id: Optional[str]) -> Dict[str, Any]:
    if batch_id:
        row = conn.execute(
            "SELECT batchId, cropType, quantity, unit, grade, status, location, ipfsCid, blockchainTxHash FROM batches WHERE batchId = ?",
            (batch_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT batchId, cropType, quantity, unit, grade, status, location, ipfsCid, blockchainTxHash FROM batches ORDER BY id DESC LIMIT 1"
        ).fetchone()

    if not row:
        if lang == "kn":
            return {"answer": "ದಾಖಲೆಯಲ್ಲಿ ಯಾವುದೇ ಬ್ಯಾಚ್ ಕಂಡುಬಂದಿಲ್ಲ.", "dataUsed": {}}
        if lang == "hi":
            return {"answer": "डेटाबेस में कोई बैच रिकॉर्ड नहीं मिला।", "dataUsed": {}}
        return {"answer": "No matching batch record was found in the database.", "dataUsed": {}}

    b = dict(row)
    chain_info = None
    try:
        from services.blockchain import get_batch_from_chain
        chain_info = get_batch_from_chain(b["batchId"])
    except Exception:
        chain_info = None

    chain_status = "Verified on-chain" if (chain_info and chain_info.get("found")) else "Database recorded (chain unavailable or not anchored)"
    if lang == "kn":
        ans = (
            f"ಬ್ಯಾಚ್ {b['batchId']} ({b['cropType']}, {b['quantity']} {b['unit']}): "
            f"ಗುಣಮಟ್ಟ '{b['grade']}', ಪ್ರಸ್ತುತ ಸ್ಥಿತಿ '{b['status']}', ಸ್ಥಳ: {b['location']}. "
            f"IPFS CID: {b['ipfsCid'] or 'ಇಲ್ಲ'}, ಬ್ಲಾಕ್‌ಚೈನ್: {b['blockchainTxHash'] or 'ದಾಖಲಾಗಿಲ್ಲ'}."
        )
    elif lang == "hi":
        ans = (
            f"बैच {b['batchId']} ({b['cropType']}, {b['quantity']} {b['unit']}): "
            f"गुणवत्ता '{b['grade']}', वर्तमान स्थिति '{b['status']}', स्थान: {b['location']}। "
            f"IPFS CID: {b['ipfsCid'] or 'उपलब्ध नहीं'}, ब्लॉकचेन Tx: {b['blockchainTxHash'] or 'अनुपलब्ध'}।"
        )
    else:
        ans = (
            f"Batch {b['batchId']} ({b['cropType']}, {b['quantity']} {b['unit']}): "
            f"Grade '{b['grade']}', status '{b['status']}', location {b['location']}. "
            f"IPFS CID: {b['ipfsCid'] or 'N/A'}, Blockchain status: {chain_status}."
        )
    return {"answer": ans, "dataUsed": {"batch": b, "onChainFound": bool(chain_info and chain_info.get("found"))}}


def _format_quality_answer(lang: str) -> Dict[str, Any]:
    reg = list_registry_summary()
    active = [c["cropName"] for c in reg["crops"] if c.get("modelAvailable")]
    pending_count = reg["totalCrops"] - len(active)
    if lang == "kn":
        ans = (
            f"ML ಗುಣಮಟ್ಟ ಪರಿಶೀಲನೆ: ಪ್ರಸ್ತುತ {', '.join(active)} ಬೆಳೆಗೆ ತರಬೇತಿ ಪಡೆದ ಮಾದರಿ ಸಕ್ರಿಯವಾಗಿದೆ "
            f"(ResNet50 / EfficientNetB0 — Fresh, Moderate, Spoiled). ಉಳಿದ {pending_count} ತರಕಾರಿಗಳು "
            f"ಪಟ್ಟಿ ಮಾಡಲಾಗಿದ್ದು ತರಬೇತಿಗಾಗಿ ಬಾಕಿ ಇವೆ."
        )
    elif lang == "hi":
        ans = (
            f"ML गुणवत्ता जांच: वर्तमान में {', '.join(active)} फसल के लिए प्रशिक्षित मॉडल सक्रिय है "
            f"(ResNet50 / EfficientNetB0 — Fresh, Moderate, Spoiled)। शेष {pending_count} सब्जियां "
            f"कैटलॉग में हैं और मॉडल प्रशिक्षण के लिए प्रतीक्षारत हैं।"
        )
    else:
        ans = (
            f"ML Quality Grading: Active trained classifier is enabled for {', '.join(active)} "
            f"(Fresh, Moderate, Spoiled). The remaining {pending_count} vegetables are cataloged as pending model training."
        )
    return {"answer": ans, "dataUsed": {"activeCrops": active, "totalCataloged": reg["totalCrops"]}}


def _format_delivery_answer(lang: str, conn, user_id: Optional[int]) -> Dict[str, Any]:
    if user_id:
        row = conn.execute(
            """
            SELECT d.deliveryCode, d.orderId, d.status, d.distanceKm, d.estimatedDeliveryFee, d.estimatedEtaMinutes
            FROM deliveries d
            JOIN orders o ON o.orderId = d.orderId
            WHERE o.buyerId = ? OR d.farmerId = ?
            ORDER BY d.id DESC LIMIT 1
            """,
            (user_id, user_id),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT deliveryCode, orderId, status, distanceKm, estimatedDeliveryFee, estimatedEtaMinutes FROM deliveries ORDER BY id DESC LIMIT 1"
        ).fetchone()

    if not row:
        if lang == "kn":
            return {"answer": "ಸದ್ಯಕ್ಕೆ ಯಾವುದೇ ಸಕ್ರಿಯ ಡೆಲಿವರಿ ಟ್ರ್ಯಾಕಿಂಗ್ ದಾಖಲೆ ಕಂಡುಬಂದಿಲ್ಲ.", "dataUsed": {}}
        if lang == "hi":
            return {"answer": "अभी कोई सक्रिय डिलीवरी ट्रैकिंग रिकॉर्ड उपलब्ध नहीं है।", "dataUsed": {}}
        return {"answer": "No delivery tracking record is available yet.", "dataUsed": {}}

    d = dict(row)
    if lang == "kn":
        ans = (
            f"ಡೆಲಿವರಿ {d['deliveryCode']} (ಆರ್ಡರ್ {d['orderId']}): ಸ್ಥಿತಿ '{d['status']}', "
            f"ದೂರ {d['distanceKm']} ಕಿ.ಮೀ, ಅಂದಾಜು ಶುಲ್ಕ ₹{d['estimatedDeliveryFee']}, "
            f"ಅಂದಾಜು ಸಮಯ {d['estimatedEtaMinutes']} ನಿಮಿಷಗಳು."
        )
    elif lang == "hi":
        ans = (
            f"डिलीवरी {d['deliveryCode']} (ऑर्डर {d['orderId']}): स्थिति '{d['status']}', "
            f"दूरी {d['distanceKm']} किमी, अनुमानित शुल्क ₹{d['estimatedDeliveryFee']}, "
            f"अनुमानित समय {d['estimatedEtaMinutes']} मिनट।"
        )
    else:
        ans = (
            f"Delivery {d['deliveryCode']} (Order {d['orderId']}): Status '{d['status']}', "
            f"distance {d['distanceKm']} km, delivery fee ₹{d['estimatedDeliveryFee']}, ETA {d['estimatedEtaMinutes']} mins."
        )
    return {"answer": ans, "dataUsed": {"delivery": d}}


def _format_overview_answer(lang: str, conn) -> Dict[str, Any]:
    batches_cnt = conn.execute("SELECT COUNT(*) FROM batches WHERE status = 'Available'").fetchone()[0]
    market_cnt = conn.execute("SELECT COUNT(*) FROM market_prices").fetchone()[0]
    if lang == "kn":
        ans = (
            f"AgriTrust-ML ಸಹಾಯಕ ಸ್ವಾಗತ! ಪ್ರಸ್ತುತ {batches_cnt} ಬ್ಯಾಚ್‌ಗಳು ಖರೀದಿಗೆ ಲಭ್ಯವಿವೆ ಮತ್ತು "
            f"{market_cnt} ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ದಾಖಲೆಗಳಿವೆ. ನೀವು ಟೊಮೆಟೊ/ಈರುಳ್ಳಿ ಬೆಲೆ, ಉತ್ತಮ ಮಾರುಕಟ್ಟೆ, "
            f"ಬ್ಯಾಚ್ ಟ್ರೇಸಿಂಗ್ (ಉದಾ: AT-2026-0001) ಅಥವಾ ಡೆಲಿವರಿ ಸ್ಥಿತಿ ಕೇಳಬಹುದು."
        )
    elif lang == "hi":
        ans = (
            f"AgriTrust-ML सहायक में आपका स्वागत है! वर्तमान में {batches_cnt} बैच बिक्री के लिए उपलब्ध हैं "
            f"और {market_cnt} मंडी भाव रिकॉर्ड हैं। आप टमाटर/प्याज का भाव, बेस्ट मंडी सुझाव, "
            f"बैच ट्रैकिंग (जैसे AT-2026-0001) या डिलीवरी स्टेटस पूछ सकते हैं।"
        )
    else:
        ans = (
            f"Welcome to the AgriTrust-ML Assistant! Currently {batches_cnt} batches are available and "
            f"{market_cnt} verified AGMARKNET market records are indexed. Ask about Tomato/Onion prices, "
            f"best APMC profit recommendations, batch traceability (e.g. AT-2026-0001), or delivery tracking."
        )
    return {"answer": ans, "dataUsed": {"availableBatches": batches_cnt, "marketRecords": market_cnt}}


def ask_multilingual_assistant(
    question: str,
    language: str = "en",
    user_id: Optional[int] = None,
    farmer_lat: float = 13.1367,
    farmer_lng: float = 78.1291,
    quantity_kg: float = 500.0,
) -> Dict[str, Any]:
    """Process a user query in English ('en'), Kannada ('kn'), or Hindi ('hi') using real DB state."""
    lang = language if language in SUPPORTED_LANGUAGES else "en"
    clean_q = (question or "").strip()
    batch_id = _detect_batch_id(clean_q)
    intent = _detect_intent(clean_q, batch_id)
    crop = _detect_crop(clean_q)

    conn = get_connection()
    try:
        if intent == "market_price_recommendation":
            summary = build_ai_assistant_summary(
                vegetable=crop,
                farmer_lat=farmer_lat,
                farmer_lng=farmer_lng,
                quantity_kg=quantity_kg,
                state="Karnataka",
            )
            answer = _format_market_answer(lang, crop, summary)
            data_used = {"crop": crop, "summary": summary}
        elif intent == "batch_traceability":
            res = _format_batch_answer(lang, conn, batch_id)
            answer = res["answer"]
            data_used = res["dataUsed"]
        elif intent == "government_schemes":
            res = _format_schemes_answer(lang)
            answer = res["answer"]
            data_used = res["dataUsed"]
        elif intent == "quality_grading":
            res = _format_quality_answer(lang)
            answer = res["answer"]
            data_used = res["dataUsed"]
        elif intent == "delivery_tracking":
            res = _format_delivery_answer(lang, conn, user_id)
            answer = res["answer"]
            data_used = res["dataUsed"]
        else:
            res = _format_overview_answer(lang, conn)
            answer = res["answer"]
            data_used = res["dataUsed"]

        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO ai_assistant_history (userId, language, question, intent, answer, dataUsedJson, createdAt)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, lang, clean_q, intent, answer, json.dumps(data_used, default=str), now_iso),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "language": lang,
        "languageLabel": SUPPORTED_LANGUAGES[lang]["label"],
        "speechLocale": SUPPORTED_LANGUAGES[lang]["speechLocale"],
        "intent": intent,
        "answer": answer,
        "dataUsed": data_used,
        "generatedAt": now_iso,
    }
