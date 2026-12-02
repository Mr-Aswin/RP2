import re

from rapidfuzz import fuzz
from app.db.database import SessionLocal
from app.db.models import Product, Recall, ProductRecallMatch
from app.schemas import ProductCreate

_MODEL_NOISE_PREFIX = re.compile(r"^(?:models?|numbers?|no\.?)\s+", re.IGNORECASE)


def normalize_text(value):
    """Convert text into a consistent lowercase format for comparison."""
    if not value:
        return ""
    return str(value).strip().lower()


def _clean_model_for_compare(value):
    text = normalize_text(value)
    if not text:
        return ""
    return _MODEL_NOISE_PREFIX.sub("", text).strip()


def compare_text(value1, value2):
    """Calculate similarity (0-100) between two brand or product name strings."""
    text1 = normalize_text(value1)
    text2 = normalize_text(value2)
    if not text1 or not text2:
        return 0
    if text1 == text2:
        return 100

    tokens1 = re.findall(r"[a-z0-9]+", text1)
    tokens2 = re.findall(r"[a-z0-9]+", text2)

    # Recognize a short brand name inside a longer manufacturer name
    if len(tokens1) == 1 and tokens1[0] in tokens2:
        return 100
    if len(tokens2) == 1 and tokens2[0] in tokens1:
        return 100

    best = fuzz.token_sort_ratio(text1, text2)

    # Handle minor spelling variations or multi-word brands inside long CPSC manufacturer strings
    # (e.g. "Samsng" vs "Samsung Electronics America Inc., of Ridgefield Park, NJ")
    if len(tokens1) == 1 and len(tokens1[0]) >= 3:
        for tok in tokens2:
            if len(tok) >= 3:
                best = max(best, fuzz.ratio(tokens1[0], tok))
    elif len(tokens2) == 1 and len(tokens2[0]) >= 3:
        for tok in tokens1:
            if len(tok) >= 3:
                best = max(best, fuzz.ratio(tokens2[0], tok))
    elif 1 < len(tokens1) <= 3 and len(tokens2) >= len(tokens1):
        n = len(tokens1)
        phrase1 = " ".join(tokens1)
        for i in range(len(tokens2) - n + 1):
            window = " ".join(tokens2[i : i + n])
            best = max(best, fuzz.token_sort_ratio(phrase1, window))

    return best


def compare_model_numbers(product_model, recall_models):
    """Compare a product model number against recall model numbers (0-100)."""
    product_model = _clean_model_for_compare(product_model)
    if not product_model or not recall_models:
        return 0
    product_compact = re.sub(r"[\s\-]+", "", product_model)
    best_score = 0
    for recall_model in recall_models:
        recall_model = _clean_model_for_compare(recall_model)
        if not recall_model:
            continue
        if product_model == recall_model:
            return 100

        recall_compact = re.sub(r"[\s\-]+", "", recall_model)
        if product_compact and product_compact == recall_compact:
            best_score = max(best_score, 98)
            continue

        # Check partial model number matching
        if min(len(product_model), len(recall_model)) >= 4:
            if product_model in recall_model or recall_model in product_model:
                score = 95
            else:
                score = fuzz.ratio(product_model, recall_model)
        else:
            score = fuzz.ratio(product_model, recall_model)
        best_score = max(best_score, score)
    return best_score


def calculate_similarity(product, recall):
    """Calculate overall weighted product-to-recall similarity in [0.0, 1.0]."""
    brand_score = compare_text(product.brand, recall.manufacturer)
    model_score = compare_model_numbers(product.model_number, recall.model_numbers)
    name_score = compare_text(product.product_name, recall.product_name)

    scores = [
        (brand_score, 0.4),
        (model_score, 0.4),
        (name_score, 0.2),
    ]
    available_score = [
        (score, weight)
        for score, weight in scores
        if score > 0
    ]

    if not available_score:
        return 0
    total_weight = sum(weight for _, weight in available_score)
    overall_score = sum(
        score * weight for score, weight in available_score
    ) / total_weight
    return round(overall_score / 100, 4)


def match_product_to_recalls(product, db=None):
    """Find and save potential recall matches for a product."""
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True

    try:
        recalls = db.query(Recall).all()
        result = []
        pending_entries = []
        has_product_model = bool(_clean_model_for_compare(getattr(product, "model_number", None)))

        for recall in recalls:
            brand_score = compare_text(
                product.brand,
                recall.manufacturer,
            )
            model_score = compare_model_numbers(
                product.model_number,
                recall.model_numbers,
            )
            name_score = compare_text(
                product.product_name,
                recall.product_name,
            )

            has_recall_models = bool(
                recall.model_numbers
                and any(_clean_model_for_compare(m) for m in recall.model_numbers)
            )

            # Avoid weak or unrelated matches
            if brand_score < 85:
                continue
            if has_product_model and has_recall_models:
                if model_score < 80:
                    continue
            elif model_score < 80 and name_score < 90:
                continue

            similarity = calculate_similarity(product, recall)

            match_record = None
            # Save only when the product already exists in the database
            if getattr(product, "id", None) is not None:
                existing_match = db.query(ProductRecallMatch).filter_by(
                    product_id=product.id,
                    recall_id=recall.id,
                ).first()

                if existing_match:
                    match_record = existing_match
                else:
                    match_record = ProductRecallMatch(
                        product_id=product.id,
                        recall_id=recall.id,
                        similarity_score=similarity,
                        match_status="pending_review",
                    )
                    db.add(match_record)

            entry = {
                "match_id": match_record.id if match_record else None,
                "recall_id": recall.id,
                "external_recall_id": recall.external_recall_id,
                "product_name": recall.product_name,
                "manufacturer": recall.manufacturer,
                "model_numbers": recall.model_numbers,
                "recall_date": recall.recall_date,
                "hazard_description": recall.hazard_description,
                "remedy": recall.remedy,
                "similarity_score": similarity,
                "match_status": match_record.match_status if match_record else "pending_review",
                "source_url": recall.source_url,
            }
            result.append(entry)
            pending_entries.append((entry, match_record))

        if getattr(product, "id", None) is not None:
            db.commit()
            for entry, match_record in pending_entries:
                if match_record is not None:
                    entry["match_id"] = match_record.id

        result.sort(key=lambda item: item["similarity_score"], reverse=True)
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        if should_close:
            db.close()