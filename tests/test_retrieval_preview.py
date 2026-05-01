from zhishu.application.retrieval.preview import _merge_ranked_hits


def test_merge_ranked_hits_prefers_rerank_score_when_present() -> None:
    payloads = [
        {
            "reranked_hits": [
                {
                    "chunk_id": "heading_only",
                    "score": 0.61,
                    "rerank_score": 0.48,
                    "vector_similarity": 0.61,
                    "term_similarity": 0.0,
                },
                {
                    "chunk_id": "intro",
                    "score": 0.41,
                    "rerank_score": 0.73,
                    "vector_similarity": 0.41,
                    "term_similarity": 0.0,
                },
            ]
        }
    ]

    merged = _merge_ranked_hits(payloads, "reranked_hits", top_k=5)

    assert [item["chunk_id"] for item in merged] == ["intro", "heading_only"]
