"""The Acts' text, and finding the sections a reply refers to."""
import pytest

from app.genai import chatbot, statutes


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
        ("what is section 302 bns, and u/s 35 bnss?", [("BNS", "302"), ("BNSS", "35")]),
        ("The BNS 2023 replaced the IPC 1860.", []),
        ("BNS, 2023 (Section 318)", [("BNS", "318")]),
        ("BNS की धारा 318 और BNSS के तहत धारा ३५", [("BNS", "318"), ("BNSS", "35")]),
        ("भारतीय न्याय संहिता की धारा 103", [("BNS", "103")]),
        # Full name with the short one in brackets, as Gemini wrote it.
        ("भारतीय नागरिक सुरक्षा संहिता, 2023 (BNSS) की धारा 173 के तहत", [("BNSS", "173")]),
        ("भारतीय न्याय संहिता (BNS) की धारा 318(4)", [("BNS", "318")]),
        ("Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023, Sections 173 and 175", [("BNSS", "173"), ("BNSS", "175")]),
        ("BNS (Bharatiya Nyaya Sanhita, 2023) Section 103", [("BNS", "103")]),
        ("Indian Penal Code, 1860 (IPC) Section 420", [("IPC", "420")]),
        ("Bharatiya Nyaya Sanhita, 2023 (BNS) (Section 318)", [("BNS", "318")]),
        ("The Bharatiya Nyaya Sanhita, 2023 (BNS) replaced the IPC.", []),
        # Another Act in the brackets: not clear whose section it is.
        ("BNS (IPC) की धारा 302", [("", "302")]),
        ("before 1 July 2024, pay Rs 50,000 within 30 days", []),
    ],
)
def test_mentions(text, expected):
    assert [tuple(m) for m in statutes.mentions(text)] == expected


def test_cited_sections_carry_the_official_text_or_nothing():
    real, missing = statutes.cited("Section 101 of the BNS and Section 528 of the BNS.", "Section 420 IPC")
    assert real.heading == "Murder" and real.text and real.source
    assert (missing.number, missing.heading, missing.text) == ("528", "", "")


def test_a_missing_section_is_flagged_when_both_names_are_given():
    (missing,) = statutes.cited("भारतीय न्याय संहिता, 2023 (BNS) की धारा 420")
    assert (missing.code, missing.number, missing.heading) == ("BNS", "420", "")


def test_the_prompt_has_the_text_of_a_section_the_user_names():
    prompt = statutes.as_prompt("What is Section 304 of the BNS?")
    assert "Section 304 of the BNS: Snatching" in prompt and statutes.section("BNS", "304").text in prompt


def test_an_old_number_comes_with_what_the_new_code_uses_it_for():
    prompt = statutes.as_prompt("He is charged under section 302 ipc")
    assert "wound religious feelings" in prompt
    assert statutes.section("BNS", "302").text not in prompt


def test_a_number_without_an_act_gives_both_codes():
    prompt = statutes.as_prompt("What is section 103?")
    assert "did not say which Act" in prompt
    assert "Section 103 of the BNS:" in prompt and "Section 103 of the BNSS:" in prompt


def test_a_number_the_act_does_not_have():
    assert "The BNS has no Section 420." in statutes.as_prompt("section 420 bns")


def test_the_last_reply_is_included_and_the_size_is_bounded():
    assert "Section 318 of the BNS: Cheating" in statutes.as_prompt("Explain it", "See Section 318 of the BNS.")
    everything = "Sections " + ", ".join(str(n) for n in range(1, 359)) + " of the BNS"
    assert len(statutes.as_prompt(everything)) < statutes.MAX_PROMPT_CHARS + 500
    assert statutes.as_prompt("My landlord wants me out in 10 days") == ""


def test_the_bot_gets_every_heading_whatever_the_role():
    for role in ("", "Advocate"):
        lines = chatbot.system_instruction(role).splitlines()
        bns, bnss = (next(i for i, x in enumerate(lines) if x.startswith(f"SECTIONS OF THE {c} ")) for c in ("BNS", "BNSS"))
        assert lines[bns + 101] == "101 Murder" and bnss - bns == 359
        assert lines[bnss + 528] == "528 Saving of inherent powers of High Court"
        assert lines[bnss + 531].startswith("531 ") and lines[bnss + 532] == ""
