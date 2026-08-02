"""Knowledge tools for the Knowledge Agent — RAG hybrid search and retrieval."""


import logging
from typing import Optional, Any


logger = logging.getLogger(__name__)


def search_knowledge_base(
    query: str,
    top_k: int = 5,
    category: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Search the quality standards and defect knowledge base using hybrid retrieval.

    Combines semantic (embedding) search with keyword (BM25) search for
    comprehensive results. Returns cited sources.

    Args:
        query: Natural language search query
        top_k: Number of results to return (1-20). Default 5.
        category: Optional filter by document category (e.g., 'IPC-A-610', 'ISO')

    Returns:
        List of {content, metadata, score, source} dicts sorted by relevance.
    """
    from app.services.knowledge_service import KnowledgeService

    ks = KnowledgeService()
    results = ks.search(query, top_k=min(top_k, 20), category_filter=category)

    logger.info("Knowledge search: query='%s', results=%d", query[:100], len(results))
    return results


def get_defect_standard(defect_type: str) -> dict[str, Any]:
    """Retrieve quality standards and acceptance criteria for a specific defect type.

    Args:
        defect_type: The defect type to look up (e.g., 'scratch', 'crack', 'dent')

    Returns:
        Dict with standard definition, acceptance criteria, and severity guidelines.
    """
    from app.services.knowledge_service import KnowledgeService

    ks = KnowledgeService()
    results = ks.search(
        f"{defect_type} defect acceptance criteria quality standard",
        top_k=3,
    )

    if results:
        return {
            "defect_type": defect_type,
            "standards_found": len(results),
            "results": results,
        }

    # Fallback: return common knowledge about the defect type
    common_knowledge = {
        "scratch": {
            "defect_type": "scratch",
            "description": "Linear surface mark caused by mechanical contact",
            "acceptance_criteria": "IPC-A-610: Class 1 - no limit if not exposing base material; Class 2/3 - not exceeding 25mm in length",
            "severity_guidelines": "Minor if &lt;10mm and not exposing substrate; Major if &gt;10mm; Critical if exposing base metal",
        },
        "crack": {
            "defect_type": "crack",
            "description": "Fracture or split in material",
            "acceptance_criteria": "IPC-A-610: Not acceptable in any class",
            "severity_guidelines": "Always Critical — immediate rejection",
        },
        "dent": {
            "defect_type": "dent",
            "description": "Surface depression from impact",
            "acceptance_criteria": "IPC-A-610: Acceptable if not affecting form/fit/function and &lt;3mm depth",
            "severity_guidelines": "Minor if &lt;1mm; Major if 1-3mm; Critical if &gt;3mm or affecting function",
        },
    }

    return common_knowledge.get(
        defect_type,
        {
            "defect_type": defect_type,
            "description": f"Surface defect of type '{defect_type}'",
            "acceptance_criteria": "Refer to IPC-A-610 or product-specific standard",
            "severity_guidelines": "Assess based on size, location, and product criticality",
        },
    )
