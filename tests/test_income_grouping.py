"""Synthetic integer money cases: never copy private voice transcripts into fixtures."""

from unittest.mock import AsyncMock

import pytest

from src.dss.application.conversation.profile_extractor import extract_by_patterns
from src.dss.application.conversation.profile_update import ProfileUpdateService
from src.dss.application.conversation.turn_analyzer import TurnAnalyzer
from src.dss.application.conversation.view_formatting import _match_reason_lines
from src.dss.application.ports.ai_tasks import AITasks
from src.dss.domain.conversations.session import Session
from src.dss.domain.conversations.states import ConversationState
from src.dss.domain.profiles.profile import UserProfile


@pytest.mark.parametrize("message,expected", [
    ("My annual income is ₹5,00,000", 500000),
    ("My annual income: 5,00,000", 500000),
    ("मेरी सालाना आय ₹5,00,000 है", 500000),
    ("₹५,००,०००", 500000),
    ("₹50,00,000", 5000000),
    ("₹1,00,00,000", 10000000),
    ("₹500,000", 500000),
    ("₹5,000", 5000),
    ("₹500000", 500000),
    ("5,00,000", 500000),
    ("5 lakh", 500000),
    ("5 लाख", 500000),
    ("₹0", 0),
    ("₹5,00,000 per month", 6000000),
])
def test_income_integer_token_is_complete_in_indian_and_western_grouping(message, expected):
    assert extract_by_patterns(message, current_field="annual_income")["annual_income"] == expected


@pytest.mark.parametrize("message", [
    "₹5,0,000", "₹5,00,0000", "income: 500,00", "5,,000", "5,00,",
    "5,00,0000 per month", "5,0,000 thousand", "5,0,000 lakh",
])
def test_malformed_grouping_cannot_be_accepted_as_a_prefix_or_suffix_amount(message):
    assert extract_by_patterns(message, current_field="annual_income").get("annual_income") is None


@pytest.mark.parametrize("message", [
    "मेरी सालाना आय 5,00,000 रुपये है", "मेरी सालाना आय है 5,00,000",
    "My annual income is 500,000 rupees",
])
def test_transcribed_income_sentence_does_not_require_a_currency_symbol(message):
    assert extract_by_patterns(message)["annual_income"] == 500000


def test_hindi_age_word_does_not_create_income_context():
    assert extract_by_patterns("मेरी आयु 30 वर्ष है").get("annual_income") is None


@pytest.mark.parametrize("message", [
    "My annual family income is ₹5,00,000", "मेरी सालाना आय 5,00,000 रुपये है",
])
async def test_complete_token_overrides_truncated_model_proposal_before_profile_and_rendering(message):
    ai = AsyncMock(spec=AITasks)
    ai.analyze_message.return_value = {
        "extracted_fields": {"annual_income": 5}, "life_event": "HOUSING",
        "action": "provide_info", "intent": "provide_info", "language": "en",
    }
    session = Session(user_id="api:synthetic-income-grouping", state=ConversationState.PROFILE_COLLECTION,
        currently_asking="annual_income", user_profile=UserProfile(age=30, life_event="HOUSING"))
    analyzer = TurnAnalyzer(ai, get_system_prompt=lambda: "Synthetic controlled analysis")
    analysis = await analyzer.analyze(session, message)
    updated, _ = ProfileUpdateService.apply(session, analysis, message)
    assert analysis.extracted_fields["annual_income"] == 500000
    assert updated.user_profile.annual_income == 500000
    assert _match_reason_lines({"income": True}, updated.user_profile, "hi") == [
        "• आय सीमा के भीतर है: ₹5 लाख",
    ]
