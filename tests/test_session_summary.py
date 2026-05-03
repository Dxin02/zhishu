from zhishu.application.chat.session_summary import (
    SessionSummary,
    build_session_context,
    select_session_history,
    update_session_summary,
)
from zhishu.domain.sessions import ChatMessage


def test_session_summary_round_trip_preserves_structured_fields() -> None:
    summary = SessionSummary(
        topic="DFlash",
        user_goal="Understand speculative decoding speedups",
        current_focus="diffusion drafting",
        known_facts=["DFlash uses block diffusion for drafting."],
        open_questions=["How does it compare with EAGLE-3?"],
        active_entities=["DFlash", "EAGLE-3"],
        active_sources=["src_001"],
        last_discussed_sections=["5.1. Instruct Models"],
    )

    restored = SessionSummary.from_text(summary.to_text())

    assert restored == summary


def test_update_session_summary_tracks_grounded_facts_sources_and_questions() -> None:
    prior = SessionSummary(topic="DFlash", active_entities=["DFlash"])

    updated = update_session_summary(
        prior=prior,
        query="What speedup does it report compared with EAGLE-3?",
        answer="DFlash reports a 2.4x improvement over EAGLE-3.",
        citations=[
            {
                "source_id": "src_001",
                "title": "DFlash",
                "section_path": ["5.1. Instruct Models"],
                "snippet": "DFlash achieves a 2.4x improvement over EAGLE-3.",
            }
        ],
    )

    assert updated.topic == "DFlash"
    assert updated.current_focus == "What speedup does it report compared with EAGLE-3?"
    assert "EAGLE-3" in updated.active_entities
    assert "src_001" in updated.active_sources
    assert "5.1. Instruct Models" in updated.last_discussed_sections
    assert any("2.4x improvement over EAGLE-3" in fact for fact in updated.known_facts)
    assert updated.open_questions == []


def test_update_session_summary_filters_reference_noise_and_prefers_source_title() -> None:
    updated = update_session_summary(
        prior=SessionSummary(),
        query="What problem does DFlash solve?",
        answer="DFlash targets sequential decoding latency.",
        citations=[
            {
                "source_id": "src_001",
                "title": "DFlash: Block Diffusion for Flash Speculative Decoding",
                "section_path": ["Acknowledgements", "References"],
                "snippet": "Acknowledgements References Jian Chen Yesheng Liang.",
            },
            {
                "source_id": "src_001",
                "title": "DFlash: Block Diffusion for Flash Speculative Decoding",
                "section_path": ["Abstract"],
                "snippet": "DFlash targets high inference latency and poor GPU utilization.",
            },
        ],
    )

    assert updated.topic == "DFlash"
    assert "DFlash" in updated.active_entities
    assert "Abstract" not in updated.active_entities
    assert "Acknowledgements > References" not in updated.last_discussed_sections
    assert all("Jian Chen" not in fact for fact in updated.known_facts)


def test_select_session_history_keeps_recent_pairs_with_character_budget() -> None:
    messages = [
        ChatMessage(role="user", content=f"question {index} " + "x" * 80)
        for index in range(10)
    ]

    selected = select_session_history(messages, max_messages=4, max_chars=180)

    assert len(selected) <= 4
    assert selected[-1]["content"].startswith("question 9")
    assert sum(len(item["content"]) for item in selected) <= 180
    assert all("created_at" in item for item in selected)


def test_build_session_context_compacts_summary_and_history() -> None:
    summary = SessionSummary(
        topic="DFlash",
        current_focus="diffusion drafting",
        active_entities=["DFlash", "EAGLE-3"],
        last_discussed_sections=["5.1. Instruct Models"],
    )
    history = [
        ChatMessage(role="user", content="How does DFlash use diffusion models?"),
        ChatMessage(role="assistant", content="It uses block diffusion for drafting."),
    ]

    context = build_session_context(
        summary_text=summary.to_text(),
        messages=history,
        max_messages=6,
        max_chars=500,
    )

    assert context.summary.active_entities == ["DFlash", "EAGLE-3"]
    assert [item["role"] for item in context.history] == ["user", "assistant"]
    assert "DFlash" in context.retrieval_hint
    assert "5.1. Instruct Models" in context.retrieval_hint
