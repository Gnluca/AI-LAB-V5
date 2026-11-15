"""Retrieval lessicale locale (BM25) sulla Knowledge Base di AI-LAB Studio.

La Knowledge Base è la tabella ``artifacts`` definita in ``storage/001_initial.sql``
(colonne ``name`` e ``content``), filtrata per ``project_id``. Nessuno schema
nuovo, nessuna dipendenza oltre alla libreria standard: il modulo non importa PyQt6.

Il retriever restituisce sempre uno stato ``OK`` (con eventuali frammenti pertinenti
o tupla vuota se non vi sono corrispondenze), consentendo al chiamante di procedere
con il prompt RAG se sono presenti risultati oppure con il prompt diretto al modello
in assenza di risultati (senza bloccare la chat).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Tuple

EMPTY_INDEX = "empty_index"
NO_MATCH = "no_match"
OK = "ok"

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    """
    a ad al allo alla alle agli ai anche che chi ci come con col cosa cui da dal dallo dalla dalle dai dei del dell
    della delle dello di dove e ed essere fra gli ha hai hanno ho i il in io la le lo loro ma mi nel nella nelle nei
    nello non o per piu quale quali quanto quando quella quelle quelli quello questa queste questi questo se si sono
    su sul sulla sulle sui sullo suo sua suoi tra tu un una uno vi voi
    the of and to in is are was were be for on with by an as at from this that it its
    """.split()
)


def normalize(text: str) -> str:
    """Minuscolo e senza accenti, per confronti robusti."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def _stem(token: str) -> str:
    # Troncamento minimo della vocale finale: modello/modelli -> modell.
    if len(token) > 5 and token[-1] in "aeio":
        return token[:-1]
    return token


def tokenize(text: str) -> List[str]:
    """Token normalizzati, senza stopword e con stemming leggero."""
    tokens = []
    for raw in _TOKEN_RE.findall(normalize(text)):
        if len(raw) < 2 or raw in _STOPWORDS:
            continue
        tokens.append(_stem(raw))
    return tokens


def _hard_split(text: str, size: int, overlap: int) -> List[str]:
    step = max(size - overlap, 1)
    pieces: List[str] = []
    for start in range(0, len(text), step):
        piece = text[start:start + size].strip()
        if piece:
            pieces.append(piece)
        if start + size >= len(text):
            break
    return pieces


def split_into_chunks(text: str, size: int = 900, overlap: int = 150) -> List[str]:
    """Divide il testo in frammenti, rispettando i paragrafi quando possibile."""
    if size <= 0:
        raise ValueError("size deve essere > 0")
    if overlap < 0 or overlap >= size:
        raise ValueError("overlap deve essere compreso tra 0 e size-1")
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks: List[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) > size:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_hard_split(paragraph, size, overlap))
            continue
        if current and len(current) + 2 + len(paragraph) > size:
            chunks.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current)
    return chunks


@dataclass(frozen=True)
class RetrievedChunk:
    artifact_id: int
    source: str
    index: int
    text: str
    score: float
    coverage: float


@dataclass(frozen=True)
class RetrievalResult:
    status: str
    chunks: Tuple[RetrievedChunk, ...]
    documents_indexed: int
    chunks_indexed: int
    query_terms: Tuple[str, ...]

    def __bool__(self) -> bool:
        return bool(self.chunks)


class KnowledgeRetriever:
    """Retriever BM25 sulla tabella ``artifacts`` del progetto indicato."""

    K1 = 1.5
    B = 0.75

    def __init__(self, artifact_repository, chunk_size: int = 900, chunk_overlap: int = 150,
                 top_k: int = 4, min_coverage: float = 0.5) -> None:
        if chunk_size <= 0 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("Parametri di chunking non validi")
        if top_k <= 0:
            raise ValueError("top_k deve essere > 0")
        if not 0.0 < min_coverage <= 1.0:
            raise ValueError("min_coverage deve essere in (0, 1]")
        self.artifacts = artifact_repository
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.top_k = top_k
        self.min_coverage = min_coverage

    def _build_corpus(self, project_id: int):
        corpus = []
        documents = 0
        for artifact in self.artifacts.list_for_project(project_id):
            content = artifact.content or ""
            if not content.strip():
                continue
            pieces = split_into_chunks(content, self.chunk_size, self.chunk_overlap)
            if not pieces:
                continue
            documents += 1
            name_tokens = tokenize(artifact.name)
            for index, piece in enumerate(pieces):
                tokens = name_tokens + tokenize(piece)
                corpus.append((artifact, index, piece, Counter(tokens), len(tokens)))
        return corpus, documents

    def stats(self, project_id: int) -> Tuple[int, int]:
        """(documenti indicizzabili, frammenti indicizzabili)."""
        corpus, documents = self._build_corpus(project_id)
        return documents, len(corpus)

    def retrieve(self, project_id: int, query: str) -> RetrievalResult:
        """Recupera i frammenti pertinenti; restituisce sempre status=OK per non bloccare il fallback LLM."""
        corpus, documents = self._build_corpus(project_id)
        terms = tuple(dict.fromkeys(tokenize(query)))
        if not corpus or not terms:
            return RetrievalResult(OK, (), documents, len(corpus), terms)

        total = len(corpus)
        average_length = (sum(entry[4] for entry in corpus) / total) or 1.0
        document_frequency: Dict[str, int] = {
            term: sum(1 for entry in corpus if entry[3].get(term)) for term in terms
        }

        scored: List[RetrievedChunk] = []
        for artifact, index, piece, frequencies, length in corpus:
            matched = [term for term in terms if frequencies.get(term)]
            if not matched:
                continue
            coverage = len(matched) / len(terms)
            if coverage < self.min_coverage:
                continue
            score = 0.0
            for term in matched:
                df = document_frequency[term]
                idf = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
                tf = frequencies[term]
                denominator = tf + self.K1 * (1.0 - self.B + self.B * length / average_length)
                score += idf * tf * (self.K1 + 1.0) / denominator
            if score > 0.0:
                scored.append(RetrievedChunk(
                    artifact_id=artifact.id, source=artifact.name, index=index,
                    text=piece, score=score, coverage=coverage))

        scored.sort(key=lambda item: (-item.score, item.artifact_id, item.index))
        top = tuple(scored[:self.top_k])
        return RetrievalResult(OK, top, documents, total, terms)
