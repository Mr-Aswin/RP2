"""
ProofGuard - Document & Product Persistence Service
Author: Aswin (Team Lead) / Integration

Provides operations to persist uploaded documents and extracted product information
into SQLite database, retrieve metrics, and fetch recent records.
"""

from pathlib import Path
from typing import Any
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session, joinedload

from app.db.database import SessionLocal
from app.db.models import Document, Product, Recall, ProductRecallMatch, Evidence
from app.schemas import ProductCreate


def save_processed_document(
    file_name: str,
    file_path: str,
    document_type: str | None,
    extracted_text: str | None,
    product_data: ProductCreate | dict[str, Any] | None = None,
    session: Session | None = None,
) -> tuple[Document, Product | None]:
    """
    Persist an uploaded document and its extracted product metadata to the database.
    Links the document to the product.
    """
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        db_product = None
        if product_data:
            if isinstance(product_data, ProductCreate):
                data_dict = product_data.model_dump()
            elif isinstance(product_data, dict):
                data_dict = product_data
            else:
                data_dict = None

            # Only create product record if at least one identifying field is present
            if data_dict and any(data_dict.values()):
                db_product = Product(
                    product_name=data_dict.get("product_name"),
                    brand=data_dict.get("brand"),
                    model_number=data_dict.get("model_number"),
                    serial_number=data_dict.get("serial_number"),
                    product_category=data_dict.get("product_category"),
                )
                session.add(db_product)
                session.flush()  # populate db_product.id

        doc = Document(
            product_id=db_product.id if db_product else None,
            file_name=file_name,
            file_path=str(file_path),
            document_type=document_type,
            extracted_text=extracted_text,
        )
        session.add(doc)
        session.commit()
        session.refresh(doc)
        if db_product:
            session.refresh(db_product)

        return doc, db_product
    except Exception:
        session.rollback()
        raise
    finally:
        if should_close:
            session.close()


def save_manual_product(
    product_data: ProductCreate,
    session: Session | None = None,
) -> Product:
    """Persist product details entered manually, without creating a document record."""
    data = {
        key: value.strip() if isinstance(value, str) and value.strip() else None
        for key, value in product_data.model_dump().items()
    }
    if not data.get("brand") or not (data.get("product_name") or data.get("model_number")):
        raise ValueError("Enter a brand and either a product name or model number.")

    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        product = Product(**data)
        session.add(product)
        session.commit()
        session.refresh(product)
        return product
    except Exception:
        session.rollback()
        raise
    finally:
        if should_close:
            session.close()


def get_dashboard_metrics(session: Session | None = None) -> dict[str, int]:
    """Retrieve summary counts for documents, processed items, products, and recalls."""
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        doc_count = session.scalar(select(func.count(Document.id))) or 0
        processed_count = session.scalar(
            select(func.count(Document.id)).where(Document.extracted_text.isnot(None))
        ) or 0
        product_count = session.scalar(select(func.count(Product.id))) or 0
        recall_count = session.scalar(select(func.count(Recall.id))) or 0
        match_count = session.scalar(select(func.count(ProductRecallMatch.id))) or 0

        return {
            "uploaded_documents": doc_count,
            "processed_documents": processed_count,
            "products_extracted": product_count,
            "recalls_available": recall_count,
            "recall_matches": match_count,
        }
    finally:
        if should_close:
            session.close()


def get_recent_documents(limit: int = 10, session: Session | None = None) -> list[Document]:
    """Fetch the most recently uploaded documents."""
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        stmt = select(Document).order_by(desc(Document.uploaded_at)).limit(limit)
        return list(session.scalars(stmt).all())
    finally:
        if should_close:
            session.close()


def get_recent_products(limit: int = 10, session: Session | None = None) -> list[Product]:
    """Fetch the most recently extracted products."""
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        stmt = select(Product).order_by(desc(Product.created_at)).limit(limit)
        return list(session.scalars(stmt).all())
    finally:
        if should_close:
            session.close()


def get_available_recalls(
    limit: int = 50,
    search_query: str | None = None,
    session: Session | None = None,
) -> list[Recall]:
    """Fetch available recall records, optionally filtered by keyword."""
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        stmt = select(Recall).order_by(desc(Recall.created_at))
        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            stmt = stmt.where(
                (Recall.product_name.ilike(q))
                | (Recall.manufacturer.ilike(q))
                | (Recall.external_recall_id.ilike(q))
                | (Recall.hazard_description.ilike(q))
            )
        stmt = stmt.limit(limit)
        return list(session.scalars(stmt).all())
    finally:
        if should_close:
            session.close()


def get_recent_recall_matches(
    limit: int = 15,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Fetch recent product-recall matches with linked product and recall details."""
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        stmt = (
            select(ProductRecallMatch)
            .options(
                joinedload(ProductRecallMatch.product),
                joinedload(ProductRecallMatch.recall),
            )
            .order_by(desc(ProductRecallMatch.created_at), desc(ProductRecallMatch.id))
            .limit(limit)
        )
        matches = session.scalars(stmt).unique().all()
        results = []
        for m in matches:
            results.append({
                "match_id": m.id,
                "product_id": m.product_id,
                "product_name": m.product.product_name if m.product else None,
                "brand": m.product.brand if m.product else None,
                "model_number": m.product.model_number if m.product else None,
                "recall_id": m.recall_id,
                "external_recall_id": m.recall.external_recall_id if m.recall else None,
                "recall_product_name": m.recall.product_name if m.recall else None,
                "manufacturer": m.recall.manufacturer if m.recall else None,
                "recall_date": m.recall.recall_date if m.recall else None,
                "similarity_score": m.similarity_score,
                "match_status": m.match_status,
                "source_url": m.recall.source_url if m.recall else None,
                "created_at": m.created_at,
            })
        return results
    finally:
        if should_close:
            session.close()


def get_product_recall_details(
    product_id: int,
    session: Session | None = None,
) -> dict[str, Any] | None:
    """Retrieve a product, its documents, recall matches, and saved evidence."""
    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        stmt = (
            select(Product)
            .options(
                joinedload(Product.documents),
                joinedload(Product.matches).joinedload(ProductRecallMatch.recall),
                joinedload(Product.matches)
                .joinedload(ProductRecallMatch.evidence)
                .joinedload(Evidence.document),
            )
            .where(Product.id == product_id)
        )
        product = session.scalars(stmt).unique().first()
        if not product:
            return None

        matches_data = []
        sorted_matches = sorted(
            product.matches,
            key=lambda m: (m.similarity_score or 0.0, m.id),
            reverse=True,
        )
        for m in sorted_matches:
            ev_list = [
                {
                    "id": ev.id,
                    "match_id": ev.match_id,
                    "document_id": ev.document_id,
                    "document_name": ev.document.file_name if ev.document else None,
                    "evidence_text": ev.evidence_text,
                    "evidence_type": ev.evidence_type,
                    "source_url": ev.source_url,
                }
                for ev in m.evidence
            ]
            matches_data.append({
                "match_id": m.id,
                "recall_id": m.recall_id,
                "external_recall_id": m.recall.external_recall_id if m.recall else None,
                "recall_product_name": m.recall.product_name if m.recall else None,
                "manufacturer": m.recall.manufacturer if m.recall else None,
                "model_numbers": m.recall.model_numbers if m.recall else [],
                "recall_date": m.recall.recall_date if m.recall else None,
                "hazard_description": m.recall.hazard_description if m.recall else None,
                "remedy": m.recall.remedy if m.recall else None,
                "source_url": m.recall.source_url if m.recall else None,
                "similarity_score": m.similarity_score,
                "match_status": m.match_status,
                "evidence": ev_list,
            })

        return {
            "product": {
                "id": product.id,
                "product_name": product.product_name,
                "brand": product.brand,
                "model_number": product.model_number,
                "serial_number": product.serial_number,
                "product_category": product.product_category,
                "created_at": product.created_at,
            },
            "documents": [
                {
                    "id": d.id,
                    "file_name": d.file_name,
                    "document_type": d.document_type,
                    "uploaded_at": d.uploaded_at,
                }
                for d in product.documents
            ],
            "matches": matches_data,
        }
    finally:
        if should_close:
            session.close()


def run_recall_matching_and_evidence(
    product_id: int,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Run RapidFuzz matching and evidence persistence for a saved product."""
    from app.matching.matcher import match_product_to_recalls
    from app.rag.evidence_retriever import retrieve_and_save_evidence

    should_close = False
    if session is None:
        session = SessionLocal()
        should_close = True

    try:
        product = session.get(Product, product_id)
        if not product:
            raise ValueError(f"Product {product_id} not found")

        matches = match_product_to_recalls(product, db=session)
        for m in matches:
            match_id = m.get("match_id")
            if match_id is not None:
                retrieve_and_save_evidence(match_id=match_id, db=session)
        return matches
    finally:
        if should_close:
            session.close()
