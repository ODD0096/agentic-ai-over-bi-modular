# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Flag a chat answer as wrong: a reason is required and the flag counts as a thumbs down (no database needed)."""

import pytest
from pydantic import ValidationError

from auto_ontology.server.ecl_dashboard.tests_api import AnswerRatingIn


def test_flag_needs_a_reason() -> None:
    with pytest.raises(ValidationError):
        AnswerRatingIn(flagged_wrong=True, wrong_reason="  ")


def test_flag_is_a_thumbs_down() -> None:
    r = AnswerRatingIn(
        thumb="up", flagged_wrong=True, wrong_reason="EBITDA is YTD, not FY"
    )
    assert r.thumb == "down"
    assert r.wrong_reason == "EBITDA is YTD, not FY"


def test_no_flag_drops_a_stray_reason() -> None:
    r = AnswerRatingIn(thumb="up", wrong_reason="left over")
    assert r.flagged_wrong is False and r.wrong_reason == ""
