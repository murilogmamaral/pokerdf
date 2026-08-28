"""Unit tests for the BuyIn parser.

Covers every format present in real archives: two-part, three-part
(knockout), Freeroll and Play Money.
"""

import pytest
import pandas as pd
from pokerdf.utils.parse_buyin import parse_buyin
from pokerdf.modeling.star_schema import build_dim_tournament, load_converted_data
from pokerdf.core.read_and_convert import convert_txt_to_tabular_data
from pathlib import Path
import tempfile


# ---------------------------------------------------------------------------
# Two-part buy-ins: <prize>+<rake>
# ---------------------------------------------------------------------------
class TestTwoPart:
    def test_standard_dollar(self) -> None:
        prize, bounty, rake, currency = parse_buyin("$4.60+$0.40")
        assert prize == 4.60
        assert bounty is None
        assert rake == 0.40
        assert currency == "$"

    def test_low_value(self) -> None:
        prize, bounty, rake, currency = parse_buyin("$0.89+$0.11")
        assert prize == 0.89
        assert bounty is None
        assert rake == 0.11
        assert currency == "$"

    def test_integer_amounts(self) -> None:
        prize, bounty, rake, currency = parse_buyin("$5+$1")
        assert prize == 5.0
        assert bounty is None
        assert rake == 1.0
        assert currency == "$"

    def test_high_value(self) -> None:
        prize, bounty, rake, currency = parse_buyin("$100+$5")
        assert prize == 100.0
        assert rake == 5.0
        assert bounty is None
        assert currency == "$"

    def test_sum_matches(self) -> None:
        """The prize and rake sum to the original string's total."""
        cases = [
            ("$4.60+$0.40", 5.0),
            ("$1.84+$0.16", 2.0),
            ("$0.89+$0.11", 1.0),
            ("$100+$5", 105.0),
        ]
        for raw, expected_total in cases:
            prize, bounty, rake, _ = parse_buyin(raw)
            assert prize + rake == pytest.approx(expected_total), f"Failed for {raw}"


# ---------------------------------------------------------------------------
# Three-part (knockout) buy-ins: <prize>+<bounty>+<rake>
# ---------------------------------------------------------------------------
class TestThreePart:
    def test_standard_dollar(self) -> None:
        prize, bounty, rake, currency = parse_buyin("$0.98+$0.25+$0.16")
        assert prize == 0.98
        assert bounty == 0.25
        assert rake == 0.16
        assert currency == "$"

    def test_sum_matches(self) -> None:
        """The three components sum to the original string's total."""
        cases = [
            ("$0.98+$0.25+$0.16", 1.39),
            ("$2.50+$1.00+$0.50", 4.0),
        ]
        for raw, expected_total in cases:
            prize, bounty, rake, _ = parse_buyin(raw)
            assert isinstance(bounty, float) and prize + bounty + rake == pytest.approx(expected_total)


# ---------------------------------------------------------------------------
# Freeroll / Play Money
# ---------------------------------------------------------------------------
class TestZeroValue:
    def test_freeroll(self) -> None:
        prize, bounty, rake, currency = parse_buyin("Freeroll")
        assert prize == 0.0
        assert bounty is None
        assert rake == 0.0
        assert currency is None

    def test_freeroll_lowercase(self) -> None:
        prize, bounty, rake, currency = parse_buyin("freeroll")
        assert prize == 0.0
        assert bounty is None
        assert rake == 0.0
        assert currency is None

    def test_freeroll_with_whitespace(self) -> None:
        prize, bounty, rake, currency = parse_buyin("  Freeroll  ")
        assert prize == 0.0
        assert bounty is None
        assert rake == 0.0
        assert currency is None

    def test_play_money(self) -> None:
        prize, bounty, rake, currency = parse_buyin("Play Money")
        assert prize == 0.0
        assert bounty is None
        assert rake == 0.0
        assert currency is None


# ---------------------------------------------------------------------------
# Unknown formats
# ---------------------------------------------------------------------------
class TestUnknownFormat:
    def test_empty_string(self) -> None:
        with pytest.raises(ValueError, match="Cannot parse"):
            parse_buyin("")

    def test_gibberish(self) -> None:
        with pytest.raises(ValueError, match="Cannot parse"):
            parse_buyin("not-a-buy-in")


# ---------------------------------------------------------------------------
# Integration: the full archive re-converts and reassembles exactly
# ---------------------------------------------------------------------------
EXPECTED_ARCHIVE_BUYINS = {
    99999: ("$1.84+$0.16", (1.84, None, 0.16, "$")),
    88888: ("$0.98+$0.25+$0.16", (0.98, 0.25, 0.16, "$")),
    77777: ("$0.89+$0.11", (0.89, None, 0.11, "$")),
}


def test_full_archive_reassembles_every_buyin() -> None:
    """Every tournament of the real archive parses, and the components
    reassemble the original string's numbers exactly."""
    fixtures = sorted(Path(__file__).parent.joinpath("input").glob("*.txt"))
    assert len(fixtures) == 3

    with tempfile.TemporaryDirectory() as tmp:
        for index, fixture in enumerate(fixtures):
            df = convert_txt_to_tabular_data(str(fixture)).reset_index(drop=True)
            df.to_parquet(Path(tmp) / f"f{index}.parquet", index=False)

        dim = build_dim_tournament(load_converted_data(tmp))
        assert len(dim) == len(EXPECTED_ARCHIVE_BUYINS)

        for _, row in dim.iterrows():
            tourn = int(row["TournID"])
            expected_raw, expected_parsed = EXPECTED_ARCHIVE_BUYINS[tourn]

            # The provenance string is kept whole
            assert row["BuyIn"] == expected_raw

            # The components reassemble the original numbers exactly
            bounty = None if pd.isna(row["BuyInBounty"]) else row["BuyInBounty"]
            parsed = (row["BuyInPrize"], bounty, row["BuyInRake"], row["Currency"])
            assert parsed == expected_parsed, f"Failed for TournID={tourn}"
