"""Stable chunks from anchored sections: structure first, size second, reproducible ids."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from auto_ontology.harness.rag.parse import Section

MAX_CHARS = 1000
MAX_CHUNKS = 2000


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    ordinal: int
    anchor: str
    anchor_kind: str
    section_title: str
    text: str
    content_hash: str


def chunk_id(
    tenant_id: str, document_id: str, version: str, anchor: str, ordinal: int
) -> str:
    raw = f"{tenant_id}\x1f{document_id}\x1f{version}\x1f{anchor}\x1f{ordinal}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _pieces(text: str) -> list[str]:
    """Paragraphs, and sentences of a paragraph that alone is too long."""
    out: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= MAX_CHARS:
            out.append(para)
            continue
        buf = ""
        for sentence in re.split(r"(?<=[.!?;])\s+", para):
            while len(sentence) > MAX_CHARS:  # a single run-on "sentence": hard split
                out.append(sentence[:MAX_CHARS])
                sentence = sentence[MAX_CHARS:]
            if buf and len(buf) + 1 + len(sentence) > MAX_CHARS:
                out.append(buf)
                buf = sentence
            else:
                buf = f"{buf} {sentence}".strip()
        if buf:
            out.append(buf)
    return out


def make_chunks(
    sections: list[Section], *, tenant_id: str, document_id: str, version: str
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in sections:
        buf = ""
        groups: list[str] = []
        for piece in _pieces(sec.text):
            if buf and len(buf) + 2 + len(piece) > MAX_CHARS:
                groups.append(buf)
                buf = piece
            else:
                buf = f"{buf}\n\n{piece}".strip()
        if buf:
            groups.append(buf)
        for body in groups:
            ordinal = len(chunks)
            text = f"[{sec.title}]\n{body}" if sec.title else body
            chunks.append(
                Chunk(
                    chunk_id=chunk_id(
                        tenant_id, document_id, version, sec.anchor, ordinal
                    ),
                    ordinal=ordinal,
                    anchor=sec.anchor,
                    anchor_kind=sec.anchor_kind,
                    section_title=sec.title,
                    text=text,
                    content_hash=hashlib.sha256(text.encode()).hexdigest()[:32],
                )
            )
            if len(chunks) > MAX_CHUNKS:
                raise ValueError(f"document produces more than {MAX_CHUNKS} chunks")
    return chunks
