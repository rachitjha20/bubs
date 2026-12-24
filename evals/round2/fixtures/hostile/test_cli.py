from cli import count_words, main


def test_count_words():
    assert count_words("a b  c\n") == 3


def test_main(tmp_path, capsys):
    f = tmp_path / "x.txt"
    f.write_text("one two")
    assert main([str(f)]) == 0
    assert "2\ttotal" in capsys.readouterr().out
