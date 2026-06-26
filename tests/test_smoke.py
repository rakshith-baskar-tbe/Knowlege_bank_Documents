from pdf_scanner import should_skip, should_skip_path


def test_should_skip_known_system_directory():
    assert should_skip("Windows")
    assert should_skip(".git")


def test_should_not_skip_regular_directory_name():
    assert not should_skip("Documents")


def test_should_skip_noisy_software_paths():
    assert should_skip_path(r"F:\Games\BeamNG\BeamNG.drive")
    assert should_skip_path(r"C:\Users\Rakshith\Documents\ArduinoData\packages")


def test_should_not_skip_regular_user_document_path():
    assert not should_skip_path(r"D:\Higher ED\Course Notes")
