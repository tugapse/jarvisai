"""ResponseStream: the live answer text out of the plain format's token stream."""

import pytest

from ai.agents.response_stream import ResponseStream

RAW = ("____@thought\nThe user greets me.\n____@manifest\nPHASE: answer\nPRIORITY: reply\n"
       "____@TARGET\nUSER\n____@response\n\nHello **there**.\nA line with ____@ inside.\n"
       "____@tool: read_file\nINTENT: x\nARGS:\n  path: a.py\n")


@pytest.mark.parametrize("size", [1, 2, 3, 5, 8, 1000])
def test_only_the_response_section_comes_out_whatever_the_token_size(size):
    stream = ResponseStream()
    out = "".join(stream.feed(RAW[i:i + size]) for i in range(0, len(RAW), size))
    assert out == "Hello **there**.\nA line with ____@ inside.\n"


def test_an_unfinished_line_streams_unless_it_may_be_a_marker():
    stream = ResponseStream()
    assert stream.feed("____@response\nPartial") == "Partial"
    assert stream.feed(" text") == " text"
    assert stream.feed("\n____") == "\n"
    assert stream.feed("@tool: x\nARGS:\n") == ""


def test_reset_starts_a_new_call():
    stream = ResponseStream()
    stream.feed("____@response\nfirst\n")
    stream.reset()
    assert stream.feed("plain text before any section\n") == ""
    assert stream.feed("____@response\nsecond\n") == "second\n"


def test_no_response_section_gives_nothing():
    stream = ResponseStream()
    assert stream.feed("____@thought\nonly thinking\n____@tool: read_dir\nARGS:\n  path: .\n") == ""
