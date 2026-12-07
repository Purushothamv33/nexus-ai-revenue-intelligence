"""Private document chat: PDF ingestion, chunking, embeddings, and grounded answers."""
import io

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.services.llm import chat, embed

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
EMBED_BATCH = 64


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    chunks = []
    step = size - overlap
    start = 0
    while start < len(text):
        chunks.append(text[start : start + size])
        if start + size >= len(text):
            break
        start += step
    return chunks


def ingest_pdf(db: Session, tenant_id: int, filename: str, data: bytes) -> dict:
    try:
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:
        raise ValueError("Could not read this PDF.") from exc

    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("No extractable text was found in this PDF. Scanned PDFs need OCR first.")

    document = Document(tenant_id=tenant_id, filename=filename)
    db.add(document)
    db.flush()

    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start : start + EMBED_BATCH]
        vectors = embed(batch)
        for offset, (content, vector) in enumerate(zip(batch, vectors)):
            db.add(
                DocumentChunk(
                    tenant_id=tenant_id,
                    document_id=document.id,
                    chunk_index=start + offset,
                    content=content,
                    embedding=vector,
                )
            )

    db.commit()
    return {"document_id": document.id, "filename": filename, "chunks": len(chunks)}


def answer_question(db: Session, tenant_id: int, question: str, k: int = 4) -> dict:
    query_vector = embed([question])[0]
    rows = db.execute(
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.tenant_id == tenant_id)
        .order_by(DocumentChunk.embedding.cosine_distance(query_vector))
        .limit(k)
    ).all()

    if not rows:
        return {"answer": "No documents have been uploaded yet.", "sources": []}

    context = "\n\n".join(
        f"[{i}] ({filename}, chunk {chunk.chunk_index})\n{chunk.content}"
        for i, (chunk, filename) in enumerate(rows, start=1)
    )
    answer = chat(
        [
            {
                "role": "system",
                "content": (
                    "Answer using only the numbered context. Cite sources inline as [n]. "
                    "If the context does not contain the answer, say so plainly."
                ),
            },
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
        ]
    )
    sources = [
        {"ref": i, "filename": filename, "chunk_index": chunk.chunk_index}
        for i, (chunk, filename) in enumerate(rows, start=1)
    ]
    return {"answer": answer, "sources": sources}
