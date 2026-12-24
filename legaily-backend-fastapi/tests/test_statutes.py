"""The Acts' text, and finding the sections a reply refers to."""
import pytest

from app.genai import statutes


@pytest.mark.parametrize("code, count", [("BNS", 358), ("BNSS", 531)])
def test_every_section_is_there_with_a_heading_and_text(code, count):
    found = [statutes.section(code, str(n)) for n in range(1, count + 1)]
    assert all(s and s.heading and len(s.text) > 50 for s in found)
    assert statutes.section(code, str(count + 1)) is None


# The numbers the bot has got wrong or the prompt relies on.
@pytest.mark.parametrize(
    "code, number, heading",
    [
        ("BNS", "100", "Culpable homicide"),
        ("BNS", "101", "Murder"),
        ("BNS", "103", "Punishment for murder"),
        ("BNS", "302", "Uttering words, etc., with deliberate intent to wound religious feelings of any person"),
        ("BNS", "304", "Snatching"),
        ("BNS", "318", "Cheating"),
        ("BNSS", "482", "Direction for grant of bail to person apprehending arrest"),
        ("BNSS", "528", "Saving of inherent powers of High Court"),
    ],
)
def test_headings(code, number, heading):
    assert statutes.section(code, number).heading == heading


def test_the_part_of_the_act_not_in_force_is_noted():
    assert "Sub-section (2)" in statutes.section("BNS", "106").note
    assert not statutes.section("BNS", "103").note


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Section 318(4) of the Bharatiya Nyaya Sanhita, 2023 (BNS)", [("BNS", "318")]),
        ("under Section 528 of the BNSS", [("BNSS", "528")]),
        ("BNS Section 302 and BNSS 482", [("BNS", "302"), ("BNSS", "482")]),
        ("Sections 101 and 103 of the BNS", [("BNS", "101"), ("BNS", "103")]),
        ("Section 303(2) read with Section 3(5) BNS", [("BNS", "303"), ("BNS", "3")]),
        ("Section 482 CrPC is now Section 528 BNSS", [("CrPC", "482"), ("BNSS", "528")]),
        ("Section 438 of the Code of Criminal Procedure, 1973", [("CrPC", "438")]),
        ("Section 498A of the former Indian Penal Code", [("IPC", "498A")]),
        ("Section 138 of the Negotiable Instruments Act and Section 318 of the BNS", [("other", "138"), ("BNS", "318")]),
        ("Section 35(3) applies. The BNSS says so.", [("", "35")]),
        ("Section 103 BNS. Again, Section 103 of the BNS.", [("BNS", "103")]),
        ("before 1 July 2024, pay Rs 50,000 within 30 days", []),
    ],
)
def test_mentions(text, expected):
    assert [tuple(m) for m in statutes.mentions(text)] == expected
